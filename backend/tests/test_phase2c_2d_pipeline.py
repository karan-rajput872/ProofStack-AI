"""Phase 2C & 2D tests: Multi-agent orchestration, failure isolation, document ingestion, and provenance."""

import io
from pathlib import Path

from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.agents.base import AgentContext, AgentResult, BaseResearchAgent
from app.core.config import Settings, get_settings
from app.core.database import Base, build_engine, get_db
from app.main import create_app
from app.services.execution_service import ResearchExecutionService


class _FailingContradictionAgent(BaseResearchAgent):
    agent_type = "contradiction"
    responsibility = "Simulated failing contradiction agent"
    max_retries = 0

    def run(self, context: AgentContext) -> AgentResult:
        raise RuntimeError("Simulated agent failure")


def _make_client(tmp_path: Path) -> tuple[TestClient, sessionmaker, Settings]:
    db_file = tmp_path / "phase2cd_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    engine = build_engine(db_url)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    cfg = Settings(
        app_env="test",
        dev_database_url=db_url,
        upload_storage_dir=str(tmp_path / "uploads"),
        irys_blackboard_dir=str(tmp_path / "blackboards"),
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


def test_end_to_end_demo_pipeline_with_upload_contradiction_and_blackboard(
    tmp_path: Path,
) -> None:
    client, _, _ = _make_client(tmp_path)

    # 1. Create session
    sess = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "Urban Air Pollution E2E",
            "original_task": "Analyse urban air pollution, public health risks, and city-level mitigation strategies.",
            "execution_mode": "demo",
        },
    ).json()
    sid = sess["id"]

    # 2. Upload two contrasting TXT sources
    up1 = client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={
            "file": (
                "brief_a.txt",
                b"Low Emission Zones reduced inner-city NO2 concentrations effectively over 3 years.",
                "text/plain",
            )
        },
    )
    assert up1.status_code == 201
    assert up1.json()["evidence_count"] >= 1
    assert len(up1.json()["sha256_checksum"]) == 64

    up2 = client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={
            "file": (
                "study_b.txt",
                b"Outer ring roads showed minimal or no significant PM2.5 reduction in year one.",
                "text/plain",
            )
        },
    )
    assert up2.status_code == 201

    # 3. Run execution synchronously
    exe_resp = client.post(
        f"/api/v1/research-sessions/{sid}/executions",
        json={"execution_mode": "demo", "run_async": False},
    )
    assert exe_resp.status_code == 202
    exe = exe_resp.json()
    assert exe["status"] == "completed"
    assert len(exe["agent_executions"]) == 6

    # 4. Verify events, results, claims, contradictions, and blackboard
    events = client.get(f"/api/v1/executions/{exe['id']}/events").json()
    assert any(e["event_type"] == "execution_completed" for e in events)

    results = client.get(f"/api/v1/executions/{exe['id']}/results").json()
    assert results["blackboard_id"].startswith("demo-")
    assert len(results["claims"]) >= 2
    assert len(results["contradictions"]) >= 1

    bb = client.get(f"/api/v1/research-sessions/{sid}/blackboard").json()
    assert bb["entry_count"] >= 4


def test_upload_validation_and_docx_csv_extraction(tmp_path: Path) -> None:
    client, _, _ = _make_client(tmp_path)
    sid = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "Format Validation Test",
            "original_task": "Verify supported and unsupported document formats.",
        },
    ).json()["id"]

    # Empty file rejected
    empty_resp = client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert empty_resp.status_code == 400

    # Unsupported extension rejected
    exe_resp = client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert exe_resp.status_code == 400

    # Fake PDF signature rejected
    bad_pdf = client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={"file": ("fake.pdf", b"not-a-pdf", "application/pdf")},
    )
    assert bad_pdf.status_code == 400

    # Valid CSV accepted
    csv_resp = client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={"file": ("metrics.csv", b"city,pm25\nDelhi,98\nLondon,12\n", "text/csv")},
    )
    assert csv_resp.status_code == 201
    assert csv_resp.json()["evidence_count"] == 2

    # Valid DOCX accepted
    doc = DocxDocument()
    doc.add_heading("Air Quality Summary", level=1)
    doc.add_paragraph("Electrifying municipal buses lowers corridor NO2 emissions.")
    buf = io.BytesIO()
    doc.save(buf)
    docx_resp = client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={
            "file": (
                "summary.docx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert docx_resp.status_code == 201
    assert docx_resp.json()["evidence_count"] == 1


def test_agent_failure_isolation_marks_partially_completed(tmp_path: Path) -> None:
    client, factory, cfg = _make_client(tmp_path)
    sid = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "Partial Failure Isolation",
            "original_task": "Verify partial completion when a single agent fails.",
        },
    ).json()["id"]

    db = factory()
    try:
        svc = ResearchExecutionService(db, cfg)
        exe = svc.create_execution("dev-workspace", sid, requested_mode="demo")
        res = svc.run_execution(
            exe.id,
            agents=[_FailingContradictionAgent()],
        )
        assert res.status == "partially_completed"
        assert res.agent_executions[0].status == "failed"
    finally:
        db.close()


def test_live_execution_without_credentials_fails_with_400(tmp_path: Path) -> None:
    client, _, _ = _make_client(tmp_path)
    sid = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "Live Mode Guard",
            "original_task": "Verify live mode rejects missing credentials.",
            "execution_mode": "live",
        },
    ).json()["id"]

    resp = client.post(
        f"/api/v1/research-sessions/{sid}/executions",
        json={"execution_mode": "live", "run_async": False},
    )
    assert resp.status_code == 400
