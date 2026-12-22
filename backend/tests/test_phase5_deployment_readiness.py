"""Phase 5 Deployment & Production Readiness tests."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app


def test_readiness_endpoint_distinguishes_dev_and_unconfigured_production(tmp_path: Path) -> None:
    dev_cfg = Settings(
        app_env="development",
        execution_mode="demo",
        upload_storage_dir=(tmp_path / "uploads").as_posix(),
        irys_blackboard_dir=(tmp_path / "bb").as_posix(),
    )
    app = create_app(dev_cfg)
    app.dependency_overrides[get_settings] = lambda: dev_cfg
    client = TestClient(app)
    resp = client.get("/api/v1/health/ready")
    assert resp.status_code == 200
    assert resp.json()["integrations"]["storage"]["operational"] is True

    prod_missing_db = Settings(
        app_env="production",
        execution_mode="demo",
        cors_allowed_origins="https://proofstack.example.com",
        upload_storage_dir=(tmp_path / "uploads").as_posix(),
        irys_blackboard_dir=(tmp_path / "bb").as_posix(),
    )
    app2 = create_app(prod_missing_db)
    app2.dependency_overrides[get_settings] = lambda: prod_missing_db
    client2 = TestClient(app2)
    resp2 = client2.get("/api/v1/health/ready")
    assert resp2.status_code == 503
    assert resp2.json()["configuration"]["valid"] is False


def test_production_runtime_validation_flags_missing_db_and_localhost_cors() -> None:
    cfg = Settings(
        app_env="production",
        execution_mode="demo",
        cors_allowed_origins="http://localhost:3000",
    )
    valid, issues = cfg.validate_runtime()
    assert valid is False
    assert any("DATABASE_URL" in i for i in issues)
    assert any("localhost" in i for i in issues)


def test_deployment_artifacts_exist_and_have_no_reload_or_secrets() -> None:
    root = Path(__file__).resolve().parents[2]
    dockerfile = (root / "backend" / "Dockerfile").read_text(encoding="utf-8")
    dockerignore = (root / "backend" / ".dockerignore").read_text(encoding="utf-8")
    render_yaml = (root / "render.yaml").read_text(encoding="utf-8")

    assert "--reload" not in dockerfile
    assert "uvicorn app.main:app" in dockerfile
    assert ".env" in dockerignore
    assert "healthCheckPath: /api/v1/health/ready" in render_yaml
