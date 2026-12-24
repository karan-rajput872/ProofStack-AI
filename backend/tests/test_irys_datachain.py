"""Offline & mocked tests for Irys Datachain integration & security hardening (Phases 3-13)."""

from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import socket
import subprocess

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import Base, build_engine, get_db
from app.integrations.irys_sdk_adapter import (
    IrysUploadError,
    NodeIrysSdkAdapter,
    _PinnedIPNetworkBackend,
    resolve_and_validate_gateway_url,
    validate_gateway_url,
    validate_tx_id,
)
from app.main import create_app
from app.models.irys import IrysArtifact, IrysTransaction
from app.services.irys_storage_service import canonical_manifest_bytes, stable_idempotency_key


def _make_client(tmp_path: Path, **overrides) -> tuple[TestClient, sessionmaker]:
    db_file = tmp_path / "irys_test.db"
    kwargs = {
        "app_env": "production",
        "execution_mode": "demo",
        "auth_secret_key": "irys-test-super-secret-signing-key-32c!",
        "database_url": None,
        "dev_database_url": f"sqlite:///{db_file.as_posix()}",
        "cors_allowed_origins": "https://proofstack-ai.vercel.app",
        "upload_storage_dir": (tmp_path / "uploads").as_posix(),
        "irys_blackboard_dir": (tmp_path / "blackboard").as_posix(),
        "irys_integration_mode": "unconfigured",
        "rate_limit_enabled": False,
    }
    kwargs.update(overrides)
    cfg = Settings(**kwargs)
    engine = build_engine(cfg.effective_database_url)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def _override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_db] = _override_db
    return TestClient(app, base_url="https://testserver"), factory


class _FakeStreamResponse:
    def __init__(self, status_code: int, chunks: list[bytes], headers: dict[str, str] | None = None) -> None:
        self.status_code = status_code
        self._chunks = chunks
        self.headers = headers or {}

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                f"HTTP {self.status_code}",
                request=httpx.Request("GET", "https://gateway.irys.xyz/test"),
                response=httpx.Response(self.status_code),
            )

    def iter_bytes(self, chunk_size: int = 16384):
        for c in self._chunks:
            yield c


def test_alembic_0008_to_0010_upgrade_and_downgrade_roundtrip(tmp_path: Path) -> None:
    import warnings
    from sqlalchemy.exc import SAWarning

    db_path = tmp_path / "mig_0010.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    alembic_cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    def _pragma_fk_pairs(conn, table: str) -> dict[int, list[tuple[str, str, str, str]]]:
        rows = conn.execute(text(f"PRAGMA foreign_key_list({table})")).fetchall()
        grouped: dict[int, list[tuple[str, str, str, str]]] = {}
        for row in rows:
            # (id, seq, table, from, to, on_update, on_delete, match)
            grouped.setdefault(int(row[0]), []).append((str(row[2]), str(row[3]), str(row[4]), str(row[6])))
        return grouped

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", SAWarning)
        command.upgrade(alembic_cfg, "0008_phase_irys_datachain")
        command.upgrade(alembic_cfg, "0009_phase_irys_hardening")
        command.upgrade(alembic_cfg, "0010_phase_irys_composite_fk")

    sa_warnings = [w for w in caught if issubclass(w.category, SAWarning)]
    assert sa_warnings == [], f"Unexpected SQLAlchemy warnings during 0008->0010: {[str(w.message) for w in sa_warnings]}"

    eng = build_engine(db_url)
    try:
        tables = set(inspect(eng).get_table_names())
        assert {"irys_artifacts", "irys_transactions"}.issubset(tables)
        cols = {c["name"] for c in inspect(eng).get_columns("irys_artifacts")}
        assert {"approved_content_hash", "disclosure_network"}.issubset(cols)
        uqs = inspect(eng).get_unique_constraints("irys_artifacts")
        assert any(
            uq.get("name") == "uq_irys_artifacts_ws_id"
            and uq.get("column_names") == ["workspace_id", "id"]
            for uq in uqs
        )
        idxs = {idx["name"] for idx in inspect(eng).get_indexes("irys_transactions")}
        assert "ix_irys_tx_ws_artifact" in idxs
        fks = inspect(eng).get_foreign_keys("irys_transactions")
        assert len(fks) == 1
        assert fks[0].get("name") == "fk_irys_tx_ws_artifact"
        assert fks[0].get("constrained_columns") == ["workspace_id", "artifact_id"]
        assert fks[0].get("referred_columns") == ["workspace_id", "id"]

        # Verify SQLite PRAGMA foreign_keys=ON, PRAGMA foreign_key_list, and composite FK enforcement
        with eng.begin() as conn:
            fk_on = conn.execute(text("PRAGMA foreign_keys")).scalar_one()
            assert fk_on == 1
            art_fks = _pragma_fk_pairs(conn, "irys_artifacts")
            assert any(
                pairs == [("research_runs", "research_run_id", "id", "CASCADE")]
                for pairs in art_fks.values()
            )
            tx_fks = _pragma_fk_pairs(conn, "irys_transactions")
            assert len(tx_fks) == 1
            tx_pairs = next(iter(tx_fks.values()))
            assert tx_pairs == [
                ("irys_artifacts", "workspace_id", "workspace_id", "CASCADE"),
                ("irys_artifacts", "artifact_id", "id", "CASCADE"),
            ]
            conn.execute(
                text(
                    "INSERT INTO research_sessions (id, workspace_id, title, original_task, status, execution_mode, created_at, updated_at) "
                    "VALUES ('s1', 'ws-a', 'T', 'Task', 'draft', 'demo', '2026-01-01', '2026-01-01')"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO research_runs (id, workspace_id, research_session_id, run_number, status, execution_mode, initiated_by, "
                    "configuration_snapshot, agent_configuration_snapshot, provider_configuration_snapshot, source_manifest, schema_version, reproducibility_status, created_at, updated_at) "
                    "VALUES ('r1', 'ws-a', 's1', 1, 'completed', 'demo', 'u1', '{}', '{}', '{}', '[]', '1.0', 'configuration_replay', '2026-01-01', '2026-01-01')"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO irys_artifacts (id, workspace_id, research_run_id, artifact_type, schema_version, content_hash, content_size, mime_type, sanitization_status, upload_status, verification_status, created_at, updated_at) "
                    "VALUES ('a1', 'ws-a', 'r1', 'research_execution_manifest', '2.0', 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', 10, 'application/json', 'sanitized', 'UPLOADED', 'NOT_VERIFIED', '2026-01-01', '2026-01-01')"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO irys_transactions (id, workspace_id, artifact_id, network, token, is_mock, verification_result, idempotency_key, created_at, updated_at) "
                    "VALUES ('t1', 'ws-a', 'a1', 'devnet', 'ethereum', 1, 'MOCK_ONLY', 'idem-valid', '2026-01-01', '2026-01-01')"
                )
            )

        # Mismatched workspace_id must be rejected by composite FK
        with pytest.raises(IntegrityError):
            with eng.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO irys_transactions (id, workspace_id, artifact_id, network, token, is_mock, verification_result, idempotency_key, created_at, updated_at) "
                        "VALUES ('t-bad', 'ws-b', 'a1', 'devnet', 'ethereum', 1, 'MOCK_ONLY', 'idem-bad', '2026-01-01', '2026-01-01')"
                    )
                )

        # Nonexistent artifact must be rejected
        with pytest.raises(IntegrityError):
            with eng.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO irys_transactions (id, workspace_id, artifact_id, network, token, is_mock, verification_result, idempotency_key, created_at, updated_at) "
                        "VALUES ('t-missing', 'ws-a', 'missing-art', 'devnet', 'ethereum', 1, 'MOCK_ONLY', 'idem-miss', '2026-01-01', '2026-01-01')"
                    )
                )
    finally:
        eng.dispose()

    # Downgrade to 0009 preserves valid rows & restores single-column FK, then re-upgrade to 0010 succeeds
    with warnings.catch_warnings(record=True) as caught_down:
        warnings.simplefilter("always", SAWarning)
        command.downgrade(alembic_cfg, "0009_phase_irys_hardening")
    assert [w for w in caught_down if issubclass(w.category, SAWarning)] == []

    eng_0009 = build_engine(db_url)
    try:
        with eng_0009.connect() as conn:
            tx_fks_0009 = _pragma_fk_pairs(conn, "irys_transactions")
            assert len(tx_fks_0009) == 1
            assert next(iter(tx_fks_0009.values())) == [("irys_artifacts", "artifact_id", "id", "CASCADE")]
    finally:
        eng_0009.dispose()

    with warnings.catch_warnings(record=True) as caught_reup:
        warnings.simplefilter("always", SAWarning)
        command.upgrade(alembic_cfg, "0010_phase_irys_composite_fk")
    assert [w for w in caught_reup if issubclass(w.category, SAWarning)] == []

    eng_re = build_engine(db_url)
    try:
        with eng_re.begin() as conn:
            tx_fks_re = _pragma_fk_pairs(conn, "irys_transactions")
            assert len(tx_fks_re) == 1
            assert next(iter(tx_fks_re.values())) == [
                ("irys_artifacts", "workspace_id", "workspace_id", "CASCADE"),
                ("irys_artifacts", "artifact_id", "id", "CASCADE"),
            ]
            cnt = conn.execute(text("SELECT COUNT(*) FROM irys_transactions WHERE id = 't1'")).scalar_one()
            assert cnt == 1
            # ON DELETE CASCADE removes child transaction when parent artifact is deleted
            conn.execute(text("DELETE FROM irys_artifacts WHERE id = 'a1'"))
            cnt_after = conn.execute(text("SELECT COUNT(*) FROM irys_transactions WHERE id = 't1'")).scalar_one()
            assert cnt_after == 0
    finally:
        eng_re.dispose()

    command.downgrade(alembic_cfg, "0007_phase51_platform")
    eng2 = build_engine(db_url)
    try:
        tables2 = set(inspect(eng2).get_table_names())
        assert "irys_artifacts" not in tables2
        assert "irys_transactions" not in tables2
    finally:
        eng2.dispose()


def test_irys_configuration_states_ssrf_and_secret_redaction(monkeypatch: pytest.MonkeyPatch) -> None:
    disabled = NodeIrysSdkAdapter(Settings(irys_enabled=False)).readiness()
    assert disabled.status == "DISABLED"

    no_wallet = NodeIrysSdkAdapter(
        Settings(_env_file=None, irys_enabled=True, irys_rpc_url="https://rpc.example.com")
    ).readiness()
    assert no_wallet.status == "NOT_CONFIGURED"

    mainnet_blocked = NodeIrysSdkAdapter(
        Settings(
            irys_enabled=True,
            irys_network="mainnet",
            irys_allow_mainnet=False,
            irys_signer_private_key="0xFAKE_PRIVATE_KEY_DO_NOT_LEAK",
            irys_rpc_url="https://rpc.example.com",
        )
    ).readiness()
    assert mainnet_blocked.status == "BLOCKED"
    assert "0xFAKE_PRIVATE_KEY_DO_NOT_LEAK" not in repr(Settings(irys_signer_private_key="0xFAKE_PRIVATE_KEY_DO_NOT_LEAK"))

    # SSRF & URL syntax checks
    for bad_url in (
        "http://gateway.irys.xyz",
        "https://localhost/abc",
        "https://sub.localhost",
        "https://127.0.0.1",
        "https://10.0.0.1",
        "https://169.254.169.254",
        "https://[::1]",
        "https://[fc00::1]",
        "https://user:pass@gateway.irys.xyz",
        "https://gateway.irys.xyz?q=1",
        "https://gateway.irys.xyz#frag",
    ):
        with pytest.raises(ValueError):
            validate_gateway_url(bad_url, resolve_dns=False)

    # DNS resolving to private IP rejected
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.1.2.3", 443))],
    )
    with pytest.raises(ValueError):
        validate_gateway_url("https://rebind.example.com", resolve_dns=True)

    with pytest.raises(ValueError):
        validate_tx_id("../bad/path")


def test_irys_manifest_privacy_auth_approval_idempotency_and_isolation(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path, irys_use_mock=True)

    # Unauthenticated rejected
    assert client.get("/api/v1/irys/status").status_code == 401

    guest_a = client.post("/api/v1/auth/guest").json()
    guest_b = client.post("/api/v1/auth/guest").json()
    h_a = {"Authorization": f"Bearer {guest_a['access_token']}"}
    h_b = {"Authorization": f"Bearer {guest_b['access_token']}"}

    sess = client.post(
        "/api/v1/research-sessions",
        json={"title": "CONFIDENTIAL_TITLE_XYZ", "original_task": "Evaluate evidence manifest hashing."},
        headers=h_a,
    ).json()
    secret_marker = "RAW_DOCUMENT_PRIVATE_TEXT_SHOULD_NOT_BE_IN_MANIFEST"
    client.post(
        f"/api/v1/research-sessions/{sess['id']}/sources",
        files={"file": ("secret_filename_abc.txt", secret_marker.encode("utf-8"), "text/plain")},
        headers=h_a,
    )
    run = client.post(
        f"/api/v1/research-sessions/{sess['id']}/runs",
        json={"execution_mode": "demo"},
        headers=h_a,
    ).json()
    run_id = run["id"]

    # Preview excludes raw document text, task title, and source filename
    pv1 = client.get(f"/api/v1/irys/runs/{run_id}/preview", headers=h_a).json()
    pv2 = client.get(f"/api/v1/irys/runs/{run_id}/preview", headers=h_a).json()
    assert pv1["content_hash"] == pv2["content_hash"]
    pv_json = json.dumps(pv1["manifest_preview"])
    assert secret_marker not in pv_json
    assert "CONFIDENTIAL_TITLE_XYZ" not in pv_json
    assert "secret_filename_abc.txt" not in pv_json
    assert hashlib.sha256(canonical_manifest_bytes(pv1["manifest_preview"])).hexdigest() == pv1["content_hash"]

    # Cross-workspace denied
    assert client.get(f"/api/v1/irys/runs/{run_id}/preview", headers=h_b).status_code == 404
    assert client.get(f"/api/v1/irys/runs/{run_id}/records", headers=h_b).status_code == 404

    # Guest cannot authorize real (non-mock) upload -> 403
    guest_real = client.post(
        f"/api/v1/irys/runs/{run_id}/upload",
        json={"approved": True, "approved_content_hash": pv1["content_hash"], "allow_mock": False},
        headers=h_a,
    )
    assert guest_real.status_code == 403

    # Changed approval hash rejected with 409
    stale_hash = client.post(
        f"/api/v1/irys/runs/{run_id}/upload",
        json={"approved": True, "approved_content_hash": "0" * 64, "allow_mock": True},
        headers=h_a,
    )
    assert stale_hash.status_code == 409

    # Missing approval rejected
    no_approve = client.post(
        f"/api/v1/irys/runs/{run_id}/upload",
        json={"approved": False, "allow_mock": True},
        headers=h_a,
    )
    assert no_approve.status_code == 400

    # Explicit mock upload succeeds, marked MOCK_ONLY (never VERIFIED), and is idempotent
    up1 = client.post(
        f"/api/v1/irys/runs/{run_id}/upload",
        json={"approved": True, "approved_content_hash": pv1["content_hash"], "allow_mock": True},
        headers=h_a,
    )
    assert up1.status_code == 200, up1.text
    art1 = up1.json()
    assert art1["verification_status"] == "MOCK_ONLY"
    assert art1["transactions"][0]["is_mock"] is True

    up2 = client.post(
        f"/api/v1/irys/runs/{run_id}/upload",
        json={"approved": True, "approved_content_hash": pv1["content_hash"], "allow_mock": True},
        headers=h_a,
    )
    assert up2.status_code == 200
    assert len(up2.json()["transactions"]) == 1

    # Stable idempotency key has no timestamp variance
    k1 = stable_idempotency_key("ws", run_id, pv1["content_hash"], "devnet", "research_execution_manifest")
    k2 = stable_idempotency_key("ws", run_id, pv1["content_hash"], "devnet", "research_execution_manifest")
    assert k1 == k2


def test_irys_streaming_gateway_readback_ssrf_and_size_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = Settings(
        irys_enabled=True,
        irys_network="devnet",
        irys_gateway_url="https://gateway.irys.xyz",
        irys_signer_private_key="0xFAKE_KEY",
        irys_rpc_url="https://rpc.example.com",
        irys_upload_max_bytes=1024 * 1024,
    )
    adapter = NodeIrysSdkAdapter(cfg)
    payload = b'{"application":"ProofStack-AI"}'
    expected_sha = hashlib.sha256(payload).hexdigest()

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))],
    )

    def _mock_stream(resp: _FakeStreamResponse):
        @contextmanager
        def _cm(*args, **kwargs):
            yield resp
        return _cm

    monkeypatch.setattr(httpx.Client, "stream", _mock_stream(_FakeStreamResponse(200, [payload])))
    ok_res = adapter.verify_gateway("AbCdEfGh12345678", expected_sha)
    assert ok_res.verified is True
    assert ok_res.status == "VERIFIED"

    # Hash mismatch
    monkeypatch.setattr(httpx.Client, "stream", _mock_stream(_FakeStreamResponse(200, [b"tampered"])))
    bad_res = adapter.verify_gateway("AbCdEfGh12345678", expected_sha)
    assert bad_res.verified is False
    assert bad_res.status == "HASH_MISMATCH"

    # Redirect rejected
    monkeypatch.setattr(httpx.Client, "stream", _mock_stream(_FakeStreamResponse(302, [])))
    redir_res = adapter.verify_gateway("AbCdEfGh12345678", expected_sha)
    assert redir_res.verified is False
    assert redir_res.status == "READBACK_FAILED"

    # 404 -> NOT_FOUND
    monkeypatch.setattr(httpx.Client, "stream", _mock_stream(_FakeStreamResponse(404, [])))
    nf_res = adapter.verify_gateway("AbCdEfGh12345678", expected_sha)
    assert nf_res.status == "NOT_FOUND"

    # Streaming cap aborts mid-stream without consuming all chunks
    consumed = {"count": 0}

    def _chunk_gen():
        for _ in range(100):
            consumed["count"] += 1
            yield b"a" * (512 * 1024)

    class _OversizedStreamResp(_FakeStreamResponse):
        def iter_bytes(self, chunk_size: int = 16384):
            return _chunk_gen()

    monkeypatch.setattr(httpx.Client, "stream", _mock_stream(_OversizedStreamResp(200, [])))
    big_res = adapter.verify_gateway("AbCdEfGh12345678", expected_sha)
    assert big_res.verified is False
    assert big_res.status == "RESPONSE_TOO_LARGE"
    assert consumed["count"] < 10

    # Timeout -> READBACK_FAILED without leaking exception message secrets
    def _timeout_stream(*args, **kwargs):
        raise httpx.ReadTimeout("gateway timeout secret-token-xyz")

    monkeypatch.setattr(httpx.Client, "stream", _timeout_stream)
    to_res = adapter.verify_gateway("AbCdEfGh12345678", expected_sha)
    assert to_res.verified is False
    assert to_res.status == "READBACK_FAILED"
    assert "secret-token-xyz" not in to_res.detail


def test_irys_bridge_env_allowlist_size_limit_and_unknown_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret_key = "0x" + ("c" * 64)
    rpc_url = "https://sepolia.example.com/v3/secret"
    cfg = Settings(
        irys_enabled=True,
        irys_network="devnet",
        irys_signer_private_key=secret_key,
        irys_rpc_url=rpc_url,
        irys_upload_max_bytes=64,
    )
    adapter = NodeIrysSdkAdapter(cfg)

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))],
    )
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://secret")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSySecretLeakTest")
    child_env = adapter._build_bridge_env([{"name": "App-Name", "value": "ProofStack-AI"}], "idem-1")
    assert "DATABASE_URL" not in child_env
    assert "GEMINI_API_KEY" not in child_env
    assert child_env["IRYS_NETWORK"] == "devnet"
    assert child_env["IRYS_ALLOW_MAINNET"] == "false"

    with pytest.raises(IrysUploadError) as exc_big:
        adapter.upload(b"x" * 65, [], idempotency_key="idem-big")
    assert exc_big.value.code == "payload_too_large"

    def _raise_timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="node", timeout=30)

    monkeypatch.setattr(subprocess, "run", _raise_timeout)
    with pytest.raises(IrysUploadError) as exc_to:
        adapter.upload(b'{"ok":true}', [], idempotency_key="idem-to")
    assert exc_to.value.code == "upload_outcome_unknown"

    def _fail_proc(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=["node"],
            returncode=1,
            stdout=b"",
            stderr=json.dumps({"error_code": "rpc_failure", "message": f"Failed at {rpc_url} with {secret_key}"}).encode("utf-8"),
        )

    monkeypatch.setattr(subprocess, "run", _fail_proc)
    with pytest.raises(IrysUploadError) as exc_red:
        adapter.upload(b'{"ok":true}', [], idempotency_key="idem-red")
    assert secret_key not in str(exc_red.value)
    assert rpc_url not in str(exc_red.value)
    assert "[REDACTED]" in str(exc_red.value)


def test_irys_approval_hash_validation_and_manifest_drift(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path, irys_use_mock=False)
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "irys-auth@example.com",
            "password": "StrongPassword!123",
            "display_name": "Irys Authorizer",
        },
    ).json()
    h = {"Authorization": f"Bearer {reg['access_token']}"}
    sess = client.post(
        "/api/v1/research-sessions",
        json={"title": "Approval Binding", "original_task": "Verify strict 64-hex approval hash."},
        headers=h,
    ).json()
    run = client.post(
        f"/api/v1/research-sessions/{sess['id']}/runs",
        json={"execution_mode": "demo"},
        headers=h,
    ).json()
    run_id = run["id"]
    preview = client.get(f"/api/v1/irys/runs/{run_id}/preview", headers=h).json()

    # Missing, empty, and malformed hashes rejected with 422 on real upload
    for bad_payload in (
        {"approved": True, "allow_mock": False},
        {"approved": True, "approved_content_hash": "", "allow_mock": False},
        {"approved": True, "approved_content_hash": "not-hex-64", "allow_mock": False},
    ):
        resp = client.post(f"/api/v1/irys/runs/{run_id}/upload", json=bad_payload, headers=h)
        assert resp.status_code == 422

    # Uppercase hash normalized and passes schema/hash check (then hits 400 IRYS_ENABLED=false)
    upper_resp = client.post(
        f"/api/v1/irys/runs/{run_id}/upload",
        json={"approved": True, "approved_content_hash": preview["content_hash"].upper(), "allow_mock": False},
        headers=h,
    )
    assert upper_resp.status_code == 400
    assert "DISABLED" in upper_resp.text

    # Add new source after preview -> manifest hash changes -> prior approval hash rejected with 409
    client.post(
        f"/api/v1/research-sessions/{sess['id']}/sources",
        files={"file": ("extra.txt", b"New evidence changes manifest hash.", "text/plain")},
        headers=h,
    )
    drift_resp = client.post(
        f"/api/v1/irys/runs/{run_id}/upload",
        json={"approved": True, "approved_content_hash": preview["content_hash"], "allow_mock": False},
        headers=h,
    )
    assert drift_resp.status_code == 409


def _safe_postgres_db_name(db_url: str) -> str:
    from urllib.parse import urlparse

    parsed = urlparse(db_url)
    return parsed.path.lstrip("/") or "<unknown>"


def _preflight_postgres_qualification(
    db_url: str | None,
    *,
    allow_destructive: bool,
    expected_revision: str = "0010_phase_irys_composite_fk",
    required_tables: tuple[str, ...] = ("research_sessions", "research_runs", "irys_artifacts", "irys_transactions"),
) -> tuple[str, dict[str, str]]:
    """Verify PostgreSQL test DB eligibility, connectivity, and Alembic schema without leaking URLs.

    Returns (status, metadata) where status is 'READY' or 'BLOCKED'.
    """
    if not db_url or not db_url.strip():
        return "BLOCKED", {"reason": "TEST_POSTGRES_URL is unset."}

    db_name = _safe_postgres_db_name(db_url.strip())
    if not allow_destructive:
        return "BLOCKED", {
            "database": db_name,
            "reason": "ALLOW_DESTRUCTIVE_TEST_DB=true is required to designate target as a disposable test database.",
        }

    eng = None
    try:
        eng = build_engine(db_url.strip())
        with eng.connect() as conn:
            if eng.dialect.name == "postgresql":
                server_version = str(conn.execute(text("SELECT version()")).scalar_one()).split(",")[0]
            else:
                server_version = eng.dialect.name
            tables = set(inspect(conn).get_table_names())
            if "alembic_version" not in tables:
                return "BLOCKED", {
                    "database": db_name,
                    "server_version": server_version,
                    "reason": "alembic_version table is missing; target database is not migrated.",
                }
            current_rev = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()
            if current_rev != expected_revision:
                return "BLOCKED", {
                    "database": db_name,
                    "server_version": server_version,
                    "alembic_version": str(current_rev),
                    "reason": f"Database is at Alembic revision {current_rev!r}, requires {expected_revision!r}.",
                }
            missing = [t for t in required_tables if t not in tables]
            if missing:
                return "BLOCKED", {
                    "database": db_name,
                    "server_version": server_version,
                    "alembic_version": str(current_rev),
                    "reason": f"Missing required tables: {', '.join(missing)}.",
                }
            return "READY", {
                "database": db_name,
                "server_version": server_version,
                "alembic_version": str(current_rev),
            }
    except Exception as exc:
        return "BLOCKED", {
            "database": db_name,
            "reason": f"PostgreSQL connection/preflight failed ({type(exc).__name__}).",
        }
    finally:
        if eng is not None:
            eng.dispose()


def test_postgres_qualification_preflight_blocks_unsafe_or_unmigrated_targets(tmp_path: Path) -> None:
    status_unset, meta_unset = _preflight_postgres_qualification(None, allow_destructive=False)
    assert status_unset == "BLOCKED"
    assert "TEST_POSTGRES_URL" in meta_unset["reason"]

    status_no_flag, meta_no_flag = _preflight_postgres_qualification(
        "postgresql+psycopg://secretuser:secretpass@db.example.com:5432/appdb",
        allow_destructive=False,
    )
    assert status_no_flag == "BLOCKED"
    assert meta_no_flag["database"] == "appdb"
    assert "secretuser" not in str(meta_no_flag) and "secretpass" not in str(meta_no_flag)

    # Unmigrated DB at 0007 (missing irys_artifacts / 0010) must return BLOCKED, never NoSuchTableError
    db_0007 = tmp_path / "unmigrated.db"
    eng_0007 = build_engine(f"sqlite:///{db_0007.as_posix()}")
    try:
        with eng_0007.begin() as conn:
            conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
            conn.execute(text("INSERT INTO alembic_version (version_num) VALUES ('0007_phase51_platform')"))
    finally:
        eng_0007.dispose()

    status_old, meta_old = _preflight_postgres_qualification(
        f"sqlite:///{db_0007.as_posix()}",
        allow_destructive=True,
    )
    assert status_old == "BLOCKED"
    assert "0007_phase51_platform" in meta_old["reason"]


def test_postgres_irys_composite_fk_when_configured() -> None:
    import os
    import uuid

    pg_url = os.getenv("TEST_POSTGRES_URL")
    allow_destructive = os.getenv("ALLOW_DESTRUCTIVE_TEST_DB", "").strip().lower() == "true"
    preflight_status, meta = _preflight_postgres_qualification(
        pg_url,
        allow_destructive=allow_destructive,
        expected_revision="0010_phase_irys_composite_fk",
    )
    if preflight_status != "READY":
        pytest.skip(f"BLOCKED: {meta['reason']} (database={meta.get('database', 'unset')})")

    assert pg_url is not None
    eng = build_engine(pg_url)
    suffix = uuid.uuid4().hex[:8]
    s_id = f"pg-sess-{suffix}"
    r_id = f"pg-run-{suffix}"
    a_id = f"pg-art-{suffix}"
    t_id = f"pg-tx-{suffix}"
    ws_a = f"pg-ws-a-{suffix}"
    ws_b = f"pg-ws-b-{suffix}"
    try:
        insp = inspect(eng)
        uqs = insp.get_unique_constraints("irys_artifacts")
        assert any(
            uq.get("name") == "uq_irys_artifacts_ws_id"
            and uq.get("column_names") == ["workspace_id", "id"]
            for uq in uqs
        )
        fks = insp.get_foreign_keys("irys_transactions")
        assert any(
            fk.get("name") == "fk_irys_tx_ws_artifact"
            and fk.get("constrained_columns") == ["workspace_id", "artifact_id"]
            and fk.get("referred_columns") == ["workspace_id", "id"]
            for fk in fks
        )
        with eng.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO research_sessions (id, workspace_id, title, original_task, status, execution_mode, created_at, updated_at) "
                    "VALUES (:sid, :ws, 'PG Test', 'PG FK check', 'draft', 'demo', NOW(), NOW())"
                ),
                {"sid": s_id, "ws": ws_a},
            )
            conn.execute(
                text(
                    "INSERT INTO research_runs (id, workspace_id, research_session_id, run_number, status, execution_mode, initiated_by, "
                    "configuration_snapshot, agent_configuration_snapshot, provider_configuration_snapshot, source_manifest, schema_version, reproducibility_status, created_at, updated_at) "
                    "VALUES (:rid, :ws, :sid, 1, 'completed', 'demo', 'pg-tester', '{}', '{}', '{}', '[]', '1.0', 'configuration_replay', NOW(), NOW())"
                ),
                {"rid": r_id, "ws": ws_a, "sid": s_id},
            )
            conn.execute(
                text(
                    "INSERT INTO irys_artifacts (id, workspace_id, research_run_id, artifact_type, schema_version, content_hash, content_size, mime_type, sanitization_status, upload_status, verification_status, created_at, updated_at) "
                    "VALUES (:aid, :ws, :rid, 'research_execution_manifest', '2.0', :h, 10, 'application/json', 'sanitized', 'UPLOADED', 'NOT_VERIFIED', NOW(), NOW())"
                ),
                {"aid": a_id, "ws": ws_a, "rid": r_id, "h": "a" * 64},
            )
            conn.execute(
                text(
                    "INSERT INTO irys_transactions (id, workspace_id, artifact_id, network, token, is_mock, verification_result, idempotency_key, created_at, updated_at) "
                    "VALUES (:tid, :ws, :aid, 'devnet', 'ethereum', false, 'NOT_VERIFIED', :idem, NOW(), NOW())"
                ),
                {"tid": t_id, "ws": ws_a, "aid": a_id, "idem": f"idem-{suffix}"},
            )
        with pytest.raises(IntegrityError):
            with eng.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO irys_transactions (id, workspace_id, artifact_id, network, token, is_mock, verification_result, idempotency_key, created_at, updated_at) "
                        "VALUES (:tid, :ws, :aid, 'devnet', 'ethereum', false, 'NOT_VERIFIED', :idem, NOW(), NOW())"
                    ),
                    {"tid": f"pg-bad-{suffix}", "ws": ws_b, "aid": a_id, "idem": f"idem-bad-{suffix}"},
                )
        with pytest.raises(IntegrityError):
            with eng.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO irys_transactions (id, workspace_id, artifact_id, network, token, is_mock, verification_result, idempotency_key, created_at, updated_at) "
                        "VALUES (:tid, :ws, :aid, 'devnet', 'ethereum', false, 'NOT_VERIFIED', :idem, NOW(), NOW())"
                    ),
                    {"tid": f"pg-miss-{suffix}", "ws": ws_a, "aid": f"missing-{suffix}", "idem": f"idem-miss-{suffix}"},
                )
        with eng.begin() as conn:
            conn.execute(text("DELETE FROM irys_artifacts WHERE id = :aid"), {"aid": a_id})
            rem = conn.execute(text("SELECT COUNT(*) FROM irys_transactions WHERE id = :tid"), {"tid": t_id}).scalar_one()
            assert rem == 0
    finally:
        with eng.begin() as conn:
            conn.execute(text("DELETE FROM research_sessions WHERE id = :sid"), {"sid": s_id})
        eng.dispose()


def test_irys_gateway_dns_rebinding_and_pinned_ip_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import httpcore

    cfg = Settings(
        irys_enabled=True,
        irys_network="devnet",
        irys_gateway_url="https://gateway.irys.xyz",
        irys_signer_private_key="0xFAKE_KEY",
        irys_rpc_url="https://rpc.example.com",
        irys_upload_max_bytes=1024 * 1024,
    )
    adapter = NodeIrysSdkAdapter(cfg)
    payload = b'{"application":"ProofStack-AI","pinned":true}'
    expected_sha = hashlib.sha256(payload).hexdigest()

    # Reject loopback, private, mixed DNS answers, and unsupported ports
    for bad_ips in (
        ["127.0.0.1"],
        ["10.0.0.5"],
        ["169.254.169.254"],
        ["93.184.216.34", "10.0.0.1"],
    ):
        monkeypatch.setattr(
            socket,
            "getaddrinfo",
            lambda *a, ips=bad_ips, **kw: [
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443)) for ip in ips
            ],
        )
        res = adapter.verify_gateway("AbCdEfGh12345678", expected_sha)
        assert res.verified is False
        assert res.status == "INVALID_GATEWAY_URL"

    with pytest.raises(ValueError, match="port 443"):
        resolve_and_validate_gateway_url("https://gateway.irys.xyz:8443", resolve_dns=False)

    # Simulate DNS rebinding: 1st resolution returns public IP, 2nd resolution would return 127.0.0.1
    dns_calls = {"count": 0}

    def _rebinding_dns(*args, **kwargs):
        dns_calls["count"] += 1
        if dns_calls["count"] == 1:
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))]

    monkeypatch.setattr(socket, "getaddrinfo", _rebinding_dns)

    observed: dict[str, object] = {}

    class _FakeTLSStream(httpcore.NetworkStream):
        def __init__(self) -> None:
            raw_resp = (
                b"HTTP/1.1 200 OK\r\n"
                b"Content-Type: application/json\r\n"
                + f"Content-Length: {len(payload)}\r\n".encode("ascii")
                + b"\r\n"
                + payload
            )
            self._buf = raw_resp
            self._pos = 0

        def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
            chunk = self._buf[self._pos : self._pos + max_bytes]
            self._pos += len(chunk)
            return chunk

        def write(self, buffer: bytes, timeout: float | None = None) -> None:
            observed["wire_request"] = observed.get("wire_request", b"") + buffer

        def close(self) -> None:
            return None

        def start_tls(self, ssl_context, server_hostname=None, timeout=None):
            observed["sni_hostname"] = server_hostname
            return self

        def get_extra_info(self, info: str):
            return None

    def _fake_sync_connect_tcp(self, host: str, port: int, timeout=None, local_address=None, socket_options=None):
        observed["connect_host"] = host
        observed["connect_port"] = port
        return _FakeTLSStream()

    monkeypatch.setattr(httpcore.SyncBackend, "connect_tcp", _fake_sync_connect_tcp)

    res_ok = adapter.verify_gateway("AbCdEfGh12345678", expected_sha)
    assert res_ok.verified is True
    assert res_ok.status == "VERIFIED"
    assert dns_calls["count"] == 1  # Never re-resolved DNS
    assert observed["connect_host"] == "93.184.216.34"  # Connected directly to validated IP
    assert observed["connect_port"] == 443
    assert observed["sni_hostname"] == "gateway.irys.xyz"  # Preserved original hostname for SNI/TLS
    assert b"Host: gateway.irys.xyz" in observed["wire_request"]

    # Next request sees the rebound 127.0.0.1 from DNS and blocks before connecting
    res_rebound = adapter.verify_gateway("AbCdEfGh12345678", expected_sha)
    assert res_rebound.verified is False
    assert res_rebound.status == "INVALID_GATEWAY_URL"

    # Pinned backend rejects unexpected host/port directly
    backend = _PinnedIPNetworkBackend("gateway.irys.xyz", ("93.184.216.34",))
    with pytest.raises(httpcore.ConnectError):
        backend.connect_tcp("evil.example.com", 443)
    with pytest.raises(httpcore.ConnectError):
        backend.connect_tcp("gateway.irys.xyz", 8080)


def test_irys_invalid_config_and_readonly_rpc_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    valid_key = "0x" + ("d" * 64)
    bad_wallet = NodeIrysSdkAdapter(
        Settings(
            irys_enabled=True,
            irys_signer_private_key="not-a-64-hex-key",
            irys_rpc_url="https://rpc.example.com",
        )
    ).readiness()
    assert bad_wallet.status == "INVALID_CONFIG"
    assert "not-a-64-hex-key" not in bad_wallet.detail

    bad_rpc = NodeIrysSdkAdapter(
        Settings(
            irys_enabled=True,
            irys_signer_private_key=valid_key,
            irys_rpc_url="https://user:secret@rpc.example.com",
        )
    ).readiness()
    assert bad_rpc.status == "INVALID_CONFIG"

    ready_adapter = NodeIrysSdkAdapter(
        Settings(
            irys_enabled=True,
            irys_network="devnet",
            irys_signer_private_key=valid_key,
            irys_rpc_url="https://rpc.example.com",
        )
    )
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))],
    )
    monkeypatch.setattr(
        httpx.Client,
        "post",
        lambda self, url, **kw: httpx.Response(
            200,
            json={"jsonrpc": "2.0", "id": 1, "result": "0xaa36a7"},
            request=httpx.Request("POST", url),
        ),
    )
    ok_rpc, rpc_detail = ready_adapter.probe_rpc()
    assert ok_rpc is True
    assert "0xaa36a7" in rpc_detail


def test_general_url_verification_pins_validated_ip(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpcore
    from app.services.url_verification_service import verify_url_target

    dns_calls = {"count": 0}

    def _dns(*args, **kwargs):
        dns_calls["count"] += 1
        if dns_calls["count"] == 1:
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))]

    monkeypatch.setattr(socket, "getaddrinfo", _dns)
    seen: dict[str, object] = {}

    class _FakeStream(httpcore.NetworkStream):
        def __init__(self) -> None:
            self._buf = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok"
            self._pos = 0

        def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
            c = self._buf[self._pos : self._pos + max_bytes]
            self._pos += len(c)
            return c

        def write(self, buffer: bytes, timeout: float | None = None) -> None:
            return None

        def close(self) -> None:
            return None

        def start_tls(self, ssl_context, server_hostname=None, timeout=None):
            seen["sni"] = server_hostname
            return self

        def get_extra_info(self, info: str):
            return None

    def _fake_connect(self, host: str, port: int, timeout=None, local_address=None, socket_options=None):
        seen["host"] = host
        seen["port"] = port
        return _FakeStream()

    monkeypatch.setattr(httpcore.SyncBackend, "connect_tcp", _fake_connect)
    res = verify_url_target("https://example.com/paper.pdf", fetch_remote=True)
    assert res.valid is True
    assert res.status == "verified"
    assert seen["host"] == "93.184.216.34"
    assert seen["sni"] == "example.com"


def test_irys_readonly_rpc_preflight_independent_of_wallet_and_bridge(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import httpcore

    # 1. Valid Devnet RPC without private key & without SDK bridge succeeds via eth_chainId only
    cfg_no_wallet = Settings(
        irys_enabled=True,
        irys_network="devnet",
        irys_allow_mainnet=False,
        irys_token="ethereum",
        irys_signer_private_key=None,
        irys_rpc_url="https://sepolia.example.com/v3/secret-rpc-token",
    )
    adapter = NodeIrysSdkAdapter(cfg_no_wallet)
    monkeypatch.setattr(adapter, "_bridge_ready", lambda: False)
    monkeypatch.setattr(
        adapter,
        "readiness",
        lambda: (_ for _ in ()).throw(AssertionError("probe_rpc_status must not call readiness()")),
    )
    monkeypatch.setattr(
        adapter,
        "upload",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("probe_rpc_status must not call upload()")),
    )

    dns_calls = {"count": 0}

    def _dns_public(*args, **kwargs):
        dns_calls["count"] += 1
        if dns_calls["count"] == 1:
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))]

    monkeypatch.setattr(socket, "getaddrinfo", _dns_public)

    observed_rpc: dict[str, object] = {}
    rpc_body = b'{"jsonrpc":"2.0","id":1,"result":"0xaa36a7"}'

    class _FakeRpcStream(httpcore.NetworkStream):
        def __init__(self) -> None:
            raw = (
                b"HTTP/1.1 200 OK\r\n"
                b"Content-Type: application/json\r\n"
                + f"Content-Length: {len(rpc_body)}\r\n".encode("ascii")
                + b"\r\n"
                + rpc_body
            )
            self._buf = raw
            self._pos = 0

        def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
            c = self._buf[self._pos : self._pos + max_bytes]
            self._pos += len(c)
            return c

        def write(self, buffer: bytes, timeout: float | None = None) -> None:
            observed_rpc["wire"] = observed_rpc.get("wire", b"") + buffer

        def close(self) -> None:
            return None

        def start_tls(self, ssl_context, server_hostname=None, timeout=None):
            observed_rpc["sni"] = server_hostname
            return self

        def get_extra_info(self, info: str):
            return None

    def _fake_connect(self, host: str, port: int, timeout=None, local_address=None, socket_options=None):
        observed_rpc["connect_host"] = host
        observed_rpc["connect_port"] = port
        return _FakeRpcStream()

    monkeypatch.setattr(httpcore.SyncBackend, "connect_tcp", _fake_connect)

    ok, status_label, detail = adapter.probe_rpc_status()
    assert ok is True
    assert status_label == "PASS"
    assert "0xaa36a7" in detail
    assert "secret-rpc-token" not in detail
    assert dns_calls["count"] == 1
    assert observed_rpc["connect_host"] == "93.184.216.34"
    assert observed_rpc["sni"] == "sepolia.example.com"
    assert b'"method":"eth_chainId"' in observed_rpc["wire"] or b'"method": "eth_chainId"' in observed_rpc["wire"]

    # 2. Policy & SSRF rejections
    assert NodeIrysSdkAdapter(Settings(irys_enabled=True, irys_network="mainnet")).probe_rpc_status()[1] == "BLOCKED"
    assert NodeIrysSdkAdapter(Settings(irys_enabled=True, irys_network="devnet", irys_allow_mainnet=True)).probe_rpc_status()[1] == "BLOCKED"
    assert NodeIrysSdkAdapter(Settings(irys_enabled=True, irys_network="devnet", irys_rpc_url=None)).probe_rpc_status()[1] == "BLOCKED"
    assert NodeIrysSdkAdapter(Settings(irys_enabled=True, irys_network="devnet", irys_rpc_url="http://rpc.example.com")).probe_rpc_status()[1] == "FAIL"

    for bad_ips in (["127.0.0.1"], ["10.0.0.8"], ["93.184.216.34", "192.168.1.1"]):
        monkeypatch.setattr(
            socket,
            "getaddrinfo",
            lambda *a, ips=bad_ips, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443)) for ip in ips],
        )
        ok_bad, st_bad, _ = adapter.probe_rpc_status()
        assert ok_bad is False and st_bad == "FAIL"

    # 3. Redirect, timeout, and malformed JSON return sanitized FAIL without leaking RPC URL
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))],
    )
    monkeypatch.setattr(
        httpx.Client,
        "post",
        lambda self, url, **kw: httpx.Response(302, request=httpx.Request("POST", url)),
    )
    ok_redir, st_redir, det_redir = adapter.probe_rpc_status()
    assert ok_redir is False and st_redir == "FAIL" and "302" in det_redir

    def _timeout_post(self, url, **kw):
        raise httpx.ReadTimeout("timeout https://sepolia.example.com/v3/secret-rpc-token")

    monkeypatch.setattr(httpx.Client, "post", _timeout_post)
    ok_to, st_to, det_to = adapter.probe_rpc_status()
    assert ok_to is False and st_to == "FAIL" and "secret-rpc-token" not in det_to

    monkeypatch.setattr(
        httpx.Client,
        "post",
        lambda self, url, **kw: httpx.Response(200, content=b"not-json", request=httpx.Request("POST", url)),
    )
    ok_mal, st_mal, _ = adapter.probe_rpc_status()
    assert ok_mal is False and st_mal == "FAIL"

    # Incorrect chain ID (e.g. mainnet 0x1 instead of Sepolia 0xaa36a7) is rejected
    monkeypatch.setattr(
        httpx.Client,
        "post",
        lambda self, url, **kw: httpx.Response(
            200,
            json={"jsonrpc": "2.0", "id": 1, "result": "0x1"},
            request=httpx.Request("POST", url),
        ),
    )
    ok_chain, st_chain, det_chain = adapter.probe_rpc_status()
    assert ok_chain is False and st_chain == "FAIL" and "0xaa36a7" in det_chain

    # 4. Real upload readiness STILL requires private key and SDK bridge
    real_readiness = NodeIrysSdkAdapter(cfg_no_wallet).readiness()
    assert real_readiness.status == "NOT_CONFIGURED"
    assert "IRYS_SIGNER_PRIVATE_KEY" in real_readiness.detail


def test_settings_env_file_loading_and_process_precedence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "IRYS_RPC_URL=https://from-env-file.example.com\nIRYS_ENABLED=false\n",
        encoding="utf-8",
    )
    cfg_file = Settings(_env_file=str(env_file))
    assert cfg_file.irys_rpc_url == "https://from-env-file.example.com"
    assert cfg_file.irys_enabled is False
    assert cfg_file.irys_allow_mainnet is False
    assert cfg_file.irys_use_mock is False

    monkeypatch.setenv("IRYS_RPC_URL", "https://from-process-env.example.com")
    cfg_override = Settings(_env_file=str(env_file))
    assert cfg_override.irys_rpc_url == "https://from-process-env.example.com"


def test_irys_wallet_funding_readiness_and_prepare_only_stage(tmp_path: Path) -> None:
    from app.services.irys_storage_service import IrysStorageService

    # 1. RPC configured without wallet -> BLOCKED_WALLET_NOT_CONFIGURED
    no_wallet = NodeIrysSdkAdapter(
        Settings(_env_file=None, irys_enabled=True, irys_network="devnet", irys_rpc_url="https://rpc.example.com")
    ).readiness()
    assert no_wallet.status == "NOT_CONFIGURED"
    assert no_wallet.rpc_configured is True
    assert no_wallet.wallet_configured is False
    assert no_wallet.wallet_status == "BLOCKED_WALLET_NOT_CONFIGURED"
    assert no_wallet.funding_status == "BLOCKED_WALLET_NOT_CONFIGURED"

    # 2. Malformed wallet -> INVALID_WALLET
    bad_wallet = NodeIrysSdkAdapter(
        Settings(
            irys_enabled=True,
            irys_network="devnet",
            irys_rpc_url="https://rpc.example.com",
            irys_signer_private_key="bad-key",
        )
    ).readiness()
    assert bad_wallet.status == "INVALID_CONFIG"
    assert bad_wallet.wallet_status == "INVALID_WALLET"
    assert bad_wallet.funding_status == "BLOCKED_WALLET_NOT_CONFIGURED"

    # 3. PREPARE_ONLY stage prepares manifest/hash/idempotency without submitting
    client, factory = _make_client(tmp_path, irys_enabled=False, _env_file=None)
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "prep@example.com", "password": "StrongPassword!123", "display_name": "Prep User"},
    ).json()
    h = {"Authorization": f"Bearer {reg['access_token']}"}
    sess = client.post(
        "/api/v1/research-sessions",
        json={"title": "Prep Only", "original_task": "Verify PREPARE_ONLY stage."},
        headers=h,
    ).json()
    run = client.post(
        f"/api/v1/research-sessions/{sess['id']}/runs",
        json={"execution_mode": "demo"},
        headers=h,
    ).json()

    st_resp = client.get("/api/v1/irys/status", headers=h)
    assert st_resp.status_code == 200
    st_json = st_resp.json()
    assert st_json["wallet_status"] == "DISABLED"
    assert st_json["funding_status"] == "DISABLED"

    db = factory()
    try:
        svc = IrysStorageService(db, Settings(_env_file=None, irys_enabled=False))
        prep = svc.prepare_upload(reg["workspace_id"], run["id"])
        assert prep["stage"] == "PREPARE_ONLY"
        assert prep["transaction_submitted"] is False
        assert len(prep["content_hash"]) == 64
        assert len(prep["idempotency_key"]) == 64
    finally:
        db.close()


def test_qualify_irys_live_ps1_preflight_and_guardrails(tmp_path: Path) -> None:
    import os
    import shutil

    ps_exe = shutil.which("powershell")
    if not ps_exe:
        pytest.skip("PowerShell not available in test environment.")

    script_path = Path(__file__).resolve().parents[2] / "scripts" / "qualify_irys_live.ps1"
    base_env = {k: v for k, v in os.environ.items()}
    base_env["IRYS_ENABLED"] = "false"
    base_env["IRYS_NETWORK"] = "devnet"
    base_env["IRYS_ALLOW_MAINNET"] = "false"
    base_env["IRYS_SIGNER_PRIVATE_KEY"] = ""
    base_env["IRYS_RPC_URL"] = ""

    # 1. No args -> exit 2 BLOCKED
    p_none = subprocess.run([ps_exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path)], env=base_env, capture_output=True, text=True, timeout=30)
    assert p_none.returncode == 2
    assert json.loads(p_none.stdout)["status"] == "BLOCKED"

    # 2. Both switches -> exit 1 FAIL
    p_both = subprocess.run([ps_exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path), "-PreflightOnly", "-AuthorizeDevnetUpload"], env=base_env, capture_output=True, text=True, timeout=30)
    assert p_both.returncode == 1
    assert json.loads(p_both.stdout)["status"] == "FAIL"

    # 3. -PreflightOnly with IRYS_ENABLED=false -> exit 2 BLOCKED
    p_dis = subprocess.run([ps_exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path), "-PreflightOnly"], env=base_env, capture_output=True, text=True, timeout=30)
    assert p_dis.returncode == 2
    assert json.loads(p_dis.stdout)["status"] == "BLOCKED"

    # 4. -PreflightOnly with mainnet -> exit 2 BLOCKED
    env_main = dict(base_env, IRYS_ENABLED="true", IRYS_NETWORK="mainnet")
    p_main = subprocess.run([ps_exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path), "-PreflightOnly"], env=env_main, capture_output=True, text=True, timeout=30)
    assert p_main.returncode == 2
    assert json.loads(p_main.stdout)["status"] == "BLOCKED"

    # 5. -PreflightOnly with missing RPC -> exit 2 BLOCKED
    env_norpc = dict(base_env, IRYS_ENABLED="true", IRYS_NETWORK="devnet")
    p_norpc = subprocess.run([ps_exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path), "-PreflightOnly"], env=env_norpc, capture_output=True, text=True, timeout=30)
    assert p_norpc.returncode == 2
    assert json.loads(p_norpc.stdout)["status"] == "BLOCKED"

    # 6. -AuthorizeDevnetUpload without signer -> exit 2 BLOCKED
    p_nosig = subprocess.run([ps_exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path), "-AuthorizeDevnetUpload"], env=env_norpc, capture_output=True, text=True, timeout=30)
    assert p_nosig.returncode == 2
    assert json.loads(p_nosig.stdout)["status"] == "BLOCKED"

    # 7. -ReadinessOnly without signer -> exit 2 BLOCKED
    p_ready = subprocess.run([ps_exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path), "-ReadinessOnly"], env=env_norpc, capture_output=True, text=True, timeout=30)
    assert p_ready.returncode == 2
    assert json.loads(p_ready.stdout)["status"] == "BLOCKED"

    # 8. -PrepareOnly -> exit 0 PASS, synthetic payload prepared without submission
    p_prep = subprocess.run([ps_exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path), "-PrepareOnly"], env=env_norpc, capture_output=True, text=True, timeout=30)
    assert p_prep.returncode == 0
    prep_json = json.loads(p_prep.stdout)
    assert prep_json["status"] == "PASS"
    assert prep_json["qualification_label"] == "PROOFSTACK_AI_IRYS_DEVNET_QUALIFICATION"
    assert prep_json["transaction_submitted"] is False


def test_irys_funding_assessment_states_and_synthetic_payload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.integrations.irys_sdk_adapter import build_synthetic_qualification_payload

    obj1, raw1, sha1 = build_synthetic_qualification_payload("fixed-probe-1")
    obj2, raw2, sha2 = build_synthetic_qualification_payload("fixed-probe-1")
    assert obj1["qualification_label"] == "PROOFSTACK_AI_IRYS_DEVNET_QUALIFICATION"
    assert raw1 == raw2 and sha1 == sha2 and len(sha1) == 64

    # Mainnet funding check blocked without spawning Node
    blocked_main = NodeIrysSdkAdapter(
        Settings(irys_network="mainnet", irys_allow_mainnet=False)
    ).assess_funding(len(raw1))
    assert blocked_main.funding_status == "BLOCKED"
    assert blocked_main.transaction_submitted is False

    # Missing wallet mocked assessment -> BLOCKED_WALLET_NOT_CONFIGURED
    cfg = Settings(irys_enabled=True, irys_network="devnet", irys_rpc_url="https://rpc.example.com")
    adapter = NodeIrysSdkAdapter(cfg)
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(
            a[0],
            0,
            stdout=json.dumps({
                "network": "devnet",
                "token": "ethereum",
                "bundler_url": "https://devnet.irys.xyz",
                "payload_bytes": len(raw1),
                "price_atomic": "1000",
                "balance_atomic": None,
                "sufficient": False,
                "funding_status": "BLOCKED_WALLET_NOT_CONFIGURED",
                "wallet_configured": False,
            }).encode("utf-8"),
            stderr=b"",
        ),
    )
    res_nowallet = adapter.assess_funding(len(raw1))
    assert res_nowallet.funding_status == "BLOCKED_WALLET_NOT_CONFIGURED"
    assert res_nowallet.price_atomic == "1000"
    assert res_nowallet.sufficient is False

    # Insufficient balance -> INSUFFICIENT_IRYS_BALANCE
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(
            a[0],
            0,
            stdout=json.dumps({
                "network": "devnet",
                "token": "ethereum",
                "bundler_url": "https://devnet.irys.xyz",
                "address": "0x1234",
                "payload_bytes": len(raw1),
                "price_atomic": "1000",
                "balance_atomic": "200",
                "sufficient": False,
                "funding_required_atomic": "800",
                "funding_status": "INSUFFICIENT_IRYS_BALANCE",
                "wallet_configured": True,
            }).encode("utf-8"),
            stderr=b"",
        ),
    )
    res_insuff = adapter.assess_funding(len(raw1))
    assert res_insuff.funding_status == "INSUFFICIENT_IRYS_BALANCE"
    assert res_insuff.funding_required_atomic == "800"

    # Sufficient balance -> FUNDED
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(
            a[0],
            0,
            stdout=json.dumps({
                "network": "devnet",
                "token": "ethereum",
                "bundler_url": "https://devnet.irys.xyz",
                "address": "0x1234",
                "payload_bytes": len(raw1),
                "price_atomic": "1000",
                "balance_atomic": "5000",
                "sufficient": True,
                "funding_required_atomic": "0",
                "funding_status": "FUNDED",
                "wallet_configured": True,
            }).encode("utf-8"),
            stderr=b"",
        ),
    )
    res_ok = adapter.assess_funding(len(raw1))
    assert res_ok.funding_status == "FUNDED"
    assert res_ok.sufficient is True

    # Failure redacts secrets
    secret_rpc = "https://rpc.example.com/secret-token-xyz"
    cfg_sec = Settings(irys_enabled=True, irys_network="devnet", irys_rpc_url=secret_rpc)
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(a[0], 1, stdout=b"", stderr=f"err {secret_rpc}".encode("utf-8")),
    )
    res_err = NodeIrysSdkAdapter(cfg_sec).assess_funding(len(raw1))
    assert res_err.funding_status == "FUNDING_CHECK_FAILED"
    assert "secret-token-xyz" not in res_err.detail

    # Authenticated /api/v1/irys/funding endpoint
    client, _ = _make_client(tmp_path, irys_enabled=False)
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "fund@example.com", "password": "StrongPassword!123", "display_name": "Fund User"},
    ).json()
    h = {"Authorization": f"Bearer {reg['access_token']}"}
    f_resp = client.get("/api/v1/irys/funding?payload_bytes=512", headers=h)
    assert f_resp.status_code == 200
    assert f_resp.json()["transaction_submitted"] is False


def test_qualification_state_persistence_conflict_and_inspect(tmp_path: Path) -> None:
    import shutil
    from app.integrations.irys_qualification_state import (
        DEFAULT_QUALIFICATION_ID,
        QualificationStateConflictError,
        begin_qualification_attempt,
        inspect_qualification_state,
        record_qualification_outcome,
        resolve_qualification_state,
        stable_qualification_idempotency_key,
    )

    state_file = tmp_path / "qual_state.json"
    sha = "a" * 64
    k1 = stable_qualification_idempotency_key(DEFAULT_QUALIFICATION_ID, sha, "devnet")
    k2 = stable_qualification_idempotency_key(DEFAULT_QUALIFICATION_ID, sha, "devnet")
    assert k1 == k2

    # 1. Begin attempt -> UPLOAD_PENDING
    rec = begin_qualification_attempt(
        qualification_id=DEFAULT_QUALIFICATION_ID,
        payload_sha256=sha,
        payload_bytes=171,
        network="devnet",
        state_path=state_file,
    )
    assert rec["status"] == "UPLOAD_PENDING"

    # 2. Pending attempt blocks duplicate upload (exit_code 3)
    with pytest.raises(QualificationStateConflictError) as exc_pend:
        begin_qualification_attempt(
            qualification_id=DEFAULT_QUALIFICATION_ID,
            payload_sha256=sha,
            payload_bytes=171,
            network="devnet",
            state_path=state_file,
        )
    assert exc_pend.value.exit_code == 3

    # 3. Record UPLOAD_OUTCOME_UNKNOWN -> still blocks blind retry
    record_qualification_outcome(status="UPLOAD_OUTCOME_UNKNOWN", error="timed out", state_path=state_file)
    with pytest.raises(QualificationStateConflictError) as exc_unk:
        begin_qualification_attempt(
            qualification_id=DEFAULT_QUALIFICATION_ID,
            payload_sha256=sha,
            payload_bytes=171,
            network="devnet",
            state_path=state_file,
        )
    assert exc_unk.value.exit_code == 3

    # 4. Read-only inspect does not mutate state
    insp = inspect_qualification_state(state_file)
    assert insp["exists"] is True
    assert insp["current"]["status"] == "UPLOAD_OUTCOME_UNKNOWN"

    # 5. Explicit resolution archives to history without deleting
    res = resolve_qualification_state(note="Confirmed not mined", state_path=state_file)
    assert res["resolved"] is True
    assert res["history_count"] == 1

    # 6. New attempt -> UPLOADED -> VERIFIED blocks duplicate (exit_code 2)
    begin_qualification_attempt(
        qualification_id=DEFAULT_QUALIFICATION_ID,
        payload_sha256=sha,
        payload_bytes=171,
        network="devnet",
        state_path=state_file,
    )
    record_qualification_outcome(status="UPLOADED", transaction_id="tx-real-123", state_path=state_file)
    record_qualification_outcome(
        status="VERIFIED",
        retrieved_sha256=sha,
        retrieved_bytes=171,
        state_path=state_file,
    )
    with pytest.raises(QualificationStateConflictError) as exc_done:
        begin_qualification_attempt(
            qualification_id=DEFAULT_QUALIFICATION_ID,
            payload_sha256=sha,
            payload_bytes=171,
            network="devnet",
            state_path=state_file,
        )
    assert exc_done.value.exit_code == 2

    # 7. CLI -InspectState is read-only PASS
    ps_exe = shutil.which("powershell")
    if ps_exe:
        script_path = Path(__file__).resolve().parents[2] / "scripts" / "qualify_irys_live.ps1"
        p_insp = subprocess.run(
            [ps_exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path), "-InspectState"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert p_insp.returncode == 0
        assert json.loads(p_insp.stdout)["component"] == "irys_qualification_state"

    # 8. Read-only recovery: leaves record unresolved when tx_id missing, recovers to VERIFIED when gateway matches
    from app.integrations.irys_qualification_state import recover_qualification_state
    from app.integrations.irys_sdk_adapter import IrysGatewayVerification

    resolve_qualification_state(note="Reset for recovery test", state_path=state_file)
    begin_qualification_attempt(
        qualification_id=DEFAULT_QUALIFICATION_ID,
        payload_sha256=sha,
        payload_bytes=171,
        network="devnet",
        state_path=state_file,
    )
    record_qualification_outcome(status="UPLOAD_OUTCOME_UNKNOWN", error="timeout", state_path=state_file)

    class _FakeVerifyAdapter:
        def verify_gateway(self, tx_id: str, expected_sha256: str) -> IrysGatewayVerification:
            return IrysGatewayVerification(
                verified=True,
                retrieved_hash=expected_sha256,
                content_size=171,
                status="VERIFIED",
                detail="Matched",
            )

    rec_no_tx = recover_qualification_state(_FakeVerifyAdapter(), state_path=state_file)
    assert rec_no_tx["recovered"] is False
    assert rec_no_tx["status"] == "UPLOAD_OUTCOME_UNKNOWN"

    record_qualification_outcome(status="UPLOADED", transaction_id="tx-rec-999", state_path=state_file)
    rec_ok = recover_qualification_state(_FakeVerifyAdapter(), state_path=state_file)
    assert rec_ok["recovered"] is True
    assert rec_ok["status"] == "VERIFIED"


def test_irys_funding_state_machine_and_execution_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import shutil
    from app.integrations.irys_funding_state import (
        FundingStateConflictError,
        begin_funding_operation,
        inspect_funding_state,
        reconcile_funding_state,
        record_funding_outcome,
    )

    f_state = tmp_path / "funding_state.json"
    op1 = begin_funding_operation(
        network="devnet",
        token="ethereum",
        address="0x19E7E376E7C213B7E7e7e46cc70A5dD086DAff2A",
        requested_principal_wei="500",
        state_path=f_state,
    )
    assert op1["status"] == "PREFLIGHT"

    # Concurrent/duplicate funding blocked while PREFLIGHT
    with pytest.raises(FundingStateConflictError):
        begin_funding_operation(
            network="devnet",
            token="ethereum",
            address="0x19E7E376E7C213B7E7e7e46cc70A5dD086DAff2A",
            requested_principal_wei="500",
            state_path=f_state,
        )

    # Walk valid state transitions through pre-broadcast persistence -> bundler failure
    record_funding_outcome(status="PREPARED", state_path=f_state)
    record_funding_outcome(status="BROADCAST_PENDING", tx_id="0xtxfund123", state_path=f_state)
    record_funding_outcome(status="BROADCAST", tx_id="0xtxfund123", state_path=f_state)
    record_funding_outcome(status="CONFIRMED", confirmation_state="CONFIRMED", state_path=f_state)
    record_funding_outcome(
        status="FUNDING_RECONCILIATION_REQUIRED",
        tx_id="0xtxfund123",
        confirmation_state="CONFIRMED",
        bundler_registration_state="FAILED",
        state_path=f_state,
    )
    assert inspect_funding_state(f_state)["current"]["tx_id"] == "0xtxfund123"

    # Reconcile without re-sending ETH
    registered = []
    rec = reconcile_funding_state(
        check_l1_receipt_fn=lambda tx: tx == "0xtxfund123",
        register_bundler_fn=lambda tx: registered.append(tx),
        state_path=f_state,
    )
    assert rec["reconciled"] is True
    assert rec["status"] == "FUNDED"
    assert registered == ["0xtxfund123"]

    # Illegal transition rejected
    from app.integrations.irys_funding_state import FundingTransitionError
    with pytest.raises(FundingTransitionError):
        record_funding_outcome(status="PREFLIGHT", state_path=f_state)

    # Adapter execute_devnet_funding enforces authorization, mainnet block, enabled flag, & timeout handling
    adapter = NodeIrysSdkAdapter(Settings(_env_file=None, irys_enabled=False))
    unauth = adapter.execute_devnet_funding(authorized=False)
    assert unauth["status"] == "FUNDING_AUTHORIZATION_REQUIRED"
    disabled = adapter.execute_devnet_funding(authorized=True, unlock_execution=True, state_path=tmp_path / "s_dis.json")
    assert disabled["status"] == "IRYS_DISABLED"

    mainnet_adapter = NodeIrysSdkAdapter(Settings(_env_file=None, irys_enabled=True, irys_network="mainnet", irys_allow_mainnet=True))
    assert mainnet_adapter.execute_devnet_funding(authorized=True, unlock_execution=True, state_path=tmp_path / "s_main.json")["status"] == "MAINNET_BLOCKED"

    enabled_adapter = NodeIrysSdkAdapter(Settings(_env_file=None, irys_enabled=True, irys_network="devnet"))
    with monkeypatch.context() as mp:
        mp.setattr(
            subprocess,
            "run",
            lambda *a, **kw: (_ for _ in ()).throw(subprocess.TimeoutExpired(a[0], 30)),
        )
        timed = enabled_adapter.execute_devnet_funding(authorized=True, unlock_execution=True, state_path=tmp_path / "s_timeout.json")
        assert timed["status"] == "FUNDING_OUTCOME_UNKNOWN"
        # Duplicate execution blocked while FUNDING_OUTCOME_UNKNOWN
        dup = enabled_adapter.execute_devnet_funding(authorized=True, unlock_execution=True, state_path=tmp_path / "s_timeout.json")
        assert dup["status"] == "FUNDING_OUTCOME_UNKNOWN"
        assert "Blocked" in dup["error"]

    # PowerShell -InspectFundingState & hard-locked -AuthorizeDevnetFunding
    ps_exe = shutil.which("powershell")
    if ps_exe:
        script_path = Path(__file__).resolve().parents[2] / "scripts" / "qualify_irys_live.ps1"
        p_ins = subprocess.run(
            [ps_exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path), "-InspectFundingState"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert p_ins.returncode == 0
        assert json.loads(p_ins.stdout)["component"] == "irys_funding_state"

        p_locked = subprocess.run(
            [ps_exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path), "-AuthorizeDevnetFunding"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert p_locked.returncode == 2
        assert json.loads(p_locked.stdout)["transaction_submitted"] is False

        p_rec = subprocess.run(
            [ps_exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path), "-ReconcileFundingState"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert p_rec.returncode == 0
        assert json.loads(p_rec.stdout)["component"] == "irys_funding_reconcile"
        assert json.loads(p_rec.stdout)["transaction_submitted"] is False

    # dry_run_devnet_funding blocks mainnet & reports locked read-only fields
    dry_main = mainnet_adapter.dry_run_devnet_funding(state_path=tmp_path / "s_dry_main.json")
    assert dry_main["status"] == "MAINNET_BLOCKED"
    assert dry_main["transaction_submitted"] is False
    assert dry_main["upload_performed"] is False
    assert dry_main["execution_lock_status"] == "LOCKED"

    # Stale lockfile inspection & ownership-verified clearing (never auto-deletes by age)
    from app.integrations.irys_funding_state import clear_stale_lock, inspect_lockfile
    lock_state = tmp_path / "lock_test.json"
    lock_path = lock_state.with_suffix(".lock")
    lock_path.write_text("424242\n", encoding="utf-8")
    assert inspect_lockfile(lock_state)["exists"] is True
    assert inspect_lockfile(lock_state)["pid"] == 424242
    with pytest.raises(FundingStateConflictError):
        begin_funding_operation(
            network="devnet",
            token="ethereum",
            address="0x19E7E376E7C213B7E7e7e46cc70A5dD086DAff2A",
            requested_principal_wei="500",
            state_path=lock_state,
        )
    with pytest.raises(FundingStateConflictError):
        clear_stale_lock(lock_state, expected_pid=999999)
    assert clear_stale_lock(lock_state, expected_pid=424242) is True
    assert inspect_lockfile(lock_state)["exists"] is False
