"""Focused unit tests for scripts/qualify_live_ai.py using mocked providers."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import time

import httpx
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.core.config import Settings
from app.services.llm_provider import LLMProviderError, LiveHttpLLMProvider, build_llm_provider
from scripts.qualify_live_ai import run_live_ai_qualification


class _MockLiveProvider:
    def __init__(self, response: object = None, exc: Exception | None = None) -> None:
        self._response = response
        self._exc = exc
        self.calls: list[tuple[str, str]] = []

    def complete_json(self, system_prompt: str, user_prompt: str, *, timeout_seconds: float = 30.0):
        self.calls.append((system_prompt, user_prompt))
        if self._exc is not None:
            raise self._exc
        return self._response


def test_live_ai_missing_credentials_returns_blocked() -> None:
    rc, report = run_live_ai_qualification({})
    assert rc == 2
    assert report["status"] == "BLOCKED"


def test_live_ai_gemini_priority_factory_signature_and_complete_json_pass() -> None:
    recorded_factory_calls: list[tuple[str, str]] = []
    mock_provider = _MockLiveProvider(response={"ok": True})

    def _factory(settings, *, mode: str):
        recorded_factory_calls.append((settings.llm_provider, mode))
        # Also verify real build_llm_provider accepts (settings, mode="live")
        real_provider = build_llm_provider(settings, mode=mode)
        assert isinstance(real_provider, LiveHttpLLMProvider)
        return mock_provider

    env = {
        "GEMINI_API_KEY": "AIzaSyFAKE_GEMINI_SECRET_KEY_12345",
        "OPENAI_API_KEY": "sk-FAKE_OPENAI_SECRET_KEY_12345",
    }
    rc, report = run_live_ai_qualification(env, provider_factory=_factory)
    assert rc == 0
    assert report["status"] == "PASS"
    assert recorded_factory_calls == [("gemini", "live")]
    assert len(mock_provider.calls) == 1
    dumped = json.dumps(report)
    assert "AIzaSyFAKE_GEMINI_SECRET_KEY_12345" not in dumped
    assert "sk-FAKE_OPENAI_SECRET_KEY_12345" not in dumped


def test_live_ai_empty_or_invalid_response_fails() -> None:
    for bad_resp in ({}, {"ok": False}, {"status": "ok"}, None, "not-a-dict"):
        mock_provider = _MockLiveProvider(response=bad_resp)
        rc, report = run_live_ai_qualification(
            {"GEMINI_API_KEY": "AIzaSyFAKE_GEMINI_SECRET_KEY_12345"},
            provider_factory=lambda settings, *, mode: mock_provider,
        )
        assert rc == 1
        assert report["status"] == "FAIL"


def test_live_ai_provider_exception_fails_and_redacts_secrets() -> None:
    secret = "AIzaSyFAKE_GEMINI_SECRET_KEY_99999"
    exc = LLMProviderError(
        f"Request to https://generativelanguage.googleapis.com/v1beta/models/gemini:generateContent?key={secret} failed with Bearer {secret}"
    )
    mock_provider = _MockLiveProvider(exc=exc)
    rc, report = run_live_ai_qualification(
        {"GEMINI_API_KEY": secret},
        provider_factory=lambda settings, *, mode: mock_provider,
    )
    assert rc == 1
    assert report["status"] == "FAIL"
    assert report["detail"]["error_type"] == "LLMProviderError"
    dumped = json.dumps(report)
    assert secret not in dumped
    assert "[REDACTED]" in dumped


def test_gemini_default_model_and_override_with_mock_http(monkeypatch: pytest.MonkeyPatch) -> None:
    default_cfg = Settings(
        execution_mode="live",
        llm_provider="gemini",
        gemini_api_key="AIzaSyFAKE_GEMINI_SECRET_KEY_TEST",
    )
    assert default_cfg.gemini_model == "gemini-3.1-flash-lite"

    override_cfg = Settings(
        execution_mode="live",
        llm_provider="gemini",
        gemini_model="gemini-3.1-flash-lite-custom",
        gemini_api_key="AIzaSyFAKE_GEMINI_SECRET_KEY_TEST",
    )
    assert override_cfg.gemini_model == "gemini-3.1-flash-lite-custom"

    captured: list[tuple[str, dict[str, str]]] = []

    def _mock_ok(url: str, **kwargs):
        captured.append((url, kwargs.get("headers", {})))
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": "{\"ok\": true}"}]}}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", _mock_ok)
    provider = build_llm_provider(default_cfg, mode="live")
    out = provider.complete_json("sys", "usr")
    assert out == {"ok": True}
    assert captured[0][0] == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite:generateContent"
    assert captured[0][1]["x-goog-api-key"] == "AIzaSyFAKE_GEMINI_SECRET_KEY_TEST"
    assert "AIzaSyFAKE_GEMINI_SECRET_KEY_TEST" not in captured[0][0]

    # Empty gemini_model falls back to gemini-3.1-flash-lite
    fallback_cfg = Settings(
        execution_mode="live",
        llm_provider="gemini",
        gemini_model="   ",
        gemini_api_key="AIzaSyFAKE_GEMINI_SECRET_KEY_TEST",
    )
    captured.clear()
    build_llm_provider(fallback_cfg, mode="live").complete_json("sys", "usr")
    assert captured[0][0] == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite:generateContent"


def test_gemini_http_error_diagnostics_and_invalid_json(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "AIzaSyFAKE_GEMINI_SECRET_KEY_ERR"
    cfg = Settings(
        execution_mode="live",
        llm_provider="gemini",
        gemini_api_key=secret,
    )
    provider = LiveHttpLLMProvider(cfg)

    for code, g_status, g_msg in [
        (400, "INVALID_ARGUMENT", "Bad request payload"),
        (403, "PERMISSION_DENIED", "API key not valid"),
        (404, "NOT_FOUND", "Model not found"),
        (429, "RESOURCE_EXHAUSTED", "Quota exceeded"),
        (503, "UNAVAILABLE", "Service unavailable"),
    ]:
        def _mock_err(url: str, **kwargs):
            return httpx.Response(
                code,
                json={"error": {"code": code, "status": g_status, "message": g_msg}},
                request=httpx.Request("POST", url),
            )

        monkeypatch.setattr(httpx, "post", _mock_err)
        with pytest.raises(LLMProviderError) as exc_info:
            provider.complete_json("sys", "usr")
        msg = str(exc_info.value)
        assert str(code) in msg
        assert g_status in msg
        assert g_msg in msg
        assert secret not in msg

    def _mock_bad_json(url: str, **kwargs):
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": "not json {"}]}}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", _mock_bad_json)
    with pytest.raises(LLMProviderError) as exc_json:
        provider.complete_json("sys", "usr")
    assert "malformed JSON" in str(exc_json.value)

    # Blocked/empty candidates should report blockReason/finishReason cleanly
    def _mock_blocked(*args, **kwargs):
        return httpx.Response(
            200,
            json={"candidates": [], "promptFeedback": {"blockReason": "SAFETY"}},
            request=httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent"),
        )

    monkeypatch.setattr(httpx, "post", _mock_blocked)
    with pytest.raises(LLMProviderError) as exc_blk:
        provider.complete_json("sys", "usr")
    assert "SAFETY" in str(exc_blk.value)
    assert exc_blk.value.retryable is False


def test_gemini_retry_and_no_retry_policies(monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(time, "sleep", lambda s: sleeps.append(s))
    secret = "AIzaSyFAKE_GEMINI_RETRY_TEST"
    cfg = Settings(execution_mode="live", llm_provider="gemini", gemini_api_key=secret)
    provider = LiveHttpLLMProvider(cfg)
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite:generateContent"

    # 1. 503 followed by success (2 attempts)
    calls = {"n": 0}

    def _503_then_ok(u, **kw):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(503, json={"error": {"code": 503, "status": "UNAVAILABLE", "message": "Busy"}}, request=httpx.Request("POST", u))
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "{\"ok\": true}"}]}}]}, request=httpx.Request("POST", u))

    monkeypatch.setattr(httpx, "post", _503_then_ok)
    assert provider.complete_json("sys", "usr") == {"ok": True}
    assert provider.last_attempts == 2
    assert len(sleeps) == 1

    # 2. 503 on all 3 attempts
    sleeps.clear()
    monkeypatch.setattr(httpx, "post", lambda u, **kw: httpx.Response(503, json={"error": {"code": 503, "status": "UNAVAILABLE", "message": "Still busy"}}, request=httpx.Request("POST", u)))
    with pytest.raises(LLMProviderError) as exc_503:
        provider.complete_json("sys", "usr")
    assert exc_503.value.attempts == 3
    assert exc_503.value.status_code == 503
    assert exc_503.value.retryable is True
    assert len(sleeps) == 2

    # 3. Timeout followed by success
    sleeps.clear()
    t_calls = {"n": 0}

    def _to_then_ok(u, **kw):
        t_calls["n"] += 1
        if t_calls["n"] == 1:
            raise httpx.ReadTimeout("read timed out")
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "{\"ok\": true}"}]}}]}, request=httpx.Request("POST", u))

    monkeypatch.setattr(httpx, "post", _to_then_ok)
    assert provider.complete_json("sys", "usr") == {"ok": True}
    assert provider.last_attempts == 2

    # 4. Timeout on all 3 attempts
    sleeps.clear()
    monkeypatch.setattr(httpx, "post", lambda u, **kw: (_ for _ in ()).throw(httpx.ReadTimeout("read timed out")))
    with pytest.raises(LLMProviderError) as exc_to:
        provider.complete_json("sys", "usr")
    assert exc_to.value.attempts == 3
    assert exc_to.value.retryable is True

    # 5. 429 with Retry-After respected
    sleeps.clear()
    r_calls = {"n": 0}

    def _429_then_ok(u, **kw):
        r_calls["n"] += 1
        if r_calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "4"}, json={"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "Rate limited"}}, request=httpx.Request("POST", u))
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "{\"ok\": true}"}]}}]}, request=httpx.Request("POST", u))

    monkeypatch.setattr(httpx, "post", _429_then_ok)
    assert provider.complete_json("sys", "usr") == {"ok": True}
    assert sleeps[0] >= 4.0

    # 6. Non-retryable 400, 401, 403, 404 stop at 1 attempt
    for non_retry_code in (400, 401, 403, 404):
        sleeps.clear()
        monkeypatch.setattr(httpx, "post", lambda u, **kw: httpx.Response(non_retry_code, json={"error": {"code": non_retry_code, "status": "ERR", "message": "No retry"}}, request=httpx.Request("POST", u)))
        with pytest.raises(LLMProviderError) as exc_nr:
            provider.complete_json("sys", "usr")
        assert exc_nr.value.attempts == 1
        assert exc_nr.value.retryable is False
        assert len(sleeps) == 0

    # 7. Empty generation content stops at 1 attempt
    monkeypatch.setattr(httpx, "post", lambda u, **kw: httpx.Response(200, json={"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": []}}]}, request=httpx.Request("POST", u)))
    with pytest.raises(LLMProviderError) as exc_empty:
        provider.complete_json("sys", "usr")
    assert exc_empty.value.attempts == 1
    assert "empty candidate content" in str(exc_empty.value)


def test_gemini_fallback_model_and_agent_routing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(time, "sleep", lambda _s: None)
    cfg = Settings(
        _env_file=None,
        execution_mode="live",
        llm_provider="gemini",
        gemini_api_key="AIzaSyFAKE_FALLBACK_TEST",
        gemini_model="gemini-3.1-flash-lite",
        gemini_fallback_model="gemini-2.5-flash",
    )
    provider = LiveHttpLLMProvider(cfg)
    assert provider.resolve_model_for_agent("planner") == "gemini-3.1-flash-lite"

    seen_urls: list[str] = []

    def _primary_503_fallback_ok(u, **kw):
        seen_urls.append(u)
        if "gemini-3.1-flash-lite" in u:
            return httpx.Response(503, json={"error": {"code": 503, "status": "UNAVAILABLE", "message": "Busy"}}, request=httpx.Request("POST", u))
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "{\"ok\": true, \"fallback\": true}"}]}}]}, request=httpx.Request("POST", u))

    monkeypatch.setattr(httpx, "post", _primary_503_fallback_ok)
    res = provider.complete_json("sys", "usr", agent_role="synthesis")
    assert res == {"ok": True, "fallback": True}
    assert provider.last_model_used == "gemini-2.5-flash"
    assert any("gemini-2.5-flash" in u for u in seen_urls)

    # Primary 404 triggers single-attempt fallback
    seen_urls.clear()

    def _primary_404_fallback_ok(u, **kw):
        seen_urls.append(u)
        if "gemini-3.1-flash-lite" in u:
            return httpx.Response(404, json={"error": {"code": 404, "status": "NOT_FOUND", "message": "Model missing"}}, request=httpx.Request("POST", u))
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "{\"ok\": true, \"recovered_404\": true}"}]}}]}, request=httpx.Request("POST", u))

    monkeypatch.setattr(httpx, "post", _primary_404_fallback_ok)
    res_404 = provider.complete_json("sys", "usr", agent_role="planner")
    assert res_404 == {"ok": True, "recovered_404": True}
    assert provider.last_model_used == "gemini-2.5-flash"

    # When fallback also fails, primary error diagnostics are retained
    monkeypatch.setattr(
        httpx,
        "post",
        lambda u, **kw: httpx.Response(503 if "gemini-3.1-flash-lite" in u else 500, json={"error": {"status": "UNAVAILABLE", "message": "Both down"}}, request=httpx.Request("POST", u)),
    )
    with pytest.raises(LLMProviderError) as exc_both:
        provider.complete_json("sys", "usr")
    assert exc_both.value.status_code == 503
    assert exc_both.value.model == "gemini-3.1-flash-lite"

    # Identical primary and fallback makes no duplicate fallback call
    same_cfg = Settings(
        _env_file=None,
        execution_mode="live",
        llm_provider="gemini",
        gemini_api_key="AIzaSyFAKE_SAME_TEST",
        gemini_model="gemini-3.1-flash-lite",
        gemini_fallback_model="gemini-3.1-flash-lite",
    )
    same_provider = LiveHttpLLMProvider(same_cfg)
    same_calls = {"n": 0}

    def _404_same(u, **kw):
        same_calls["n"] += 1
        return httpx.Response(404, json={"error": {"code": 404, "status": "NOT_FOUND", "message": "Missing"}}, request=httpx.Request("POST", u))

    monkeypatch.setattr(httpx, "post", _404_same)
    with pytest.raises(LLMProviderError):
        same_provider.complete_json("sys", "usr")
    assert same_calls["n"] == 1
