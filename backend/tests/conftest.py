"""Shared pytest fixtures for deterministic backend test isolation."""

from __future__ import annotations

import pytest

from app.core.config import get_settings

_ISOLATED_ENV_VARS = (
    "GEMINI_API_KEY",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "LLM_PROVIDER",
    "EXECUTION_MODE",
    "DATABASE_URL",
    "IRYS_ENABLED",
    "IRYS_ALLOW_MAINNET",
    "IRYS_USE_MOCK",
    "IRYS_SIGNER_PRIVATE_KEY",
    "IRYS_RPC_URL",
    "IRYS_INTEGRATION_MODE",
)


@pytest.fixture(autouse=True)
def _isolate_ambient_env_and_settings_cache(monkeypatch: pytest.MonkeyPatch):
    """Prevent inherited developer shell env vars from leaking into unit/integration tests."""
    for var in _ISOLATED_ENV_VARS:
        monkeypatch.delenv(var, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
