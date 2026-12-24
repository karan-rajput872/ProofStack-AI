"""Adapter boundary for real Irys Datachain uploads (@irys/upload) and deterministic mock mode."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import ipaddress
import re
import socket
import subprocess
from typing import Any, Protocol
from urllib.parse import urlparse

import httpcore
import httpx

from app.core.config import Settings
from app.services.url_verification_service import _is_forbidden_ip

_TX_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,128}$")
_ETH_PRIVKEY_RE = re.compile(r"^(0x)?([0-9a-fA-F]{64})$")
_SECP256K1_N = int("FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141", 16)
_BRIDGE_SCRIPT = Path(__file__).resolve().parents[2] / "irys_bridge" / "upload.mjs"
_ASSESS_SCRIPT = Path(__file__).resolve().parents[2] / "irys_bridge" / "assess.mjs"
_FUND_SCRIPT = Path(__file__).resolve().parents[2] / "irys_bridge" / "fund.mjs"
_ALLOWED_ENV_KEYS = ("PATH", "SystemRoot", "COMSPEC", "TEMP", "TMP", "NODE_ENV")


@dataclass(frozen=True)
class IrysFundingAssessment:
    network: str
    token: str
    bundler_url: str
    payload_bytes: int
    price_atomic: str | None
    balance_atomic: str | None
    sufficient: bool
    funding_required_atomic: str | None
    funding_status: str
    wallet_configured: bool
    address: str | None
    detail: str
    transaction_submitted: bool = False


def build_synthetic_qualification_payload(probe_id: str | None = None) -> tuple[dict[str, Any], bytes, str]:
    """Build deterministic canonical synthetic payload for Devnet qualification only."""
    import uuid

    pid = probe_id or uuid.uuid4().hex
    obj = {
        "qualification_label": "PROOFSTACK_AI_IRYS_DEVNET_QUALIFICATION",
        "application": "ProofStack-AI",
        "schema_version": "2.0",
        "synthetic_probe": pid,
    }
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return obj, raw, hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True)
class IrysReadiness:
    enabled: bool
    configured: bool
    sdk_available: bool
    wallet_configured: bool
    network: str
    token: str
    gateway_url: str
    mainnet_allowed: bool
    is_mock: bool
    status: str  # DISABLED | NOT_CONFIGURED | INVALID_CONFIG | BLOCKED | READY
    detail: str
    rpc_configured: bool = False
    wallet_status: str = "BLOCKED_WALLET_NOT_CONFIGURED"
    funding_status: str = "BLOCKED_WALLET_NOT_CONFIGURED"


@dataclass(frozen=True)
class IrysUploadReceipt:
    transaction_id: str
    network: str
    token: str
    gateway_url: str
    uploader_address: str | None
    is_mock: bool
    raw_receipt: dict[str, Any]


@dataclass(frozen=True)
class IrysGatewayVerification:
    verified: bool
    retrieved_hash: str | None
    content_size: int | None
    status: str  # VERIFIED | MOCK_ONLY | HASH_MISMATCH | READBACK_FAILED
    detail: str


class IrysUploadError(RuntimeError):
    """Raised when an Irys upload or gateway verification fails."""

    def __init__(self, message: str, *, code: str = "irys_error") -> None:
        super().__init__(message)
        self.code = code


def validate_tx_id(tx_id: str) -> str:
    cleaned = (tx_id or "").strip()
    if not _TX_ID_RE.match(cleaned):
        raise ValueError("Invalid Irys transaction ID format.")
    return cleaned


def resolve_and_validate_gateway_url(
    gateway_url: str, *, resolve_dns: bool = True
) -> tuple[str, str, tuple[str, ...]]:
    """Validate IRYS_GATEWAY_URL and return (normalized_url, hostname, validated_ips)."""
    raw = (gateway_url or "").strip()
    if not raw or any(ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        raise ValueError("IRYS_GATEWAY_URL contains invalid characters.")
    parsed = urlparse(raw)
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ValueError("IRYS_GATEWAY_URL must be a valid https:// URL.")
    if parsed.username or parsed.password:
        raise ValueError("IRYS_GATEWAY_URL must not contain embedded credentials.")
    if parsed.query or parsed.fragment:
        raise ValueError("IRYS_GATEWAY_URL must not contain query strings or fragments.")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("IRYS_GATEWAY_URL contains an invalid port.") from exc
    if port not in (None, 443):
        raise ValueError("IRYS_GATEWAY_URL only supports standard HTTPS port 443.")

    host = parsed.hostname.lower().rstrip(".")
    if host in {"localhost", "localhost.localdomain", "metadata.google.internal"} or host.endswith(
        (".localhost", ".local", ".internal")
    ):
        raise ValueError("IRYS_GATEWAY_URL cannot target localhost or internal hostnames.")

    # Direct IP literal check (only when host is actually an IP literal)
    is_ip_literal = False
    try:
        ipaddress.ip_address(host)
        is_ip_literal = True
    except ValueError:
        is_ip_literal = False

    if is_ip_literal:
        if _is_forbidden_ip(host):
            raise ValueError("IRYS_GATEWAY_URL cannot target private, loopback, or reserved IP ranges.")
        return raw.rstrip("/"), host, (host,)

    validated_ips: list[str] = []
    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        except OSError as exc:
            raise ValueError("IRYS_GATEWAY_URL hostname could not be resolved.") from exc
        if not infos:
            raise ValueError("IRYS_GATEWAY_URL hostname resolved to no addresses.")
        for info in infos:
            ip_str = str(info[4][0])
            if _is_forbidden_ip(ip_str):
                raise ValueError("IRYS_GATEWAY_URL resolved to a forbidden IP address.")
            if ip_str not in validated_ips:
                validated_ips.append(ip_str)

    return raw.rstrip("/"), host, tuple(validated_ips)


def validate_gateway_url(gateway_url: str, *, resolve_dns: bool = True) -> str:
    normalized, _, _ = resolve_and_validate_gateway_url(gateway_url, resolve_dns=resolve_dns)
    return normalized


class _PinnedIPNetworkBackend(httpcore.SyncBackend):
    """Connects directly to pre-validated public IPs without performing a second DNS lookup."""

    def __init__(self, expected_host: str, pinned_ips: tuple[str, ...]) -> None:
        super().__init__()
        self._expected_host = expected_host.lower().rstrip(".")
        self._pinned_ips = pinned_ips

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Any = None,
    ) -> httpcore.NetworkStream:
        if host.lower().rstrip(".") != self._expected_host or port != 443:
            raise httpcore.ConnectError("Pinned gateway transport rejected unexpected host or port.")
        if not self._pinned_ips:
            raise httpcore.ConnectError("No validated public IP addresses available for gateway.")
        last_exc: Exception | None = None
        for pinned_ip in self._pinned_ips:
            if _is_forbidden_ip(pinned_ip):
                raise httpcore.ConnectError("Pinned gateway IP failed safety check.")
            try:
                return super().connect_tcp(
                    pinned_ip,
                    port,
                    timeout=timeout,
                    local_address=local_address,
                    socket_options=socket_options,
                )
            except Exception as exc:
                last_exc = exc
        raise last_exc or httpcore.ConnectError("Failed to connect to validated gateway IP.")


class _PinnedIPHTTPTransport(httpx.HTTPTransport):
    """HTTPS transport that pins socket connections to validated IPs while preserving TLS SNI/Host."""

    def __init__(self, expected_host: str, pinned_ips: tuple[str, ...]) -> None:
        super().__init__(verify=True, trust_env=False, http1=True, http2=False, retries=0)
        ssl_context = httpx.create_ssl_context(verify=True, trust_env=False)
        self._pool = httpcore.ConnectionPool(
            ssl_context=ssl_context,
            max_connections=10,
            max_keepalive_connections=0,
            http1=True,
            http2=False,
            retries=0,
            network_backend=_PinnedIPNetworkBackend(expected_host, pinned_ips),
        )


class IrysSdkProtocol(Protocol):
    def readiness(self) -> IrysReadiness: ...

    def assess_funding(self, payload_bytes: int = 1024) -> IrysFundingAssessment: ...

    def upload(
        self, payload: bytes, tags: list[dict[str, str]], *, idempotency_key: str
    ) -> IrysUploadReceipt: ...

    def verify_gateway(
        self, transaction_id: str, expected_sha256: str
    ) -> IrysGatewayVerification: ...


class MockIrysAdapter:
    """Deterministic offline mock Irys adapter. Never pretends to be on-chain."""

    _store: dict[str, bytes] = {}

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def readiness(self) -> IrysReadiness:
        return IrysReadiness(
            enabled=True,
            configured=True,
            sdk_available=True,
            wallet_configured=False,
            network=self._settings.irys_network,
            token=self._settings.irys_token,
            gateway_url=self._settings.irys_gateway_url.rstrip("/"),
            mainnet_allowed=False,
            is_mock=True,
            status="READY",
            detail="Mock Irys adapter active (deterministic local simulation; not on-chain).",
            rpc_configured=bool(self._settings.irys_rpc_url and self._settings.irys_rpc_url.strip()),
            wallet_status="MOCK_ONLY",
            funding_status="NOT_APPLICABLE_MOCK",
        )

    def assess_funding(self, payload_bytes: int = 1024) -> IrysFundingAssessment:
        return IrysFundingAssessment(
            network=self._settings.irys_network,
            token=self._settings.irys_token,
            bundler_url="mock://devnet.irys.xyz",
            payload_bytes=payload_bytes,
            price_atomic="0",
            balance_atomic="0",
            sufficient=True,
            funding_required_atomic="0",
            funding_status="NOT_APPLICABLE_MOCK",
            wallet_configured=False,
            address=None,
            detail="Mock funding assessment only (not on-chain).",
            transaction_submitted=False,
        )

    def upload(
        self, payload: bytes, tags: list[dict[str, str]], *, idempotency_key: str
    ) -> IrysUploadReceipt:
        digest = hashlib.sha256(payload).hexdigest()
        tx_id = f"mock-tx-{digest[:24]}"
        self._store[tx_id] = payload
        gw = self._settings.irys_gateway_url.rstrip("/")
        return IrysUploadReceipt(
            transaction_id=tx_id,
            network=self._settings.irys_network,
            token=self._settings.irys_token,
            gateway_url=f"{gw}/{tx_id}",
            uploader_address="0x0000000000000000000000000000000000000000",
            is_mock=True,
            raw_receipt={
                "id": tx_id,
                "mode": "mock",
                "idempotency_key": idempotency_key,
                "tags": tags,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    def verify_gateway(
        self, transaction_id: str, expected_sha256: str
    ) -> IrysGatewayVerification:
        tx_id = validate_tx_id(transaction_id)
        data = self._store.get(tx_id)
        if data is None:
            return IrysGatewayVerification(
                verified=False,
                retrieved_hash=None,
                content_size=None,
                status="READBACK_FAILED",
                detail="Mock transaction payload not found in local mock store.",
            )
        actual_hash = hashlib.sha256(data).hexdigest()
        if actual_hash != expected_sha256:
            return IrysGatewayVerification(
                verified=False,
                retrieved_hash=actual_hash,
                content_size=len(data),
                status="HASH_MISMATCH",
                detail="Mock payload hash mismatch.",
            )
        return IrysGatewayVerification(
            verified=True,
            retrieved_hash=actual_hash,
            content_size=len(data),
            status="MOCK_ONLY",
            detail="Verified against local mock store only (not real Irys network).",
        )


class NodeIrysSdkAdapter:
    """Real Irys SDK adapter using isolated Node.js bridge (@irys/upload + @irys/upload-ethereum)."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _bridge_ready(self) -> bool:
        node_modules = _BRIDGE_SCRIPT.parent / "node_modules" / "@irys" / "upload"
        return _BRIDGE_SCRIPT.is_file() and node_modules.is_dir()

    def readiness(self) -> IrysReadiness:
        gw = self._settings.irys_gateway_url.rstrip("/")
        sdk_ok = self._bridge_ready()
        wallet_present = self._settings.irys_signer_configured()
        key_match = _ETH_PRIVKEY_RE.match((self._settings.irys_signer_private_key or "").strip()) if wallet_present else None
        wallet_valid = bool(key_match and 1 <= int(key_match.group(2), 16) < _SECP256K1_N)
        rpc_ok = bool(self._settings.irys_rpc_url and self._settings.irys_rpc_url.strip())
        wallet_status = (
            "READY"
            if wallet_valid
            else ("INVALID_WALLET" if wallet_present else "BLOCKED_WALLET_NOT_CONFIGURED")
        )
        funding_status = (
            "REQUIRES_LIVE_FUNDING_CHECK" if wallet_valid else "BLOCKED_WALLET_NOT_CONFIGURED"
        )

        if not self._settings.irys_enabled:
            return IrysReadiness(
                enabled=False,
                configured=False,
                sdk_available=sdk_ok,
                wallet_configured=wallet_valid,
                network=self._settings.irys_network,
                token=self._settings.irys_token,
                gateway_url=gw,
                mainnet_allowed=self._settings.irys_allow_mainnet,
                is_mock=False,
                status="DISABLED",
                detail="Irys Datachain uploads are disabled (IRYS_ENABLED=false).",
                rpc_configured=rpc_ok,
                wallet_status="DISABLED" if not wallet_present else wallet_status,
                funding_status="DISABLED",
            )

        if self._settings.irys_network == "mainnet" and not self._settings.irys_allow_mainnet:
            return IrysReadiness(
                enabled=True,
                configured=False,
                sdk_available=sdk_ok,
                wallet_configured=wallet_valid,
                network="mainnet",
                token=self._settings.irys_token,
                gateway_url=gw,
                mainnet_allowed=False,
                is_mock=False,
                status="BLOCKED",
                detail="Mainnet uploads are blocked unless IRYS_ALLOW_MAINNET=true.",
                rpc_configured=rpc_ok,
                wallet_status=wallet_status,
                funding_status=funding_status,
            )

        if not (sdk_ok and wallet_present and rpc_ok):
            missing = []
            if not sdk_ok:
                missing.append("@irys/upload bridge")
            if not wallet_present:
                missing.append("IRYS_SIGNER_PRIVATE_KEY (BLOCKED_WALLET_NOT_CONFIGURED)")
            if not rpc_ok:
                missing.append("IRYS_RPC_URL")
            return IrysReadiness(
                enabled=True,
                configured=False,
                sdk_available=sdk_ok,
                wallet_configured=wallet_valid,
                network=self._settings.irys_network,
                token=self._settings.irys_token,
                gateway_url=gw,
                mainnet_allowed=self._settings.irys_allow_mainnet,
                is_mock=False,
                status="NOT_CONFIGURED",
                detail=f"Missing Irys prerequisites: {', '.join(missing)}.",
                rpc_configured=rpc_ok,
                wallet_status=wallet_status,
                funding_status=funding_status,
            )

        # Validate configured values without exposing secrets
        if self._settings.irys_network not in ("devnet", "mainnet") or self._settings.irys_token != "ethereum":
            return IrysReadiness(
                enabled=True,
                configured=True,
                sdk_available=sdk_ok,
                wallet_configured=wallet_valid,
                network=self._settings.irys_network,
                token=self._settings.irys_token,
                gateway_url=gw,
                mainnet_allowed=self._settings.irys_allow_mainnet,
                is_mock=False,
                status="INVALID_CONFIG",
                detail="Unsupported IRYS_NETWORK or IRYS_TOKEN configuration.",
                rpc_configured=rpc_ok,
                wallet_status=wallet_status,
                funding_status=funding_status,
            )
        if not wallet_valid:
            return IrysReadiness(
                enabled=True,
                configured=True,
                sdk_available=sdk_ok,
                wallet_configured=False,
                network=self._settings.irys_network,
                token=self._settings.irys_token,
                gateway_url=gw,
                mainnet_allowed=self._settings.irys_allow_mainnet,
                is_mock=False,
                status="INVALID_CONFIG",
                detail="IRYS_SIGNER_PRIVATE_KEY is not a valid 64-hex Ethereum private key.",
                rpc_configured=rpc_ok,
                wallet_status="INVALID_WALLET",
                funding_status="BLOCKED_WALLET_NOT_CONFIGURED",
            )
        rpc_parsed = urlparse((self._settings.irys_rpc_url or "").strip())
        rpc_host = (rpc_parsed.hostname or "").lower().rstrip(".")
        if (
            rpc_parsed.scheme.lower() != "https"
            or not rpc_host
            or rpc_parsed.username
            or rpc_parsed.password
            or rpc_host in {"localhost", "localhost.localdomain", "metadata.google.internal"}
            or rpc_host.endswith((".localhost", ".local", ".internal"))
        ):
            return IrysReadiness(
                enabled=True,
                configured=True,
                sdk_available=sdk_ok,
                wallet_configured=wallet_valid,
                network=self._settings.irys_network,
                token=self._settings.irys_token,
                gateway_url=gw,
                mainnet_allowed=self._settings.irys_allow_mainnet,
                is_mock=False,
                status="INVALID_CONFIG",
                detail="IRYS_RPC_URL must be a valid public https:// URL without embedded credentials.",
                rpc_configured=rpc_ok,
                wallet_status=wallet_status,
                funding_status=funding_status,
            )
        try:
            validate_gateway_url(self._settings.irys_gateway_url, resolve_dns=False)
        except ValueError as exc:
            return IrysReadiness(
                enabled=True,
                configured=True,
                sdk_available=sdk_ok,
                wallet_configured=wallet_valid,
                network=self._settings.irys_network,
                token=self._settings.irys_token,
                gateway_url=gw,
                mainnet_allowed=self._settings.irys_allow_mainnet,
                is_mock=False,
                status="INVALID_CONFIG",
                detail=str(exc),
                rpc_configured=rpc_ok,
                wallet_status=wallet_status,
                funding_status=funding_status,
            )

        return IrysReadiness(
            enabled=True,
            configured=True,
            sdk_available=True,
            wallet_configured=True,
            network=self._settings.irys_network,
            token=self._settings.irys_token,
            gateway_url=gw,
            mainnet_allowed=self._settings.irys_allow_mainnet,
            is_mock=False,
            status="READY",
            detail=f"Ready for Irys {self._settings.irys_network} uploads.",
            rpc_configured=True,
            wallet_status="READY",
            funding_status="REQUIRES_LIVE_FUNDING_CHECK",
        )

    def _validate_rpc_preflight_policy(self) -> tuple[bool, str, str, str, str, tuple[str, ...]]:
        """Validate read-only Devnet RPC preflight policy without requiring a signer or SDK bridge."""
        if not self._settings.irys_enabled:
            return False, "BLOCKED", "Irys Datachain uploads are disabled (IRYS_ENABLED=false).", "", "", ()
        if self._settings.irys_network != "devnet" or self._settings.irys_allow_mainnet:
            return (
                False,
                "BLOCKED",
                "Read-only Devnet RPC preflight requires IRYS_NETWORK=devnet and IRYS_ALLOW_MAINNET=false.",
                "",
                "",
                (),
            )
        if self._settings.irys_token != "ethereum":
            return False, "FAIL", "Unsupported IRYS_TOKEN configuration; expected ethereum.", "", "", ()
        rpc_url = (self._settings.irys_rpc_url or "").strip()
        if not rpc_url:
            return False, "BLOCKED", "Missing IRYS_RPC_URL.", "", "", ()
        try:
            normalized_rpc, rpc_host, rpc_ips = resolve_and_validate_gateway_url(rpc_url, resolve_dns=True)
        except ValueError as exc:
            sanitized = str(exc).replace("IRYS_GATEWAY_URL", "IRYS_RPC_URL")
            return False, "FAIL", f"RPC URL validation failed: {sanitized}", "", "", ()
        return True, "READY", "RPC preflight policy valid.", normalized_rpc, rpc_host, rpc_ips

    def probe_rpc_status(self) -> tuple[bool, str, str]:
        """Verify read-only RPC reachability via eth_chainId without requiring a wallet or SDK bridge.

        Returns (ok, status, detail) where status is 'PASS', 'BLOCKED', or 'FAIL'.
        """
        ok_policy, policy_status, policy_detail, rpc_url, rpc_host, rpc_ips = (
            self._validate_rpc_preflight_policy()
        )
        if not ok_policy:
            return False, policy_status, policy_detail

        try:
            with _PinnedIPHTTPTransport(rpc_host, rpc_ips) as transport:
                with httpx.Client(
                    transport=transport,
                    timeout=httpx.Timeout(connect=5.0, read=10.0, write=5.0, pool=5.0),
                    follow_redirects=False,
                    trust_env=False,
                ) as client:
                    resp = client.post(
                        rpc_url,
                        json={"jsonrpc": "2.0", "method": "eth_chainId", "params": [], "id": 1},
                    )
                    if 300 <= resp.status_code < 400:
                        return False, "FAIL", f"RPC redirect rejected (HTTP {resp.status_code})."
                    resp.raise_for_status()
                    body = resp.json()
                    chain_id = body.get("result") if isinstance(body, dict) else None
                    if not isinstance(chain_id, str) or not chain_id.strip():
                        return False, "FAIL", "RPC responded without eth_chainId result."
                    norm_chain_id = chain_id.strip().lower()
                    if norm_chain_id != "0xaa36a7":
                        return (
                            False,
                            "FAIL",
                            f"Unexpected eth_chainId '{norm_chain_id}' for Irys Devnet; expected Ethereum Sepolia ('0xaa36a7').",
                        )
                    return True, "PASS", f"RPC reachable (eth_chainId={norm_chain_id}, Ethereum Sepolia)."
        except Exception as exc:
            return False, "FAIL", f"RPC probe failed: {type(exc).__name__}"

    def probe_rpc(self) -> tuple[bool, str]:
        """Verify RPC reachability via read-only eth_chainId without broadcasting any transaction."""
        ok, _status, detail = self.probe_rpc_status()
        return ok, detail

    def assess_funding(self, payload_bytes: int = 1024) -> IrysFundingAssessment:
        """Read-only Irys Devnet price and balance assessment via assess.mjs. Never funds or uploads."""
        net = self._settings.irys_network
        tok = self._settings.irys_token
        bundler_url = "https://uploader.irys.xyz" if net == "mainnet" else "https://devnet.irys.xyz"
        if net == "mainnet" and not self._settings.irys_allow_mainnet:
            return IrysFundingAssessment(
                network=net,
                token=tok,
                bundler_url=bundler_url,
                payload_bytes=payload_bytes,
                price_atomic=None,
                balance_atomic=None,
                sufficient=False,
                funding_required_atomic=None,
                funding_status="BLOCKED",
                wallet_configured=self._settings.irys_signer_configured(),
                address=None,
                detail="Mainnet is blocked unless IRYS_ALLOW_MAINNET=true.",
                transaction_submitted=False,
            )
        if not (_ASSESS_SCRIPT.is_file() and (_BRIDGE_SCRIPT.parent / "node_modules" / "@irys" / "upload").is_dir()):
            return IrysFundingAssessment(
                network=net,
                token=tok,
                bundler_url=bundler_url,
                payload_bytes=payload_bytes,
                price_atomic=None,
                balance_atomic=None,
                sufficient=False,
                funding_required_atomic=None,
                funding_status="FUNDING_CHECK_FAILED",
                wallet_configured=self._settings.irys_signer_configured(),
                address=None,
                detail="Irys assessment bridge is unavailable.",
                transaction_submitted=False,
            )
        env: dict[str, str] = {k: os.environ[k] for k in _ALLOWED_ENV_KEYS if k in os.environ}
        env["IRYS_NETWORK"] = net
        env["IRYS_TOKEN"] = tok
        env["IRYS_ALLOW_MAINNET"] = "true" if self._settings.irys_allow_mainnet else "false"
        env["IRYS_PAYLOAD_BYTES"] = str(max(1, int(payload_bytes)))
        if self._settings.irys_signer_configured():
            env["IRYS_SIGNER_PRIVATE_KEY"] = (self._settings.irys_signer_private_key or "").strip()
        if self._settings.irys_rpc_url and self._settings.irys_rpc_url.strip():
            env["IRYS_RPC_URL"] = self._settings.irys_rpc_url.strip()
        try:
            proc = subprocess.run(
                ["node", str(_ASSESS_SCRIPT)],
                env=env,
                capture_output=True,
                timeout=15.0,
            )
        except Exception as exc:
            return IrysFundingAssessment(
                network=net,
                token=tok,
                bundler_url=bundler_url,
                payload_bytes=payload_bytes,
                price_atomic=None,
                balance_atomic=None,
                sufficient=False,
                funding_required_atomic=None,
                funding_status="FUNDING_CHECK_FAILED",
                wallet_configured=self._settings.irys_signer_configured(),
                address=None,
                detail=f"Funding assessment failed: {type(exc).__name__}",
                transaction_submitted=False,
            )
        if proc.returncode != 0:
            raw_err = proc.stderr.decode("utf-8", errors="replace").strip()[:240]
            for secret in (self._settings.irys_signer_private_key, self._settings.irys_rpc_url):
                if secret and secret.strip():
                    raw_err = raw_err.replace(secret.strip(), "[REDACTED]")
            return IrysFundingAssessment(
                network=net,
                token=tok,
                bundler_url=bundler_url,
                payload_bytes=payload_bytes,
                price_atomic=None,
                balance_atomic=None,
                sufficient=False,
                funding_required_atomic=None,
                funding_status="FUNDING_CHECK_FAILED",
                wallet_configured=self._settings.irys_signer_configured(),
                address=None,
                detail=raw_err or "Funding assessment failed.",
                transaction_submitted=False,
            )
        data = json.loads(proc.stdout.decode("utf-8"))
        return IrysFundingAssessment(
            network=str(data.get("network", net)),
            token=str(data.get("token", tok)),
            bundler_url=str(data.get("bundler_url", bundler_url)),
            payload_bytes=int(data.get("payload_bytes", payload_bytes)),
            price_atomic=data.get("price_atomic"),
            balance_atomic=data.get("balance_atomic"),
            sufficient=bool(data.get("sufficient", False)),
            funding_required_atomic=data.get("funding_required_atomic"),
            funding_status=str(data.get("funding_status", "FUNDING_STATUS_UNKNOWN")),
            wallet_configured=bool(data.get("wallet_configured", False)),
            address=data.get("address"),
            detail=f"Price={data.get('price_atomic')} atomic; status={data.get('funding_status')}.",
            transaction_submitted=False,
        )

    def dry_run_devnet_funding(
        self,
        *,
        payload_bytes: int = 1024,
        max_principal_wei: int = 10_000_000_000_000_000,
        state_path: Path | None = None,
        expected_principal_wei: str | None = None,
        expected_recipient: str | None = None,
        authorized_principal_wei: str | None = None,
    ) -> dict[str, Any]:
        """Strictly read-only live assessment via fund.mjs (never creates, signs, or broadcasts a tx)."""
        from app.integrations.irys_funding_state import DEFAULT_FUNDING_STATE_PATH, inspect_funding_state

        target_state_path = state_path or DEFAULT_FUNDING_STATE_PATH
        lock_exists = target_state_path.with_suffix(".lock").exists()
        st_info = inspect_funding_state(target_state_path)
        current_op = st_info.get("current")
        cur_status = str(current_op.get("status")) if isinstance(current_op, dict) else "NO_PREVIOUS_TRANSACTION"

        if self._settings.irys_network != "devnet" or self._settings.irys_allow_mainnet:
            return {
                "ok": False,
                "exit_code": 2,
                "status": "MAINNET_BLOCKED",
                "error": "Dry run is strictly restricted to Devnet with IRYS_ALLOW_MAINNET=false.",
                "funding_state": cur_status,
                "lockfile_active": lock_exists,
                "authorization_status": "NOT_AUTHORIZED",
                "execution_lock_status": "LOCKED",
                "transaction_submitted": False,
                "upload_performed": False,
            }
        if not _FUND_SCRIPT.is_file():
            return {
                "ok": False,
                "exit_code": 1,
                "status": "FUNDING_FAILED",
                "error": "Irys funding bridge script is unavailable.",
                "funding_state": cur_status,
                "lockfile_active": lock_exists,
                "authorization_status": "NOT_AUTHORIZED",
                "execution_lock_status": "LOCKED",
                "transaction_submitted": False,
                "upload_performed": False,
            }

        env: dict[str, str] = {k: os.environ[k] for k in _ALLOWED_ENV_KEYS if k in os.environ}
        env["IRYS_ENABLED"] = "false"
        env["IRYS_FUNDING_DRY_RUN"] = "true"
        env["IRYS_FUNDING_AUTHORIZED"] = "false"
        env["IRYS_FUNDING_UNLOCK"] = "false"
        env["IRYS_NETWORK"] = self._settings.irys_network
        env["IRYS_TOKEN"] = self._settings.irys_token
        env["IRYS_ALLOW_MAINNET"] = "true" if self._settings.irys_allow_mainnet else "false"
        env["IRYS_PAYLOAD_BYTES"] = str(max(1, int(payload_bytes)))
        env["IRYS_FUNDING_MAX_WEI"] = str(max(1, int(max_principal_wei)))
        if self._settings.irys_signer_configured():
            env["IRYS_SIGNER_PRIVATE_KEY"] = (self._settings.irys_signer_private_key or "").strip()
        if self._settings.irys_rpc_url and self._settings.irys_rpc_url.strip():
            env["IRYS_RPC_URL"] = self._settings.irys_rpc_url.strip()

        proc = subprocess.run(["node", str(_FUND_SCRIPT)], env=env, capture_output=True, timeout=30.0)
        raw_out = (proc.stdout or proc.stderr).decode("utf-8", errors="replace").strip()
        for secret in (self._settings.irys_signer_private_key, self._settings.irys_rpc_url):
            if secret and secret.strip():
                raw_out = raw_out.replace(secret.strip(), "[REDACTED]")
        try:
            parsed = json.loads(raw_out)
        except Exception:
            parsed = {
                "ok": False,
                "status": "FUNDING_FAILED",
                "error": raw_out[:240] or "Dry run bridge failed.",
            }
        parsed["exit_code"] = proc.returncode
        parsed["funding_state"] = cur_status
        parsed["lockfile_active"] = lock_exists
        parsed["authorization_status"] = "NOT_AUTHORIZED"
        parsed["execution_lock_status"] = "LOCKED"
        parsed["transaction_submitted"] = False
        parsed["upload_performed"] = False
        return parsed

    def execute_devnet_funding(
        self,
        *,
        payload_bytes: int = 1024,
        authorized: bool = False,
        unlock_execution: bool = False,
        max_principal_wei: int = 10_000_000_000_000_000,
        state_path: Path | None = None,
        expected_principal_wei: str | None = None,
        expected_recipient: str | None = None,
        authorized_principal_wei: str | None = None,
    ) -> dict[str, Any]:
        """Run fund.mjs with strict Devnet-only policy, durable state, and hard execution lock."""
        from app.integrations.irys_funding_state import (
            DEFAULT_FUNDING_STATE_PATH,
            FundingStateConflictError,
            begin_funding_operation,
            record_funding_outcome,
        )

        if not authorized:
            return {
                "ok": False,
                "exit_code": 2,
                "status": "FUNDING_AUTHORIZATION_REQUIRED",
                "error": "Explicit funding authorization is required.",
                "transaction_submitted": False,
            }
        if self._settings.irys_network != "devnet" or self._settings.irys_allow_mainnet:
            return {
                "ok": False,
                "exit_code": 2,
                "status": "MAINNET_BLOCKED",
                "error": "Funding is strictly restricted to Devnet with IRYS_ALLOW_MAINNET=false.",
                "transaction_submitted": False,
            }
        if not self._settings.irys_enabled:
            return {
                "ok": False,
                "exit_code": 2,
                "status": "IRYS_DISABLED",
                "error": "IRYS_ENABLED=true is required for funding.",
                "transaction_submitted": False,
            }
        if not _FUND_SCRIPT.is_file():
            return {
                "ok": False,
                "exit_code": 1,
                "status": "FUNDING_FAILED",
                "error": "Irys funding bridge script is unavailable.",
                "transaction_submitted": False,
            }

        target_state_path = state_path or DEFAULT_FUNDING_STATE_PATH
        op_record: dict[str, Any] | None = None
        if unlock_execution:
            try:
                op_record = begin_funding_operation(
                    network=self._settings.irys_network,
                    token=self._settings.irys_token,
                    address="pending",
                    requested_principal_wei="0",
                    initial_state="PREFLIGHT",
                    state_path=target_state_path,
                )
            except FundingStateConflictError as exc:
                return {
                    "ok": False,
                    "exit_code": exc.exit_code,
                    "status": exc.state,
                    "error": str(exc),
                    "transaction_submitted": False,
                }

        env: dict[str, str] = {k: os.environ[k] for k in _ALLOWED_ENV_KEYS if k in os.environ}
        env["IRYS_ENABLED"] = "true" if self._settings.irys_enabled else "false"
        env["IRYS_FUNDING_AUTHORIZED"] = "true"
        env["IRYS_FUNDING_UNLOCK"] = "true" if unlock_execution else "false"
        env["IRYS_NETWORK"] = self._settings.irys_network
        env["IRYS_TOKEN"] = self._settings.irys_token
        env["IRYS_ALLOW_MAINNET"] = "true" if self._settings.irys_allow_mainnet else "false"
        env["IRYS_PAYLOAD_BYTES"] = str(max(1, int(payload_bytes)))
        env["IRYS_FUNDING_MAX_WEI"] = str(max(1, int(max_principal_wei)))
        if authorized_principal_wei:
            env["IRYS_AUTHORIZED_PRINCIPAL_WEI"] = str(authorized_principal_wei).strip()
        if expected_principal_wei:
            env["IRYS_EXPECTED_PRINCIPAL_WEI"] = str(expected_principal_wei).strip()
        if expected_recipient:
            env["IRYS_EXPECTED_RECIPIENT"] = str(expected_recipient).strip()
        if unlock_execution:
            env["IRYS_FUNDING_STATE_FILE"] = str(target_state_path)
        if self._settings.irys_signer_configured():
            env["IRYS_SIGNER_PRIVATE_KEY"] = (self._settings.irys_signer_private_key or "").strip()
        if self._settings.irys_rpc_url and self._settings.irys_rpc_url.strip():
            env["IRYS_RPC_URL"] = self._settings.irys_rpc_url.strip()
        try:
            proc = subprocess.run(["node", str(_FUND_SCRIPT)], env=env, capture_output=True, timeout=120.0)
        except subprocess.TimeoutExpired:
            if op_record is not None:
                try:
                    record_funding_outcome(
                        status="FUNDING_OUTCOME_UNKNOWN",
                        state_path=target_state_path,
                        error="Funding bridge timed out; reconcile existing state before any retry.",
                    )
                except Exception:
                    pass
            return {
                "ok": False,
                "exit_code": 3,
                "status": "FUNDING_OUTCOME_UNKNOWN",
                "error": "Funding bridge timed out; do not blindly retry.",
                "transaction_submitted": True,
            }
        raw_out = (proc.stdout or proc.stderr).decode("utf-8", errors="replace").strip()
        for secret in (self._settings.irys_signer_private_key, self._settings.irys_rpc_url):
            if secret and secret.strip():
                raw_out = raw_out.replace(secret.strip(), "[REDACTED]")
        try:
            parsed = json.loads(raw_out)
            parsed.setdefault("exit_code", proc.returncode)
            if op_record is not None:
                parsed.setdefault("operation_id", op_record.get("operation_id"))
            return parsed
        except Exception:
            if op_record is not None:
                try:
                    record_funding_outcome(
                        status="FUNDING_FAILED",
                        state_path=target_state_path,
                        error=raw_out[:200] or "Funding bridge returned invalid JSON.",
                    )
                except Exception:
                    pass
            return {
                "ok": False,
                "exit_code": proc.returncode or 1,
                "status": "FUNDING_FAILED",
                "error": raw_out[:240] or "Funding bridge failed.",
                "transaction_submitted": False,
            }

    def _build_bridge_env(self, tags: list[dict[str, str]], idempotency_key: str) -> dict[str, str]:
        env: dict[str, str] = {}
        for k in _ALLOWED_ENV_KEYS:
            val = os.environ.get(k)
            if val is not None:
                env[k] = val
        env["IRYS_SIGNER_PRIVATE_KEY"] = (self._settings.irys_signer_private_key or "").strip()
        env["IRYS_RPC_URL"] = (self._settings.irys_rpc_url or "").strip()
        env["IRYS_NETWORK"] = self._settings.irys_network
        env["IRYS_TOKEN"] = self._settings.irys_token
        env["IRYS_ALLOW_MAINNET"] = "true" if self._settings.irys_allow_mainnet else "false"
        env["IRYS_UPLOAD_MAX_BYTES"] = str(self._settings.irys_upload_max_bytes)
        env["IRYS_TAGS_JSON"] = json.dumps(tags)
        env["IRYS_IDEMPOTENCY_KEY"] = idempotency_key
        return env

    def upload(
        self, payload: bytes, tags: list[dict[str, str]], *, idempotency_key: str
    ) -> IrysUploadReceipt:
        ready = self.readiness()
        if ready.status != "READY":
            raise IrysUploadError(ready.detail, code=f"irys_{ready.status.lower()}")
        if not payload:
            raise IrysUploadError("Payload cannot be empty.", code="invalid_input")
        if len(payload) > self._settings.irys_upload_max_bytes:
            raise IrysUploadError(
                f"Payload exceeds IRYS_UPLOAD_MAX_BYTES ({self._settings.irys_upload_max_bytes}).",
                code="payload_too_large",
            )

        gw = validate_gateway_url(self._settings.irys_gateway_url)
        env = self._build_bridge_env(tags, idempotency_key)

        try:
            proc = subprocess.run(
                ["node", str(_BRIDGE_SCRIPT)],
                input=payload,
                env=env,
                capture_output=True,
                timeout=self._settings.irys_upload_timeout_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            raise IrysUploadError(
                "Irys SDK upload timed out; remote upload outcome is unknown.",
                code="upload_outcome_unknown",
            ) from exc
        except FileNotFoundError as exc:
            raise IrysUploadError("Node.js runtime not found for Irys SDK.", code="sdk_unavailable") from exc

        if proc.returncode != 0:
            raw_err = proc.stderr.decode("utf-8", errors="replace").strip()[:240]
            err_code = "upload_failed"
            err_msg = raw_err or "unknown error"
            try:
                parsed_err = json.loads(raw_err)
                if isinstance(parsed_err, dict):
                    err_code = str(parsed_err.get("error_code") or err_code)
                    err_msg = str(parsed_err.get("message") or err_msg)
            except Exception:
                pass
            for secret in (self._settings.irys_signer_private_key, self._settings.irys_rpc_url):
                if secret and secret.strip():
                    err_msg = err_msg.replace(secret.strip(), "[REDACTED]")
            raise IrysUploadError(f"Irys SDK upload failed: {err_msg}", code=err_code)

        try:
            receipt = json.loads(proc.stdout.decode("utf-8"))
            tx_id = validate_tx_id(str(receipt["id"]))
        except Exception as exc:
            raise IrysUploadError("Irys SDK returned an invalid receipt.", code="invalid_receipt") from exc

        return IrysUploadReceipt(
            transaction_id=tx_id,
            network=self._settings.irys_network,
            token=self._settings.irys_token,
            gateway_url=f"{gw}/{tx_id}",
            uploader_address=receipt.get("address"),
            is_mock=False,
            raw_receipt=receipt,
        )

    def verify_gateway(
        self, transaction_id: str, expected_sha256: str
    ) -> IrysGatewayVerification:
        try:
            tx_id = validate_tx_id(transaction_id)
            gw, host, pinned_ips = resolve_and_validate_gateway_url(
                self._settings.irys_gateway_url, resolve_dns=True
            )
        except ValueError as exc:
            return IrysGatewayVerification(
                verified=False,
                retrieved_hash=None,
                content_size=None,
                status="INVALID_GATEWAY_URL",
                detail=str(exc),
            )

        target_url = f"{gw}/{tx_id}"
        max_bytes = max(int(self._settings.irys_upload_max_bytes), 1024 * 1024)
        timeout = httpx.Timeout(connect=10.0, read=20.0, write=10.0, pool=10.0)
        hasher = hashlib.sha256()
        total_bytes = 0
        allowed_cdn_suffixes = (".datasprite-cdn.com", ".irys.xyz", ".arweave.net")

        def _stream_pinned(req_url: str, req_host: str, req_ips: tuple[str, ...], *, allow_cdn_redirect: bool) -> IrysGatewayVerification | None:
            nonlocal total_bytes
            with _PinnedIPHTTPTransport(req_host, req_ips) as transport:
                with httpx.Client(
                    transport=transport,
                    timeout=timeout,
                    follow_redirects=False,
                    trust_env=False,
                ) as client:
                    with client.stream("GET", req_url) as resp:
                        if 300 <= resp.status_code < 400:
                            loc = (resp.headers.get("Location") or "").strip()
                            if allow_cdn_redirect and loc:
                                loc_parsed = urlparse(loc)
                                loc_host = (loc_parsed.hostname or "").lower().rstrip(".")
                                if loc_parsed.scheme.lower() == "https" and any(
                                    loc_host.endswith(sfx) for sfx in allowed_cdn_suffixes
                                ):
                                    norm_loc, r_host, r_ips = resolve_and_validate_gateway_url(loc, resolve_dns=True)
                                    return _stream_pinned(norm_loc, r_host, r_ips, allow_cdn_redirect=False)
                            return IrysGatewayVerification(
                                verified=False,
                                retrieved_hash=None,
                                content_size=None,
                                status="READBACK_FAILED",
                                detail=f"Gateway redirect rejected (HTTP {resp.status_code}).",
                            )
                        if resp.status_code == 404:
                            return IrysGatewayVerification(
                                verified=False,
                                retrieved_hash=None,
                                content_size=None,
                                status="NOT_FOUND",
                                detail="Transaction not found on Irys gateway (HTTP 404).",
                            )
                        resp.raise_for_status()

                        cl_raw = resp.headers.get("Content-Length")
                        if cl_raw and cl_raw.isdigit() and int(cl_raw) > max_bytes:
                            return IrysGatewayVerification(
                                verified=False,
                                retrieved_hash=None,
                                content_size=int(cl_raw),
                                status="RESPONSE_TOO_LARGE",
                                detail=f"Gateway Content-Length exceeded {max_bytes} byte limit.",
                            )

                        for chunk in resp.iter_bytes(chunk_size=16384):
                            if not chunk:
                                continue
                            total_bytes += len(chunk)
                            if total_bytes > max_bytes:
                                return IrysGatewayVerification(
                                    verified=False,
                                    retrieved_hash=None,
                                    content_size=total_bytes,
                                    status="RESPONSE_TOO_LARGE",
                                    detail=f"Gateway stream aborted after exceeding {max_bytes} byte limit.",
                                )
                            hasher.update(chunk)
            return None

        try:
            early = _stream_pinned(target_url, host, pinned_ips, allow_cdn_redirect=True)
            if early is not None:
                return early
        except Exception as exc:
            return IrysGatewayVerification(
                verified=False,
                retrieved_hash=None,
                content_size=None,
                status="READBACK_FAILED",
                detail=f"Gateway read-back failed: {type(exc).__name__}",
            )

        actual_hash = hasher.hexdigest()
        if actual_hash != expected_sha256:
            return IrysGatewayVerification(
                verified=False,
                retrieved_hash=actual_hash,
                content_size=total_bytes,
                status="HASH_MISMATCH",
                detail="Gateway payload SHA-256 does not match uploaded manifest hash.",
            )
        return IrysGatewayVerification(
            verified=True,
            retrieved_hash=actual_hash,
            content_size=total_bytes,
            status="VERIFIED",
            detail="Gateway read-back succeeded and SHA-256 verified.",
        )


def build_irys_sdk_adapter(settings: Settings, *, allow_mock: bool = False) -> IrysSdkProtocol:
    if (settings.irys_use_mock or allow_mock) and not settings.irys_enabled:
        return MockIrysAdapter(settings)
    return NodeIrysSdkAdapter(settings)
