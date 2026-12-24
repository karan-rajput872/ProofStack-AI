"""Automated tests for ProofStack AI Phase 1 backend foundation."""

from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.main import create_app


def _make_client(settings: Settings | None = None) -> TestClient:
    cfg = settings or Settings(_env_file=None)
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    return TestClient(app)


def test_root_health_returns_ok() -> None:
    client = _make_client()
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "proofstack-ai-backend"
    assert "timestamp" in data


def test_api_v1_health_returns_ok() -> None:
    client = _make_client()
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["api_version"] == "v1"
    assert data["execution_mode"] == "demo"


def test_system_status_distinguishes_configured_and_operational(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for var in (
        "GEMINI_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "LLM_PROVIDER",
        "DATABASE_URL",
        "IRYS_INTEGRATION_MODE",
        "EXECUTION_MODE",
    ):
        monkeypatch.delenv(var, raising=False)
    get_settings.cache_clear()

    client = _make_client()
    response = client.get("/api/v1/system/status")
    assert response.status_code == 200
    data = response.json()

    assert data["service"]["status"] == "running"
    assert data["configuration"]["valid"] is True

    db = data["integrations"]["database"]
    assert db["configured"] is False
    assert db["reachable"] is False
    assert db["operational"] is False

    irys = data["integrations"]["irys"]
    assert irys["configured"] is False
    assert irys["operational"] is False

    llm = data["integrations"]["llm_provider"]
    assert llm["configured"] is False
    assert llm["operational"] is False


def test_system_status_distinguishes_configured_but_unreachable_from_unconfigured() -> None:
    cfg = Settings(
        _env_file=None,
        llm_provider="gemini",
        gemini_api_key="test-fake-gemini-key-for-status-only",
        database_url="postgresql+psycopg://user:pass@127.0.0.1:1/nonexistent_test_db",
    )
    client = _make_client(cfg)
    response = client.get("/api/v1/system/status")
    assert response.status_code == 200
    data = response.json()

    llm = data["integrations"]["llm_provider"]
    assert llm["configured"] is True
    assert llm["operational"] is False

    db = data["integrations"]["database"]
    assert db["configured"] is True
    assert db["reachable"] is False
    assert db["operational"] is False


def test_invalid_live_mode_without_llm_key_reports_config_issue() -> None:
    cfg = Settings(execution_mode="live", llm_provider="gemini", gemini_api_key="your_key_here")
    valid, issues = cfg.validate_runtime()
    assert valid is False
    assert len(issues) == 1
    assert "EXECUTION_MODE=live" in issues[0]

    client = _make_client(cfg)
    response = client.get("/api/v1/system/status")
    assert response.status_code == 200
    assert response.json()["configuration"]["valid"] is False


def test_invalid_cors_origin_raises_validation_error() -> None:
    with pytest.raises(ValidationError):
        Settings(cors_allowed_origins="*")

    with pytest.raises(ValidationError):
        Settings(cors_allowed_origins="not-a-url")


def test_error_handling_uses_standard_envelope() -> None:
    client = _make_client()
    response = client.get("/api/v1/nonexistent-route")
    assert response.status_code == 404
    data = response.json()
    assert "error" in data
    assert data["error"]["code"] == "http_404"
    assert "C:\\" not in response.text


def test_cors_allows_configured_origin_and_blocks_others() -> None:
    cfg = Settings(cors_allowed_origins="http://localhost:3000")
    client = _make_client(cfg)

    allowed = client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3000"

    disallowed = client.get("/health", headers={"Origin": "https://evil.example.com"})
    assert disallowed.status_code == 200
    assert "access-control-allow-origin" not in disallowed.headers
