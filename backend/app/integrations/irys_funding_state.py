"""Persistent local state machine for Sepolia -> Irys Devnet funding safety & recovery."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any, Callable, Iterator
import uuid

DEFAULT_FUNDING_STATE_PATH = Path(__file__).resolve().parents[2] / "data" / "irys_funding_state.json"

VALID_FUNDING_STATES = frozenset(
    {
        "PREFLIGHT",
        "PREPARED",
        "BROADCAST_PENDING",
        "BROADCAST",
        "CONFIRMATION_PENDING",
        "CONFIRMED",
        "REGISTRATION_PENDING",
        "FUNDED",
        "FUNDING_NOT_REQUIRED",
        "FUNDING_READY",
        "FUNDING_AUTHORIZATION_REQUIRED",
        "FUNDING_PENDING",
        "FUNDING_BROADCAST",
        "FUNDING_CONFIRMED",
        "FUNDING_REGISTRATION_PENDING",
        "FUNDING_OUTCOME_UNKNOWN",
        "FUNDING_FAILED",
        "FUNDING_RECONCILIATION_REQUIRED",
    }
)

_TERMINAL_OR_RESTARTABLE_STATES = frozenset(
    {
        "FUNDED",
        "FUNDING_CONFIRMED",
        "FUNDING_FAILED",
        "FUNDING_NOT_REQUIRED",
        "FUNDING_READY",
        "FUNDING_AUTHORIZATION_REQUIRED",
    }
)

_BLOCKING_ACTIVE_STATES = frozenset(
    {
        "PREFLIGHT",
        "PREPARED",
        "BROADCAST_PENDING",
        "BROADCAST",
        "CONFIRMATION_PENDING",
        "CONFIRMED",
        "REGISTRATION_PENDING",
        "FUNDING_PENDING",
        "FUNDING_BROADCAST",
        "FUNDING_REGISTRATION_PENDING",
        "FUNDING_OUTCOME_UNKNOWN",
        "FUNDING_RECONCILIATION_REQUIRED",
    }
)

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "PREFLIGHT": frozenset({"PREPARED", "FUNDING_NOT_REQUIRED", "FUNDING_READY", "FUNDING_FAILED", "FUNDING_OUTCOME_UNKNOWN"}),
    "PREPARED": frozenset({"BROADCAST_PENDING", "FUNDING_READY", "FUNDING_FAILED"}),
    "BROADCAST_PENDING": frozenset({"BROADCAST", "FUNDING_OUTCOME_UNKNOWN", "FUNDING_FAILED"}),
    "BROADCAST": frozenset({"CONFIRMATION_PENDING", "CONFIRMED", "FUNDING_OUTCOME_UNKNOWN", "FUNDING_FAILED"}),
    "CONFIRMATION_PENDING": frozenset({"CONFIRMED", "FUNDING_OUTCOME_UNKNOWN", "FUNDING_FAILED"}),
    "CONFIRMED": frozenset({"REGISTRATION_PENDING", "FUNDED", "FUNDING_RECONCILIATION_REQUIRED"}),
    "REGISTRATION_PENDING": frozenset({"FUNDED", "FUNDING_CONFIRMED", "FUNDING_RECONCILIATION_REQUIRED"}),
    "FUNDED": frozenset(),
    "FUNDING_PENDING": frozenset(
        {
            "PREPARED",
            "BROADCAST_PENDING",
            "FUNDING_BROADCAST",
            "FUNDING_CONFIRMED",
            "FUNDING_NOT_REQUIRED",
            "FUNDING_READY",
            "FUNDING_OUTCOME_UNKNOWN",
            "FUNDING_FAILED",
            "FUNDING_RECONCILIATION_REQUIRED",
        }
    ),
    "FUNDING_BROADCAST": frozenset(
        {"CONFIRMATION_PENDING", "CONFIRMED", "FUNDING_CONFIRMED", "FUNDING_OUTCOME_UNKNOWN", "FUNDING_RECONCILIATION_REQUIRED"}
    ),
    "FUNDING_REGISTRATION_PENDING": frozenset({"FUNDED", "FUNDING_CONFIRMED", "FUNDING_RECONCILIATION_REQUIRED"}),
    "FUNDING_OUTCOME_UNKNOWN": frozenset({"CONFIRMED", "REGISTRATION_PENDING", "FUNDED", "FUNDING_CONFIRMED", "FUNDING_RECONCILIATION_REQUIRED", "FUNDING_OUTCOME_UNKNOWN"}),
    "FUNDING_RECONCILIATION_REQUIRED": frozenset({"REGISTRATION_PENDING", "FUNDED", "FUNDING_CONFIRMED", "FUNDING_RECONCILIATION_REQUIRED"}),
    "FUNDING_CONFIRMED": frozenset(),
    "FUNDING_FAILED": frozenset(),
    "FUNDING_NOT_REQUIRED": frozenset(),
    "FUNDING_READY": frozenset(),
    "FUNDING_AUTHORIZATION_REQUIRED": frozenset(),
}


class FundingStateConflictError(RuntimeError):
    """Raised when an unresolved funding operation or lock blocks a new payment."""

    def __init__(self, message: str, *, exit_code: int = 2, state: str = "FUNDING_OUTCOME_UNKNOWN") -> None:
        super().__init__(message)
        self.exit_code = exit_code
        self.state = state


class FundingTransitionError(ValueError):
    """Raised when an invalid state transition is attempted."""


@contextmanager
def _funding_lock(state_path: Path) -> Iterator[None]:
    """Exclusive lockfile guard to prevent concurrent funding mutations."""
    state_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = state_path.with_suffix(".lock")
    try:
        fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise FundingStateConflictError(
            "Blocked: concurrent funding operation lock is active.",
            exit_code=2,
            state="FUNDING_OUTCOME_UNKNOWN",
        ) from exc
    try:
        os.write(fd, f"{os.getpid()}\n".encode("ascii"))
        os.close(fd)
        yield
    finally:
        try:
            lock_path.unlink(missing_ok=True)
        except OSError:
            pass


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(f".tmp.{os.getpid()}.{uuid.uuid4().hex[:8]}")
    payload = json.dumps(data, indent=2, sort_keys=True) + "\n"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        fh.write(payload)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp_path, path)


def _load_raw(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"current": None, "history": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {"current": None, "history": []}
    data.setdefault("current", None)
    data.setdefault("history", [])
    return data


def inspect_lockfile(state_path: Path = DEFAULT_FUNDING_STATE_PATH) -> dict[str, Any]:
    """Read lockfile metadata without deleting it."""
    lock_path = state_path.with_suffix(".lock")
    if not lock_path.exists():
        return {"exists": False, "pid": None, "lock_file": str(lock_path)}
    raw_text = lock_path.read_text(encoding="utf-8", errors="replace").strip()
    pid = int(raw_text) if raw_text.isdigit() else None
    return {"exists": True, "pid": pid, "lock_file": str(lock_path)}


def clear_stale_lock(
    state_path: Path = DEFAULT_FUNDING_STATE_PATH,
    *,
    expected_pid: int | None = None,
) -> bool:
    """Clear a stale lock only when explicit PID ownership is verified and no blocking op is active."""
    lock_info = inspect_lockfile(state_path)
    if not lock_info["exists"]:
        return False
    if expected_pid is None or lock_info["pid"] != expected_pid:
        raise FundingStateConflictError(
            "Cannot clear lockfile without verified PID ownership; manual reconciliation required.",
            exit_code=2,
            state="FUNDING_OUTCOME_UNKNOWN",
        )
    raw = _load_raw(state_path)
    cur = raw.get("current")
    if isinstance(cur, dict) and str(cur.get("status") or "") in _BLOCKING_ACTIVE_STATES:
        raise FundingStateConflictError(
            f"Cannot clear lockfile while operation {cur.get('operation_id')} is {cur.get('status')}; reconcile first.",
            exit_code=3,
            state=str(cur.get("status")),
        )
    state_path.with_suffix(".lock").unlink(missing_ok=True)
    return True


def inspect_funding_state(state_path: Path = DEFAULT_FUNDING_STATE_PATH) -> dict[str, Any]:
    raw = _load_raw(state_path)
    return {
        "state_file": str(state_path),
        "exists": state_path.is_file(),
        "lockfile": inspect_lockfile(state_path),
        "current": raw.get("current"),
        "history_count": len(raw.get("history", [])),
    }


def begin_funding_operation(
    *,
    network: str,
    token: str,
    address: str,
    requested_principal_wei: str,
    initial_state: str = "PREFLIGHT",
    state_path: Path = DEFAULT_FUNDING_STATE_PATH,
) -> dict[str, Any]:
    """Persist PREFLIGHT before any L1 broadcast; block concurrent/unresolved operations."""
    if initial_state not in ("PREFLIGHT", "FUNDING_PENDING"):
        raise ValueError(f"Invalid initial funding state: {initial_state}")
    with _funding_lock(state_path):
        raw = _load_raw(state_path)
        current = raw.get("current")
        if isinstance(current, dict):
            cur_status = str(current.get("status") or "")
            if cur_status in _BLOCKING_ACTIVE_STATES:
                raise FundingStateConflictError(
                    f"Blocked: prior funding operation {current.get('operation_id')} is in {cur_status}; reconcile without resending ETH.",
                    exit_code=3 if cur_status in ("FUNDING_OUTCOME_UNKNOWN", "FUNDING_RECONCILIATION_REQUIRED") else 2,
                    state=cur_status,
                )
            if cur_status in _TERMINAL_OR_RESTARTABLE_STATES:
                raw["history"].append(current)

        now = datetime.now(timezone.utc).isoformat()
        record = {
            "operation_id": f"fund-{uuid.uuid4().hex[:16]}",
            "network": network,
            "token": token,
            "address": address,
            "requested_principal_wei": str(requested_principal_wei),
            "status": initial_state,
            "tx_id": None,
            "nonce": None,
            "bundler_to": None,
            "estimated_gas_wei": None,
            "confirmation_state": "PENDING",
            "bundler_registration_state": "PENDING",
            "error": None,
            "created_at": now,
            "updated_at": now,
        }
        raw["current"] = record
        _atomic_write_json(state_path, raw)
        return record


def record_funding_outcome(
    *,
    status: str,
    state_path: Path = DEFAULT_FUNDING_STATE_PATH,
    tx_id: str | None = None,
    nonce: int | None = None,
    bundler_to: str | None = None,
    requested_principal_wei: str | None = None,
    estimated_gas_wei: str | None = None,
    address: str | None = None,
    confirmation_state: str | None = None,
    bundler_registration_state: str | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    if status not in VALID_FUNDING_STATES:
        raise ValueError(f"Unsupported funding state: {status}")
    with _funding_lock(state_path):
        raw = _load_raw(state_path)
        current = raw.get("current")
        if not isinstance(current, dict):
            raise RuntimeError("No active funding operation to update.")
        prev_status = str(current.get("status") or "")
        if prev_status != status:
            allowed = ALLOWED_TRANSITIONS.get(prev_status, frozenset())
            if status not in allowed:
                raise FundingTransitionError(
                    f"Illegal funding state transition: {prev_status} -> {status}"
                )
        current["status"] = status
        if tx_id is not None:
            current["tx_id"] = tx_id
        if nonce is not None:
            current["nonce"] = nonce
        if bundler_to is not None:
            current["bundler_to"] = bundler_to
        if requested_principal_wei is not None:
            current["requested_principal_wei"] = str(requested_principal_wei)
        if estimated_gas_wei is not None:
            current["estimated_gas_wei"] = str(estimated_gas_wei)
        if address is not None:
            current["address"] = address
        if confirmation_state is not None:
            current["confirmation_state"] = confirmation_state
        if bundler_registration_state is not None:
            current["bundler_registration_state"] = bundler_registration_state
        if error is not None:
            current["error"] = error[:240]
        current["updated_at"] = datetime.now(timezone.utc).isoformat()
        raw["current"] = current
        _atomic_write_json(state_path, raw)
        return current


def reconcile_funding_state(
    *,
    check_l1_receipt_fn: Callable[[str], bool],
    register_bundler_fn: Callable[[str], None],
    state_path: Path = DEFAULT_FUNDING_STATE_PATH,
) -> dict[str, Any]:
    """Reconcile an existing funding tx_id without ever re-sending ETH."""
    raw = _load_raw(state_path)
    current = raw.get("current")
    if not isinstance(current, dict):
        return {"reconciled": False, "status": "NONE", "detail": "No active funding operation."}

    cur_status = str(current.get("status") or "")
    if cur_status in ("FUNDED", "FUNDING_CONFIRMED"):
        return {
            "reconciled": True,
            "status": cur_status,
            "tx_id": current.get("tx_id"),
            "record": current,
        }

    tx_id = current.get("tx_id")
    if not tx_id:
        return {
            "reconciled": False,
            "status": cur_status,
            "detail": "No tx_id recorded; manual wallet inspection required before clearing.",
        }

    confirmed = bool(check_l1_receipt_fn(str(tx_id)))
    if not confirmed:
        if cur_status != "FUNDING_OUTCOME_UNKNOWN":
            updated = record_funding_outcome(
                status="FUNDING_OUTCOME_UNKNOWN",
                state_path=state_path,
                confirmation_state="UNCONFIRMED",
            )
        else:
            updated = record_funding_outcome(
                status="FUNDING_OUTCOME_UNKNOWN",
                state_path=state_path,
                confirmation_state="UNCONFIRMED",
            )
        return {"reconciled": False, "status": "FUNDING_OUTCOME_UNKNOWN", "tx_id": tx_id, "record": updated}

    # Transition through CONFIRMED -> REGISTRATION_PENDING -> FUNDED
    if cur_status in ("BROADCAST_PENDING", "BROADCAST", "CONFIRMATION_PENDING", "FUNDING_BROADCAST", "FUNDING_OUTCOME_UNKNOWN"):
        record_funding_outcome(
            status="CONFIRMED",
            state_path=state_path,
            confirmation_state="CONFIRMED",
        )
        cur_status = "CONFIRMED"
    if cur_status in ("CONFIRMED", "FUNDING_RECONCILIATION_REQUIRED"):
        record_funding_outcome(
            status="REGISTRATION_PENDING",
            state_path=state_path,
            bundler_registration_state="PENDING",
        )

    try:
        register_bundler_fn(str(tx_id))
    except Exception as exc:
        updated = record_funding_outcome(
            status="FUNDING_RECONCILIATION_REQUIRED",
            state_path=state_path,
            confirmation_state="CONFIRMED",
            bundler_registration_state="FAILED",
            error=f"Bundler registration failed during reconciliation: {exc}",
        )
        return {
            "reconciled": False,
            "status": "FUNDING_RECONCILIATION_REQUIRED",
            "tx_id": tx_id,
            "record": updated,
        }

    updated = record_funding_outcome(
        status="FUNDED",
        state_path=state_path,
        confirmation_state="CONFIRMED",
        bundler_registration_state="REGISTERED",
        error="",
    )
    return {"reconciled": True, "status": "FUNDED", "tx_id": tx_id, "record": updated}
