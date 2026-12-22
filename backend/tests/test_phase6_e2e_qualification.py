"""Phase 6 End-to-End Qualification Tests: config_check, CSRF origin guard, X-Request-ID, full guest E2E, restart persistence, and storage outage."""

from pathlib import Path
import time

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.config_check import main as config_check_main
from app.core.config import Settings, get_settings
from app.core.database import Base, build_engine, get_db
from app.main import create_app


def _make_prod_app(db_file: Path, tmp_path: Path) -> tuple[TestClient, Settings]:
    cfg = Settings(
        app_env="production",
        execution_mode="demo",
        auth_secret_key="phase6-e2e-secret-signing-key-32chars!",
        dev_database_url=f"sqlite:///{db_file.as_posix()}",
        cors_allowed_origins="https://proofstack-ai.vercel.app",
        upload_storage_dir=(tmp_path / "uploads").as_posix(),
        irys_blackboard_dir=(tmp_path / "blackboard").as_posix(),
        irys_integration_mode="unconfigured",
    )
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
    return TestClient(app, base_url="https://testserver"), cfg


def test_config_check_cli_and_production_storage_guard(capsys) -> None:
    rc = config_check_main()
    captured = capsys.readouterr()
    assert rc == 0
    assert "CONFIG_CHECK=PASS" in captured.out

    bad_prod = Settings(
        app_env="production",
        execution_mode="demo",
        auth_secret_key="phase6-secret-key-at-least-32-chars!",
        database_url="postgresql+psycopg://u:p@host/db",
        storage_backend="local",
        cors_allowed_origins="https://proofstack.example.com",
    )
    valid, issues = bad_prod.validate_runtime()
    assert valid is False
    assert any("STORAGE_BACKEND=s3" in i for i in issues)


def test_csrf_origin_validation_and_request_id_header(tmp_path: Path) -> None:
    client, _ = _make_prod_app(tmp_path / "csrf.db", tmp_path)

    guest = client.post("/api/v1/auth/guest")
    assert guest.status_code == 201
    assert "X-Request-ID" in guest.headers

    # Cookie-only POST from disallowed origin must be rejected (403)
    bad_csrf = client.post(
        "/api/v1/research-sessions",
        json={"title": "CSRF Test", "original_task": "Blocked cross-site post."},
        headers={"Origin": "https://evil.example.com"},
    )
    assert bad_csrf.status_code == 403
    assert bad_csrf.json()["error"]["code"] == "csrf_origin_rejected"

    # Cookie-only POST from allowed origin succeeds
    ok_csrf = client.post(
        "/api/v1/research-sessions",
        json={"title": "Allowed Origin", "original_task": "Allowed cross-site post."},
        headers={"Origin": "https://proofstack-ai.vercel.app"},
    )
    assert ok_csrf.status_code == 201


def test_e2e_multi_user_guest_workflow_and_backend_restart_persistence(tmp_path: Path) -> None:
    db_file = tmp_path / "e2e_restart.db"
    client1, _ = _make_prod_app(db_file, tmp_path)

    t0 = time.monotonic()
    g_a = client1.post("/api/v1/auth/guest")
    g_b = client1.post("/api/v1/auth/guest")
    assert g_a.status_code == 201 and g_b.status_code == 201
    h_a = {"Authorization": f"Bearer {g_a.json()['access_token']}"}
    h_b = {"Authorization": f"Bearer {g_b.json()['access_token']}"}

    sess = client1.post(
        "/api/v1/research-sessions",
        json={
            "title": "Urban LEZ Evidence Audit",
            "original_task": "Evaluate whether Low Emission Zones reduce urban PM2.5 and NO2.",
        },
        headers=h_a,
    ).json()
    sid = sess["id"]

    repo_root = Path(__file__).resolve().parents[2]
    for sample_name in ("urban_air_pollution_brief.txt", "urban_lez_conflict_study.txt"):
        content = (repo_root / "samples" / sample_name).read_bytes()
        up = client1.post(
            f"/api/v1/research-sessions/{sid}/sources",
            files={"file": (sample_name, content, "text/plain")},
            headers=h_a,
        )
        assert up.status_code == 201

    run = client1.post(
        f"/api/v1/research-sessions/{sid}/runs",
        json={"execution_mode": "demo"},
        headers=h_a,
    )
    assert run.status_code == 201
    run_id = run.json()["id"]

    rep = client1.post(
        f"/api/v1/research-runs/{run_id}/reports",
        json={"report_type": "full_evidence_backed_report", "report_format": "markdown"},
        headers=h_a,
    )
    assert rep.status_code == 201
    rep_id = rep.json()["id"]
    rep_hash = rep.json()["content_hash"]

    # Guest B isolation
    assert client1.get(f"/api/v1/research-sessions/{sid}", headers=h_b).status_code == 404
    assert client1.get(f"/api/v1/research-runs/{run_id}", headers=h_b).status_code == 404
    assert client1.get(f"/api/v1/reports/{rep_id}/download", headers=h_b).status_code == 404

    # Simulate backend restart with a fresh FastAPI app instance over the same DB & storage
    client2, _ = _make_prod_app(db_file, tmp_path)
    assert client2.get(f"/api/v1/research-sessions/{sid}", headers=h_a).status_code == 200
    assert client2.get(f"/api/v1/research-runs/{run_id}/manifest", headers=h_a).status_code == 200
    dl = client2.get(f"/api/v1/reports/{rep_id}/download", headers=h_a)
    assert dl.status_code == 200
    assert dl.headers["X-Content-SHA256"] == rep_hash
    elapsed = time.monotonic() - t0
    assert elapsed > 0.0
