"""Phase 4D & 4E automated tests: Run reproduction, comparison, and multi-format report exports."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.database import Base, build_engine
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    db_file = tmp_path / "phase4_repro_reports.db"
    cfg = Settings(
        app_env="test",
        dev_database_url=f"sqlite:///{db_file.as_posix()}",
        upload_storage_dir=(tmp_path / "uploads").as_posix(),
        irys_blackboard_dir=(tmp_path / "blackboard").as_posix(),
        execution_mode="demo",
        irys_integration_mode="unconfigured",
    )
    engine = build_engine(cfg.effective_database_url)
    Base.metadata.create_all(bind=engine)
    engine.dispose()
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    return TestClient(app)


def test_run_reproduction_and_comparison(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    headers = {"X-Test-Workspace-Id": "ws-alpha"}
    headers_b = {"X-Test-Workspace-Id": "ws-beta"}

    sess = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "Repro & Compare Session",
            "original_task": "Compare battery chemistry longevity claims.",
        },
        headers=headers,
    ).json()
    session_id = sess["id"]

    client.post(
        f"/api/v1/research-sessions/{session_id}/sources",
        files={"file": ("doc1.txt", b"LFP cells retain 85% capacity after 3000 cycles.", "text/plain")},
        headers=headers,
    )

    run1 = client.post(
        f"/api/v1/research-sessions/{session_id}/runs",
        json={"execution_mode": "demo"},
        headers=headers,
    ).json()

    # Exact replay with unchanged sources
    repro1 = client.post(
        f"/api/v1/research-runs/{run1['id']}/reproduce",
        json={"execution_mode": "demo"},
        headers=headers,
    )
    assert repro1.status_code == 201
    assert repro1.json()["reproducibility_status"] == "exact_replay"
    assert repro1.json()["reproduced_from_run_id"] == run1["id"]

    # Add a second source and reproduce -> partial_reproduction
    client.post(
        f"/api/v1/research-sessions/{session_id}/sources",
        files={"file": ("doc2.txt", b"NMC cells degrade faster above 45C.", "text/plain")},
        headers=headers,
    )
    repro2 = client.post(
        f"/api/v1/research-runs/{run1['id']}/reproduce",
        json={"execution_mode": "demo"},
        headers=headers,
    )
    assert repro2.status_code == 201
    assert repro2.json()["reproducibility_status"] == "partial_reproduction"

    # Live reproduction without credentials must fail cleanly (400)
    blocked = client.post(
        f"/api/v1/research-runs/{run1['id']}/reproduce",
        json={"execution_mode": "live"},
        headers=headers,
    )
    assert blocked.status_code == 400

    # Compare run1 vs repro2
    comp = client.post(
        "/api/v1/research-runs/compare",
        json={"run_a_id": run1["id"], "run_b_id": repro2.json()["id"]},
        headers=headers,
    )
    assert comp.status_code == 200
    diff = comp.json()["diff_payload"]
    assert len(diff["sources_added"]) == 1
    assert diff["metric_deltas"]["evidence_count_delta"] >= 1

    # Workspace isolation on compare
    assert (
        client.post(
            "/api/v1/research-runs/compare",
            json={"run_a_id": run1["id"], "run_b_id": repro2.json()["id"]},
            headers=headers_b,
        ).status_code
        == 404
    )


def test_report_generation_and_multiformat_download(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    headers = {"X-Test-Workspace-Id": "ws-alpha"}
    headers_b = {"X-Test-Workspace-Id": "ws-beta"}

    sess = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "Report Export Session",
            "original_task": "Generate evidence-backed reports in MD, PDF, and DOCX.",
        },
        headers=headers,
    ).json()
    session_id = sess["id"]

    client.post(
        f"/api/v1/research-sessions/{session_id}/sources",
        files={"file": ("findings.txt", b"Peer-reviewed benchmark confirms 2.1x throughput.", "text/plain")},
        headers=headers,
    )
    run = client.post(
        f"/api/v1/research-sessions/{session_id}/runs",
        json={"execution_mode": "demo"},
        headers=headers,
    ).json()

    # Markdown
    md_rep = client.post(
        f"/api/v1/research-runs/{run['id']}/reports",
        json={"report_type": "full_evidence_backed_report", "report_format": "markdown"},
        headers=headers,
    )
    assert md_rep.status_code == 201
    assert md_rep.json()["status"] == "completed"
    md_dl = client.get(f"/api/v1/reports/{md_rep.json()['id']}/download", headers=headers)
    assert md_dl.status_code == 200
    assert b"# Full Evidence-Backed Research Report" in md_dl.content
    assert md_dl.headers["X-Content-SHA256"] == md_rep.json()["content_hash"]

    # PDF
    pdf_rep = client.post(
        f"/api/v1/research-runs/{run['id']}/reports",
        json={"report_type": "executive_research_summary", "report_format": "pdf"},
        headers=headers,
    )
    assert pdf_rep.status_code == 201
    pdf_dl = client.get(f"/api/v1/reports/{pdf_rep.json()['id']}/download", headers=headers)
    assert pdf_dl.status_code == 200
    assert pdf_dl.content.startswith(b"%PDF-")

    # DOCX
    docx_rep = client.post(
        f"/api/v1/research-runs/{run['id']}/reports",
        json={"report_type": "claim_verification_audit", "report_format": "docx"},
        headers=headers,
    )
    assert docx_rep.status_code == 201
    docx_dl = client.get(f"/api/v1/reports/{docx_rep.json()['id']}/download", headers=headers)
    assert docx_dl.status_code == 200
    assert docx_dl.content.startswith(b"PK")

    # Workspace isolation on report download
    assert (
        client.get(f"/api/v1/reports/{md_rep.json()['id']}/download", headers=headers_b).status_code
        == 404
    )
