"""Persistent local state machine for standalone Irys Devnet qualification safety."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from typing import Any

DEFAULT_QUALIFICATION_ID = "proofstack-devnet-qual-v1"
DEFAULT_STATE_PATH = Path(__file__).resolve().parents[2] / "data" / "irys_qualification_state.json"

VALID_QUAL_STATES = frozenset(
    {
        "PREPARE_ONLY",
        "READ_ONLY_VERIFY",
        "UPLOAD_PENDING",
        "UPLOAD_OUTCOME_UNKNOWN",
        "UPLOADED",
        "VERIFIED",
        "FAILED",
    }
)


class QualificationStateConflictError(RuntimeError):
    """Raised when persistent qualification state blocks a duplicate or ambiguous upload."""

    def __init__(self, message: str, *, exit_code: int = 2, state: str = "BLOCKED") -> None:
        super().__init__(message)
        self.exit_code = exit_code
        self.state = state


def stable_qualification_idempotency_key(
    qualification_id: str, payload_sha256: str, network: str
) -> str:
    raw = f"{qualification_id}:{payload_sha256}:{network}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(f".tmp.{os.getpid()}")
    tmp_path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp_path, path)


def _load_raw_state(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"current": None, "history": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {"current": None, "history": []}
    data.setdefault("current", None)
    data.setdefault("history", [])
    return data


def inspect_qualification_state(state_path: Path = DEFAULT_STATE_PATH) -> dict[str, Any]:
    """Read-only inspection of persistent qualification state. Never mutates disk."""
    raw = _load_raw_state(state_path)
    return {
        "state_file": str(state_path),
        "exists": state_path.is_file(),
        "current": raw.get("current"),
        "history_count": len(raw.get("history", [])),
    }


def begin_qualification_attempt(
    *,
    qualification_id: str,
    payload_sha256: str,
    payload_bytes: int,
    network: str,
    state_path: Path = DEFAULT_STATE_PATH,
) -> dict[str, Any]:
    """Validate no conflicting attempt exists and persist UPLOAD_PENDING before upload."""
    idem_key = stable_qualification_idempotency_key(qualification_id, payload_sha256, network)
    raw = _load_raw_state(state_path)
    current = raw.get("current")

    if isinstance(current, dict):
        cur_status = str(current.get("status") or "")
        if current.get("idempotency_key") == idem_key and current.get("payload_sha256") != payload_sha256:
            raise QualificationStateConflictError(
                "Idempotency key conflict: payload SHA-256 differs from recorded attempt.",
                exit_code=1,
                state=cur_status,
            )
        if cur_status in ("UPLOAD_PENDING", "UPLOAD_OUTCOME_UNKNOWN"):
            raise QualificationStateConflictError(
                f"Blocked: prior qualification attempt is in {cur_status}; manual inspection/resolution required.",
                exit_code=3,
                state=cur_status,
            )
        if cur_status in ("UPLOADED", "VERIFIED"):
            raise QualificationStateConflictError(
                f"Blocked: qualification attempt already {cur_status} (tx={current.get('transaction_id')}).",
                exit_code=2,
                state=cur_status,
            )
        if cur_status == "FAILED":
            raw["history"].append(current)

    now = datetime.now(timezone.utc).isoformat()
    record = {
        "qualification_id": qualification_id,
        "idempotency_key": idem_key,
        "payload_sha256": payload_sha256,
        "payload_bytes": payload_bytes,
        "network": network,
        "status": "UPLOAD_PENDING",
        "transaction_id": None,
        "gateway_url": None,
        "retrieved_sha256": None,
        "retrieved_bytes": None,
        "error": None,
        "created_at": now,
        "updated_at": now,
    }
    raw["current"] = record
    _atomic_write_json(state_path, raw)
    return record


def record_qualification_outcome(
    *,
    status: str,
    state_path: Path = DEFAULT_STATE_PATH,
    transaction_id: str | None = None,
    gateway_url: str | None = None,
    retrieved_sha256: str | None = None,
    retrieved_bytes: int | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    """Persist outcome transition atomically without deleting history."""
    if status not in VALID_QUAL_STATES:
        raise ValueError(f"Unsupported qualification state: {status}")
    raw = _load_raw_state(state_path)
    current = raw.get("current")
    if not isinstance(current, dict):
        raise RuntimeError("No active qualification attempt to update.")

    current["status"] = status
    if transaction_id is not None:
        current["transaction_id"] = transaction_id
    if gateway_url is not None:
        current["gateway_url"] = gateway_url
    if retrieved_sha256 is not None:
        current["retrieved_sha256"] = retrieved_sha256
    if retrieved_bytes is not None:
        current["retrieved_bytes"] = retrieved_bytes
    if error is not None:
        current["error"] = error[:240]
    current["updated_at"] = datetime.now(timezone.utc).isoformat()
    raw["current"] = current
    _atomic_write_json(state_path, raw)
    return current


def resolve_qualification_state(
    *, note: str, state_path: Path = DEFAULT_STATE_PATH
) -> dict[str, Any]:
    """Archive current resolved/unknown attempt into history so a new attempt may be authorized."""
    raw = _load_raw_state(state_path)
    current = raw.get("current")
    if not isinstance(current, dict):
        return {"resolved": False, "detail": "No active qualification record to resolve."}
    current["resolved_note"] = note[:200]
    current["resolved_at"] = datetime.now(timezone.utc).isoformat()
    raw["history"].append(current)
    raw["current"] = None
    _atomic_write_json(state_path, raw)
    return {"resolved": True, "archived_status": current.get("status"), "history_count": len(raw["history"])}


def recover_qualification_state(
    adapter: Any, state_path: Path = DEFAULT_STATE_PATH
) -> dict[str, Any]:
    """Read-only recovery: inspect current record and verify gateway if transaction_id is known.

    Never submits a new upload or fabricates a transaction ID. Leaves unresolved outcomes blocked.
    """
    raw = _load_raw_state(state_path)
    current = raw.get("current")
    if not isinstance(current, dict):
        return {"recovered": False, "status": "NONE", "detail": "No active qualification record."}

    tx_id = current.get("transaction_id")
    expected_sha = current.get("payload_sha256")
    expected_bytes = current.get("payload_bytes")
    if not tx_id:
        return {
            "recovered": False,
            "status": str(current.get("status")),
            "detail": "No transaction_id recorded; outcome cannot be proven via gateway.",
        }

    ver = adapter.verify_gateway(str(tx_id), str(expected_sha))
    if ver.verified and ver.status == "VERIFIED" and ver.content_size == expected_bytes:
        updated = record_qualification_outcome(
            status="VERIFIED",
            state_path=state_path,
            retrieved_sha256=ver.retrieved_hash,
            retrieved_bytes=ver.content_size,
        )
        return {
            "recovered": True,
            "status": "VERIFIED",
            "transaction_id": tx_id,
            "detail": ver.detail,
            "record": updated,
        }

    return {
        "recovered": False,
        "status": str(current.get("status")),
        "transaction_id": tx_id,
        "gateway_status": ver.status,
        "detail": ver.detail,
    }
