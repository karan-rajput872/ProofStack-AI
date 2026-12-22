"""Phase 9 Qualification Tests: Upload security, concurrency, storage outage, OpenAPI contract, and request tracing."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import Base, build_engine, get_db
from app.main import create_app


def _make_client(tmp_path: Path, **overrides) -> TestClient:
    db_file = tmp_path / "phase9_qual.db"
    kwargs = {
        "app_env": "production",
        "execution_mode": "demo",
        "auth_secret_key": "phase9-super-secret-signing-key-32chars!",
        "dev_database_url": f"sqlite:///{db_file.as_posix()}",
        "cors_allowed_origins": "https://proofstack-ai.vercel.app",
        "upload_storage_dir": (tmp_path / "uploads").as_posix(),
        "irys_blackboard_dir": (tmp_path / "blackboard").as_posix(),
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
    return TestClient(app, base_url="https://testserver")


def test_upload_security_empty_unsupported_traversal_and_malformed_pdf(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    guest = client.post("/api/v1/auth/guest").json()
    headers = {"Authorization": f"Bearer {guest['access_token']}"}

    sess = client.post(
        "/api/v1/research-sessions",
        json={"title": "Upload Security", "original_task": "Verify upload security boundaries."},
        headers=headers,
    ).json()
    sid = sess["id"]

    # Empty file rejected
    empty_resp = client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={"file": ("empty.txt", b"", "text/plain")},
        headers=headers,
    )
    assert empty_resp.status_code == 400

    # Unsupported executable/HTML rejected
    bad_ext = client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={"file": ("payload.html", b"<script>alert(1)</script>", "text/html")},
        headers=headers,
    )
    assert bad_ext.status_code == 400

    # Path traversal filename sanitized safely and never escapes upload root
    trav = client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={"file": ("../../etc/passwd.txt", b"Safe text body.", "text/plain")},
        headers=headers,
    )
    assert trav.status_code == 201
    assert ".." not in trav.json()["normalized_filename"]
    assert "/" not in trav.json()["normalized_filename"]

    # Malformed PDF does not crash server with 500 or leak stack trace
    bad_pdf = client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={"file": ("corrupt.pdf", b"%PDF-1.4\ngarbage-bytes", "application/pdf")},
        headers=headers,
    )
    assert bad_pdf.status_code in (201, 400, 422)
    assert "Traceback" not in bad_pdf.text


def test_concurrent_guest_creation_and_request_id_propagation(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    # Custom X-Request-ID preserved
    custom_req = client.get("/health", headers={"X-Request-ID": "req-phase9-trace-1"})
    assert custom_req.status_code == 200
    assert custom_req.headers["X-Request-ID"] == "req-phase9-trace-1"

    def _create_guest(_: int) -> str:
        r = client.post("/api/v1/auth/guest")
        assert r.status_code == 201
        return r.json()["workspace_id"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        workspaces = list(pool.map(_create_guest, range(4)))
    assert len(set(workspaces)) == 4


def test_openapi_contract_matches_critical_frontend_routes_without_secrets(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    schema_resp = client.get("/openapi.json")
    assert schema_resp.status_code == 200
    assert "phase9-super-secret-signing-key-32chars!" not in schema_resp.text

    paths = set(schema_resp.json()["paths"].keys())
    expected_routes = {
        "/health",
        "/api/v1/health",
        "/api/v1/health/ready",
        "/api/v1/system/status",
        "/api/v1/auth/guest",
        "/api/v1/auth/register",
        "/api/v1/auth/login",
        "/api/v1/auth/logout",
        "/api/v1/auth/me",
        "/api/v1/research-sessions",
        "/api/v1/research-runs/{run_id}/manifest",
        "/api/v1/research-runs/{run_id}/reproduce",
        "/api/v1/research-runs/compare",
        "/api/v1/research-runs/{run_id}/reports",
        "/api/v1/reports/{report_id}/download",
        "/api/v1/research-sessions/{session_id}/sources/url",
    }
    missing = expected_routes - paths
    assert not missing, f"Missing OpenAPI routes: {missing}"


def test_storage_outage_fails_report_cleanly_without_local_fallback(tmp_path: Path) -> None:
    from app.services.report_generation_service import ReportGenerationService
    from app.schemas.reproducibility import ReportGenerateRequest

    client = _make_client(tmp_path)
    guest = client.post("/api/v1/auth/guest").json()
    headers = {"Authorization": f"Bearer {guest['access_token']}"}
    sess = client.post(
        "/api/v1/research-sessions",
        json={"title": "Outage Test", "original_task": "Verify storage outage handling."},
        headers=headers,
    ).json()
    run = client.post(
        f"/api/v1/research-sessions/{sess['id']}/runs",
        json={"execution_mode": "demo"},
        headers=headers,
    ).json()

    # Simulate S3 outage via broken storage backend on ReportGenerationService
    class BrokenStorage:
        backend_name = "s3"

        def save(self, *args, **kwargs):
            raise RuntimeError("Simulated S3 outage")

        def delete(self, *args, **kwargs):
            return False

    # Access session factory directly to verify service handles outage cleanly
    db_gen = client.app.dependency_overrides[get_db]()
    db = next(db_gen)
    try:
        svc = ReportGenerationService(db, client.app.dependency_overrides[get_settings]())
        svc._storage = BrokenStorage()  # type: ignore[assignment]
        rep = svc.generate_report(
            guest["workspace_id"],
            run["id"],
            ReportGenerateRequest(
                report_type="executive_research_summary",
                report_format="markdown",
            ),
        )
        assert rep.status == "failed"
        assert rep.storage_reference is None
        assert "RuntimeError" in (rep.failure_summary or "")
    finally:
        db.close()
