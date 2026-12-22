"""Phase 4A, 4B, and 4C automated tests: ResearchRun, SSRF URL verification, provenance, and 10-dimension evidence quality."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import httpx
from sqlalchemy import inspect

from app.core.config import Settings, get_settings
from app.core.database import Base, build_engine
from app.main import create_app
from app.services.url_verification_service import verify_url_target


def _make_client(tmp_path: Path) -> TestClient:
    db_file = tmp_path / "phase4_test.db"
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


def test_alembic_0006_upgrade_and_downgrade_roundtrip(tmp_path: Path) -> None:
    db_file = tmp_path / "alembic_0006.db"
    alembic_cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file.as_posix()}")

    command.upgrade(alembic_cfg, "head")
    engine = build_engine(f"sqlite:///{db_file.as_posix()}")
    tables = set(inspect(engine).get_table_names())
    assert {
        "research_runs",
        "source_verifications",
        "research_run_comparisons",
        "research_reports",
    }.issubset(tables)
    engine.dispose()

    command.downgrade(alembic_cfg, "0005_phase3d_discovery")
    engine2 = build_engine(f"sqlite:///{db_file.as_posix()}")
    tables_after = set(inspect(engine2).get_table_names())
    assert "research_runs" not in tables_after
    assert "research_reports" not in tables_after
    engine2.dispose()

    command.upgrade(alembic_cfg, "head")


def test_research_run_lifecycle_manifest_redaction_and_isolation(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    headers_a = {"X-Test-Workspace-Id": "ws-alpha"}
    headers_b = {"X-Test-Workspace-Id": "ws-beta"}

    sess = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "Phase 4 Run Lifecycle",
            "original_task": "Evaluate solar inverter reliability evidence.",
        },
        headers=headers_a,
    )
    assert sess.status_code == 201
    session_id = sess.json()["id"]

    up = client.post(
        f"/api/v1/research-sessions/{session_id}/sources",
        files={"file": ("inverter_notes.txt", b"Inverter efficiency measured at 98.2% in field trials.", "text/plain")},
        headers=headers_a,
    )
    assert up.status_code == 201

    run_resp = client.post(
        f"/api/v1/research-sessions/{session_id}/runs",
        json={"execution_mode": "demo", "notes": "Baseline run"},
        headers=headers_a,
    )
    assert run_resp.status_code == 201
    run = run_resp.json()
    assert run["status"] == "completed"
    assert run["run_number"] == 1
    assert run["provider_configuration_snapshot"]["api_key"] is None
    assert len(run["source_manifest"]) == 1
    assert run["result_manifest"]["evidence_count"] >= 1

    manifest_resp = client.get(f"/api/v1/research-runs/{run['id']}/manifest", headers=headers_a)
    assert manifest_resp.status_code == 200
    assert manifest_resp.json()["exact_reproduction_possible"] is True

    # Workspace isolation
    assert client.get(f"/api/v1/research-runs/{run['id']}", headers=headers_b).status_code == 404
    assert client.get(f"/api/v1/research-runs/{run['id']}/manifest", headers=headers_b).status_code == 404


def test_ssrf_url_validation_blocks_unsafe_targets_and_redirects() -> None:
    unsafe_urls = [
        "http://127.0.0.1:8000/admin",
        "http://localhost/internal",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/secret",
        "file:///etc/passwd",
        "http://user:pass@example.com/resource",
    ]
    for bad in unsafe_urls:
        res = verify_url_target(bad, fetch_remote=False)
        assert not res.valid, f"Expected SSRF block for {bad}"
        assert res.status in ("blocked", "invalid")

    # Mock redirect to localhost must be blocked
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "http://127.0.0.1/secret"})

    with httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False) as hc:
        redir_res = verify_url_target("https://example.com/start", fetch_remote=True, client=hc)
        assert not redir_res.valid
        assert redir_res.status == "blocked"
        assert "Redirect target blocked" in (redir_res.error or "")


def test_source_verification_provenance_and_claim_quality_dimensions(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    headers = {"X-Test-Workspace-Id": "ws-alpha"}

    sess = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "Verification & Quality Session",
            "original_task": "Verify provenance and 10-dimension evidence quality.",
        },
        headers=headers,
    ).json()
    session_id = sess["id"]

    src = client.post(
        f"/api/v1/research-sessions/{session_id}/sources",
        files={"file": ("report_a.txt", b"Field trial shows 14% yield gain in Q3.", "text/plain")},
        headers=headers,
    ).json()

    # Verify local source with author/date -> verified
    ver = client.post(
        f"/api/v1/research-sessions/{session_id}/sources/{src['id']}/verify",
        json={"author_or_publisher": "Solar Lab", "publication_date": "2026-06-01"},
        headers=headers,
    )
    assert ver.status_code == 200
    assert ver.json()["verification_status"] == "verified"
    assert ver.json()["verification_version"] == 1

    # Register safe external URL (syntax/SSRF check without live network)
    url_reg = client.post(
        f"/api/v1/research-sessions/{session_id}/sources/url",
        json={"url": "https://example.org/research-paper", "title": "External Paper"},
        headers=headers,
    )
    assert url_reg.status_code == 201
    assert url_reg.json()["domain"] == "example.org"

    # Unsafe URL rejected at API boundary
    bad_reg = client.post(
        f"/api/v1/research-sessions/{session_id}/sources/url",
        json={"url": "http://127.0.0.1:8080/internal"},
        headers=headers,
    )
    assert bad_reg.status_code == 400

    summary = client.get(
        f"/api/v1/research-sessions/{session_id}/sources/verification-summary",
        headers=headers,
    )
    assert summary.status_code == 200
    assert summary.json()["verified_count"] == 1
    assert len(summary.json()["source_families"]) == 2

    # Run execution and verify 10-dimension evidence quality on ClaimAssessment
    run_resp = client.post(
        f"/api/v1/research-sessions/{session_id}/runs",
        json={"execution_mode": "demo"},
        headers=headers,
    )
    assert run_resp.status_code == 201

    claims = client.get(f"/api/v1/research-sessions/{session_id}/claims", headers=headers).json()
    assert len(claims) >= 1
    intel = client.get(
        f"/api/v1/research-sessions/{session_id}/claims/{claims[0]['id']}/intelligence",
        headers=headers,
    )
    assert intel.status_code == 200
    latest = intel.json()["latest_assessment"]
    assert latest is not None
    dims = latest["evidence_summary"]["quality_dimensions"]
    assert len(dims) == 10
    assert "overall_quality_tier" in dims
    assert len(latest["evidence_summary"]["quality_explanation"]) >= 2
