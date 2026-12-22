"""Phase 10 Qualification Tests: API payload contracts, report SHA-256 integrity,
isolated SQLite backup/restore recovery drill, and local latency/concurrency baseline.
"""

from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import shutil
import statistics
import time

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import Base, build_engine, get_db
from app.main import create_app


def _make_client(tmp_path: Path, db_name: str = "phase10_qual.db", **overrides) -> tuple[TestClient, Path, Path]:
    db_file = tmp_path / db_name
    uploads_dir = tmp_path / "uploads"
    bb_dir = tmp_path / "blackboard"
    kwargs = {
        "app_env": "production",
        "execution_mode": "demo",
        "auth_secret_key": "phase10-super-secret-signing-key-32chars!",
        "dev_database_url": f"sqlite:///{db_file.as_posix()}",
        "cors_allowed_origins": "https://proofstack-ai.vercel.app",
        "upload_storage_dir": uploads_dir.as_posix(),
        "irys_blackboard_dir": bb_dir.as_posix(),
        "irys_integration_mode": "unconfigured",
        "rate_limit_enabled": False,
    }
    kwargs.update(overrides)
    cfg = Settings(**{**kwargs, "database_url": None})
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
    return TestClient(app, base_url="https://testserver"), db_file, uploads_dir


def test_phase10_api_contract_payloads_and_schemas(tmp_path: Path) -> None:
    # Development readiness returns 200; production without postgres/s3 returns 503
    dev_client, _, _ = _make_client(tmp_path / "dev", app_env="development")
    h = dev_client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    r_dev = dev_client.get("/api/v1/health/ready")
    assert r_dev.status_code == 200
    r_json = r_dev.json()
    assert r_json["configuration"]["valid"] is True
    assert r_json["integrations"]["storage"]["operational"] is True

    prod_client, _, _ = _make_client(tmp_path / "prod", app_env="production")
    r_prod = prod_client.get("/api/v1/health/ready")
    assert r_prod.status_code == 503

    sys_status = prod_client.get("/api/v1/system/status")
    assert sys_status.status_code == 200
    s_json = sys_status.json()
    assert {"configuration", "integrations"}.issubset(s_json.keys())
    assert s_json["configuration"]["valid"] is False

    # Guest auth contract
    guest_resp = prod_client.post("/api/v1/auth/guest")
    assert guest_resp.status_code == 201
    guest = guest_resp.json()
    assert {
        "access_token",
        "token_type",
        "user_id",
        "workspace_id",
        "display_name",
        "is_guest",
        "expires_at",
    }.issubset(guest.keys())
    headers = {"Authorization": f"Bearer {guest['access_token']}"}

    # Session create contract
    sess_resp = prod_client.post(
        "/api/v1/research-sessions",
        json={"title": "Phase 10 Contract Check", "original_task": "Verify API contracts end to end."},
        headers=headers,
    )
    assert sess_resp.status_code == 201
    sess = sess_resp.json()
    assert {"id", "title", "original_task", "status", "workspace_id"}.issubset(sess.keys())

    # Upload source contract
    up_resp = prod_client.post(
        f"/api/v1/research-sessions/{sess['id']}/sources",
        files={"file": ("evidence.txt", b"Air quality improved by 24 percent after LEZ rollout.", "text/plain")},
        headers=headers,
    )
    assert up_resp.status_code == 201
    up = up_resp.json()
    assert {"id", "original_filename", "sha256_checksum", "ingestion_status"}.issubset(up.keys())
    assert len(up["sha256_checksum"]) == 64

    # Execute & runs contract
    exec_resp = prod_client.post(
        f"/api/v1/research-sessions/{sess['id']}/runs",
        json={"execution_mode": "demo"},
        headers=headers,
    )
    assert exec_resp.status_code == 201
    runs_resp = prod_client.get(f"/api/v1/research-sessions/{sess['id']}/runs", headers=headers)
    assert runs_resp.status_code == 200
    runs = runs_resp.json()
    assert len(runs) >= 1
    assert {"id", "run_number", "status", "execution_mode"}.issubset(runs[0].keys())


def test_phase10_report_sha256_integrity_and_cross_workspace_denial(tmp_path: Path) -> None:
    client, _, _ = _make_client(tmp_path)
    guest_a = client.post("/api/v1/auth/guest").json()
    guest_b = client.post("/api/v1/auth/guest").json()
    headers_a = {"Authorization": f"Bearer {guest_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {guest_b['access_token']}"}

    sess = client.post(
        "/api/v1/research-sessions",
        json={"title": "Report Integrity", "original_task": "Verify multi-format report hashes and isolation."},
        headers=headers_a,
    ).json()
    client.post(
        f"/api/v1/research-sessions/{sess['id']}/sources",
        files={"file": ("brief.txt", b"Measured PM2.5 dropped 18% across monitoring stations.", "text/plain")},
        headers=headers_a,
    )
    run_resp = client.post(
        f"/api/v1/research-sessions/{sess['id']}/runs",
        json={"execution_mode": "demo"},
        headers=headers_a,
    )
    assert run_resp.status_code == 201
    run_id = run_resp.json()["id"]

    for fmt, prefix in [("markdown", b"#"), ("pdf", b"%PDF-"), ("docx", b"PK")]:
        rep_resp = client.post(
            f"/api/v1/research-runs/{run_id}/reports",
            json={"report_type": "executive_research_summary", "report_format": fmt},
            headers=headers_a,
        )
        assert rep_resp.status_code == 201, rep_resp.text
        rep = rep_resp.json()
        dl = client.get(f"/api/v1/reports/{rep['id']}/download", headers=headers_a)
        assert dl.status_code == 200
        assert len(dl.content) > 0
        if fmt == "markdown":
            assert b"ProofStack" in dl.content or dl.content.startswith(prefix)
        else:
            assert dl.content.startswith(prefix)
        assert hashlib.sha256(dl.content).hexdigest() == rep["content_hash"]
        assert dl.headers["X-Content-SHA256"] == rep["content_hash"]

        # Guest B must be denied
        denied = client.get(f"/api/v1/reports/{rep['id']}/download", headers=headers_b)
        assert denied.status_code in (403, 404)

    denied_run = client.get(f"/api/v1/research-runs/{run_id}", headers=headers_b)
    assert denied_run.status_code in (403, 404)


def test_phase10_sqlite_backup_and_restore_recovery_drill(tmp_path: Path) -> None:
    primary_dir = tmp_path / "primary"
    primary_dir.mkdir(parents=True, exist_ok=True)
    client, db_file, uploads_dir = _make_client(primary_dir, db_name="primary.db")

    guest = client.post("/api/v1/auth/guest").json()
    headers = {"Authorization": f"Bearer {guest['access_token']}"}
    sess = client.post(
        "/api/v1/research-sessions",
        json={"title": "Recovery Drill", "original_task": "Verify SQLite backup and restore preserves provenance."},
        headers=headers,
    ).json()
    client.post(
        f"/api/v1/research-sessions/{sess['id']}/sources",
        files={"file": ("source.txt", b"Backup restore verification dataset.", "text/plain")},
        headers=headers,
    )
    run_id = client.post(
        f"/api/v1/research-sessions/{sess['id']}/runs",
        json={"execution_mode": "demo"},
        headers=headers,
    ).json()["id"]
    rep = client.post(
        f"/api/v1/research-runs/{run_id}/reports",
        json={"report_type": "executive_research_summary", "report_format": "markdown"},
        headers=headers,
    ).json()
    orig_bytes = client.get(f"/api/v1/reports/{rep['id']}/download", headers=headers).content
    orig_sha = hashlib.sha256(orig_bytes).hexdigest()

    # Backup DB + uploads to isolated restore directory
    restore_dir = tmp_path / "restored"
    restore_dir.mkdir(parents=True, exist_ok=True)
    restored_db = restore_dir / "restored.db"
    shutil.copy2(db_file, restored_db)
    if uploads_dir.exists():
        shutil.copytree(uploads_dir, restore_dir / "uploads", dirs_exist_ok=True)

    # Boot fresh app against restored DB & uploads
    restored_client, _, _ = _make_client(restore_dir, db_name="restored.db")
    restored_sess = restored_client.get(f"/api/v1/research-sessions/{sess['id']}", headers=headers)
    assert restored_sess.status_code == 200
    assert restored_sess.json()["title"] == "Recovery Drill"

    restored_dl = restored_client.get(f"/api/v1/reports/{rep['id']}/download", headers=headers)
    assert restored_dl.status_code == 200
    assert hashlib.sha256(restored_dl.content).hexdigest() == orig_sha


def test_phase10_latency_and_concurrency_baseline(tmp_path: Path) -> None:
    client, _, _ = _make_client(tmp_path)
    health_ms: list[float] = []
    for _ in range(10):
        t0 = time.perf_counter()
        resp = client.get("/health")
        assert resp.status_code == 200
        health_ms.append((time.perf_counter() - t0) * 1000.0)

    guest = client.post("/api/v1/auth/guest").json()
    headers = {"Authorization": f"Bearer {guest['access_token']}"}

    def _create_session(idx: int) -> tuple[int, float]:
        t0 = time.perf_counter()
        r = client.post(
            "/api/v1/research-sessions",
            json={"title": f"Concurrent {idx}", "original_task": f"Concurrent latency test {idx}."},
            headers=headers,
        )
        return r.status_code, (time.perf_counter() - t0) * 1000.0

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_create_session, range(8)))

    assert all(code == 201 for code, _ in results)
    sess_ms = [ms for _, ms in results]
    assert statistics.median(health_ms) < 500.0
    assert max(sess_ms) < 5000.0
    print(
        f"PHASE10_LATENCY health_p50={statistics.median(health_ms):.2f}ms "
        f"health_max={max(health_ms):.2f}ms session_p50={statistics.median(sess_ms):.2f}ms "
        f"session_max={max(sess_ms):.2f}ms"
    )
