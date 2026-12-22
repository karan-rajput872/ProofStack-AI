"""Phase 2.5 Hardening & Qualification Tests (2.5A through 2.5F)."""

import asyncio
import io
import os
from pathlib import Path
import uuid

from fastapi.testclient import TestClient
import httpx
from pypdf import PdfWriter
import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.agents.base import AgentContext, AgentResult, BaseResearchAgent
from app.core.config import Settings, get_settings
from app.core.database import Base, build_engine, get_db
from app.integrations.irys_adapter import IrysAdapter, NATIVE_SUPPORTED_TOOLS
from app.main import create_app
from app.models.research import ResearchSession
from app.services.execution_service import ResearchExecutionService
from app.services.llm_provider import LLMProviderError, LiveHttpLLMProvider
from app.services.storage_service import LocalStorageBackend

SCRATCH_MCP_DIST = Path(
    r"C:\Users\KIIT\.gemini\antigravity\brain\8dccfdbf-e698-48f8-a3dc-ed7a5d5fd0ea\scratch\irys-stateful-swarms\packages\blackboard-mcp\dist\index.js"
)


def _make_client(tmp_path: Path) -> tuple[TestClient, sessionmaker, Settings]:
    db_file = tmp_path / "phase25.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    engine = build_engine(db_url)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    cfg = Settings(
        app_env="test",
        dev_database_url=db_url,
        upload_storage_dir=str(tmp_path / "uploads"),
        irys_blackboard_dir=str(tmp_path / "blackboards"),
        max_upload_size_bytes=1024 * 64,  # 64 KB for fast oversized tests
    )
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg

    def _override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    return TestClient(app), factory, cfg


# ── 2.5A: Database, Rollback & Full Cross-Workspace Isolation ─────────


def test_transaction_rollback_leaves_clean_state(tmp_path: Path) -> None:
    _, factory, _ = _make_client(tmp_path)
    db = factory()
    try:
        db.add(
            ResearchSession(
                workspace_id="ws-1",
                title="Rolled Back Session",
                original_task="Should not persist after rollback.",
            )
        )
        db.rollback()
        count = db.query(ResearchSession).count()
        assert count == 0
    finally:
        db.close()


def test_full_cross_workspace_isolation_all_endpoints(tmp_path: Path) -> None:
    client, _, _ = _make_client(tmp_path)
    ws_a = {"X-Test-Workspace-Id": "workspace-alpha"}
    ws_b = {"X-Test-Workspace-Id": "workspace-beta"}

    sess = client.post(
        "/api/v1/research-sessions",
        headers=ws_a,
        json={
            "title": "Alpha Private Session",
            "original_task": "Analyze private alpha dataset.",
            "execution_mode": "demo",
        },
    ).json()
    sid = sess["id"]

    client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        headers=ws_a,
        files={"file": ("alpha.txt", b"Alpha confidential evidence.", "text/plain")},
    )
    exe = client.post(
        f"/api/v1/research-sessions/{sid}/executions",
        headers=ws_a,
        json={"execution_mode": "demo", "run_async": False},
    ).json()
    eid = exe["id"]

    # Workspace Beta must receive 404 on every session/execution resource owned by Alpha
    blocked_gets = [
        f"/api/v1/research-sessions/{sid}",
        f"/api/v1/research-sessions/{sid}/sources",
        f"/api/v1/research-sessions/{sid}/evidence",
        f"/api/v1/research-sessions/{sid}/claims",
        f"/api/v1/research-sessions/{sid}/contradictions",
        f"/api/v1/research-sessions/{sid}/gaps",
        f"/api/v1/research-sessions/{sid}/executions",
        f"/api/v1/research-sessions/{sid}/blackboard",
        f"/api/v1/executions/{eid}",
        f"/api/v1/executions/{eid}/events",
        f"/api/v1/executions/{eid}/results",
    ]
    for url in blocked_gets:
        resp = client.get(url, headers=ws_b)
        assert resp.status_code == 404, f"Expected 404 for {url}, got {resp.status_code}"

    # Workspace Beta cannot mutate Alpha's session or upload to it
    assert (
        client.post(
            f"/api/v1/research-sessions/{sid}/sources",
            headers=ws_b,
            files={"file": ("beta.txt", b"Unauthorized", "text/plain")},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/research-sessions/{sid}/executions",
            headers=ws_b,
            json={"execution_mode": "demo", "run_async": False},
        ).status_code
        == 404
    )


def _run_safe_postgres_roundtrip(db_url: str, expected_alembic_head: str = "0007_phase51_platform") -> str:
    """Connect to an already-migrated DB, verify alembic_version, insert+read+delete a unique ResearchSession."""
    engine = build_engine(db_url)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    run_marker = uuid.uuid4().hex
    created_id: str | None = None
    db = factory()
    try:
        version_row = db.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()
        assert version_row == expected_alembic_head, (
            f"Expected Alembic head {expected_alembic_head!r}, got {version_row!r}"
        )

        sess = ResearchSession(
            workspace_id=f"pg-qual-{run_marker}",
            title=f"PG Qualification {run_marker}",
            original_task=f"Verify safe persistent DB round-trip and cleanup ({run_marker}).",
        )
        db.add(sess)
        db.commit()
        created_id = sess.id

        db.expire_all()
        fetched = db.get(ResearchSession, created_id)
        assert fetched is not None
        assert fetched.title == f"PG Qualification {run_marker}"
        assert fetched.workspace_id == f"pg-qual-{run_marker}"
        return created_id
    finally:
        cleanup_error: Exception | None = None
        if created_id is not None:
            try:
                db.rollback()
                target = db.get(ResearchSession, created_id)
                if target is not None:
                    db.delete(target)
                    db.commit()
                db.expire_all()
                assert db.get(ResearchSession, created_id) is None, "Test record cleanup verification failed"
            except Exception as exc:
                cleanup_error = exc
        db.close()
        engine.dispose()
        if cleanup_error is not None:
            raise cleanup_error


def test_safe_postgres_roundtrip_helper_verifies_alembic_and_cleans_up(tmp_path: Path) -> None:
    """Local unit test verifying _run_safe_postgres_roundtrip without connecting to Neon."""
    local_db = tmp_path / "safe_roundtrip.db"
    db_url = f"sqlite:///{local_db.as_posix()}"
    engine = build_engine(db_url)
    try:
        Base.metadata.create_all(bind=engine)
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)"))
            conn.execute(text("INSERT INTO alembic_version (version_num) VALUES ('0007_phase51_platform')"))
    finally:
        engine.dispose()

    created_id = _run_safe_postgres_roundtrip(db_url, expected_alembic_head="0007_phase51_platform")

    check_engine = build_engine(db_url)
    try:
        with check_engine.connect() as conn:
            remaining = conn.execute(
                text("SELECT COUNT(*) FROM research_sessions WHERE id = :sid"),
                {"sid": created_id},
            ).scalar_one()
            assert remaining == 0
    finally:
        check_engine.dispose()


@pytest.mark.skipif(
    not os.getenv("TEST_POSTGRES_URL"),
    reason="Real PostgreSQL instance not available (TEST_POSTGRES_URL unset).",
)
def test_postgres_integration_when_configured() -> None:
    pg_url = os.environ["TEST_POSTGRES_URL"]
    _run_safe_postgres_roundtrip(pg_url, expected_alembic_head="0007_phase51_platform")


# ── 2.5B: Real MCP Tool Discovery & Active Event Loop Safety ──────────


@pytest.mark.skipif(
    not SCRATCH_MCP_DIST.is_file(),
    reason="Built @iqidis/blackboard-mcp dist/index.js not present in scratch.",
)
def test_real_mcp_tool_discovery_and_active_event_loop_safety(tmp_path: Path) -> None:
    cfg = Settings(
        irys_integration_mode="mcp_stdio",
        irys_blackboard_dir=str(tmp_path / "bb_tools"),
        irys_mcp_server_path=str(SCRATCH_MCP_DIST),
    )
    adapter = IrysAdapter(cfg)

    tools = adapter.list_tools()
    for expected in NATIVE_SUPPORTED_TOOLS:
        assert expected in tools

    async def _call_inside_running_loop() -> str:
        return adapter.initialize_blackboard("Active loop test", mode="live")

    bb_id = asyncio.run(_call_inside_running_loop())
    assert bb_id


# ── 2.5C: Concurrency Guard, Cancellation, Multi-Failure & LLM Errors ─


class _FailAgent(BaseResearchAgent):
    max_retries = 0

    def __init__(self, agent_type: str) -> None:
        self.agent_type = agent_type
        super().__init__(f"{agent_type}_fail")

    def run(self, context: AgentContext) -> AgentResult:
        raise RuntimeError(f"{self.agent_type} failed")


def test_duplicate_execution_guard_and_cancellation(tmp_path: Path) -> None:
    client, factory, cfg = _make_client(tmp_path)
    sid = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "Concurrency & Cancel Test",
            "original_task": "Verify duplicate execution guard and cancellation.",
        },
    ).json()["id"]

    db = factory()
    try:
        svc = ResearchExecutionService(db, cfg)
        exe = svc.create_execution("dev-workspace", sid, requested_mode="demo")

        # Second queued/running execution on same session is rejected with 409
        dup = client.post(
            f"/api/v1/research-sessions/{sid}/executions",
            json={"execution_mode": "demo", "run_async": False},
        )
        assert dup.status_code == 409

        # Cancel queued execution
        cancel_resp = client.post(f"/api/v1/executions/{exe.id}/cancel")
        assert cancel_resp.status_code == 200
        assert cancel_resp.json()["status"] == "cancelled"
    finally:
        db.close()


def test_two_agent_failures_preserve_partial_completion(tmp_path: Path) -> None:
    client, factory, cfg = _make_client(tmp_path)
    sid = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "Two-Agent Failure Test",
            "original_task": "Verify multiple agent failures isolate cleanly.",
        },
    ).json()["id"]

    db = factory()
    try:
        svc = ResearchExecutionService(db, cfg)
        exe = svc.create_execution("dev-workspace", sid, requested_mode="demo")
        res = svc.run_execution(
            exe.id,
            agents=[_FailAgent("contradiction"), _FailAgent("verification")],
        )
        assert res.status == "partially_completed"
        assert len(res.agent_executions) == 2
        assert all(a.status == "failed" for a in res.agent_executions)
    finally:
        db.close()


def test_live_llm_provider_error_paths_with_mock_http(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = Settings(
        execution_mode="live",
        llm_provider="openai",
        openai_api_key="sk-test-never-logged",
    )
    provider = LiveHttpLLMProvider(cfg)

    def _mock_401(*args, **kwargs):
        return httpx.Response(401, json={"error": "unauthorized"})

    monkeypatch.setattr(httpx, "post", _mock_401)
    with pytest.raises(LLMProviderError) as exc_401:
        provider.complete_json("sys", "usr")
    assert "authentication failed" in str(exc_401.value)
    assert "sk-test-never-logged" not in str(exc_401.value)

    def _mock_429(*args, **kwargs):
        return httpx.Response(429, json={"error": "rate_limit"})

    monkeypatch.setattr(httpx, "post", _mock_429)
    with pytest.raises(LLMProviderError) as exc_429:
        provider.complete_json("sys", "usr")
    assert "429" in str(exc_429.value)

    def _mock_timeout(*args, **kwargs):
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(httpx, "post", _mock_timeout)
    with pytest.raises(LLMProviderError) as exc_to:
        provider.complete_json("sys", "usr")
    assert "timed out" in str(exc_to.value)

    def _mock_bad_json(*args, **kwargs):
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "not valid json {"}}]},
            request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"),
        )

    monkeypatch.setattr(httpx, "post", _mock_bad_json)
    with pytest.raises(LLMProviderError) as exc_json:
        provider.complete_json("sys", "usr")
    assert "malformed JSON" in str(exc_json.value)


# ── 2.5D: Storage Safety, Path Traversal, Oversized, OCR Warning ──────


def test_storage_path_traversal_and_oversized_and_ocr_warning(tmp_path: Path) -> None:
    storage = LocalStorageBackend(str(tmp_path / "storage_root"))
    with pytest.raises(ValueError):
        storage.retrieve("../../secret.txt")

    client, _, _ = _make_client(tmp_path)
    sid = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "Upload Hardening Test",
            "original_task": "Verify upload bounds, path traversal, and PDF OCR warning.",
        },
    ).json()["id"]

    # Path traversal filename is sanitized
    up_trav = client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={"file": ("../../etc/passwd.txt", b"Safe content.", "text/plain")},
    )
    assert up_trav.status_code == 201
    assert ".." not in up_trav.json()["original_filename"]

    # Oversized file (> 64 KB configured in _make_client) is rejected
    big = client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={"file": ("huge.txt", b"x" * (65 * 1024), "text/plain")},
    )
    assert big.status_code == 400

    # Blank-page PDF triggers explicit OCR limitation warning
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    pdf_buf = io.BytesIO()
    writer.write(pdf_buf)
    pdf_resp = client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={"file": ("scanned.pdf", pdf_buf.getvalue(), "application/pdf")},
    )
    assert pdf_resp.status_code == 201
    assert pdf_resp.json()["ingestion_status"] == "partially_completed"
    assert any("OCR" in w for w in pdf_resp.json()["warnings"])
