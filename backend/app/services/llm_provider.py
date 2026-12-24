"""Provider-agnostic LLM abstraction for demo and live execution modes."""

from __future__ import annotations

import json
import random
import time
from typing import Any, Protocol

import httpx

from app.core.config import Settings


class LLMProviderError(RuntimeError):
    """Raised when a live LLM provider call fails or returns invalid output."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        provider: str | None = None,
        model: str | None = None,
        error_status: str | None = None,
        retryable: bool = False,
        attempts: int = 1,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.provider = provider
        self.model = model
        self.error_status = error_status
        self.retryable = retryable
        self.attempts = attempts


class LLMProvider(Protocol):
    provider_name: str

    def complete_json(
        self, system_prompt: str, user_prompt: str, *, timeout_seconds: float = 30.0
    ) -> dict[str, Any]:
        ...


class DemoDeterministicProvider:
    """Deterministic provider for demo mode. Never pretends to be a live LLM."""

    provider_name = "demo_deterministic"

    def complete_json(
        self, system_prompt: str, user_prompt: str, *, timeout_seconds: float = 30.0
    ) -> dict[str, Any]:
        return {
            "mode": "demo",
            "note": "Deterministic demonstration output (no external LLM invoked).",
            "prompt_excerpt": user_prompt[:160],
        }


class LiveHttpLLMProvider:
    """HTTP-based live LLM provider supporting Gemini, OpenAI, and Anthropic."""

    RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})
    MAX_ATTEMPTS = 3
    BASE_BACKOFF_SECONDS = (2.0, 5.0)
    MAX_RETRY_DELAY_SECONDS = 15.0

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.provider_name = settings.llm_provider
        self.last_attempts: int = 0
        self.last_model_used: str | None = None

    def resolve_model_for_agent(self, agent_role: str | None = None) -> str:
        """Resolve configured Gemini model with centralized primary default."""
        primary = (getattr(self._settings, "gemini_model", None) or "gemini-3.1-flash-lite").strip() or "gemini-3.1-flash-lite"
        # All six roles currently share the verified primary model unless overridden.
        _ = agent_role
        return primary

    def complete_json(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        timeout_seconds: float = 45.0,
        agent_role: str | None = None,
    ) -> dict[str, Any]:
        if not self._settings.active_llm_key_configured():
            raise LLMProviderError(
                f"Live LLM provider '{self.provider_name}' has no valid API key configured."
            )

        if self.provider_name == "openai" and self._settings.openai_api_key:
            return self._call_openai(
                self._settings.openai_api_key, system_prompt, user_prompt, timeout_seconds
            )
        if self.provider_name == "gemini" and self._settings.gemini_api_key:
            return self._call_gemini(
                self._settings.gemini_api_key,
                system_prompt,
                user_prompt,
                timeout_seconds,
                agent_role=agent_role,
            )
        if self.provider_name == "anthropic" and self._settings.anthropic_api_key:
            return self._call_anthropic(
                self._settings.anthropic_api_key, system_prompt, user_prompt, timeout_seconds
            )
        raise LLMProviderError(f"Unsupported or unconfigured LLM provider: {self.provider_name}")

    def _extract_error_fields(self, resp: httpx.Response) -> tuple[str, str | None]:
        try:
            body = resp.json()
        except Exception:
            return "", None
        if isinstance(body, dict):
            err = body.get("error")
            if isinstance(err, dict):
                err_status = str(err["status"]) if err.get("status") else None
                parts = [str(p) for p in (err.get("status"), err.get("message")) if p]
                return " - ".join(parts)[:200], err_status
            if err:
                return str(err)[:200], None
        return "", None

    def _parse_retry_after(self, resp: httpx.Response) -> float | None:
        raw = resp.headers.get("Retry-After") or resp.headers.get("retry-after")
        if not raw:
            return None
        try:
            val = float(raw.strip())
            return max(0.0, min(val, self.MAX_RETRY_DELAY_SECONDS))
        except ValueError:
            return None

    def _compute_backoff(self, attempt_idx: int, retry_after: float | None = None) -> float:
        base = self.BASE_BACKOFF_SECONDS[min(attempt_idx, len(self.BASE_BACKOFF_SECONDS) - 1)]
        jitter = random.uniform(0.0, 0.5)
        delay = min(base + jitter, self.MAX_RETRY_DELAY_SECONDS)
        if retry_after is not None:
            delay = max(delay, min(retry_after, self.MAX_RETRY_DELAY_SECONDS))
        return delay

    def _handle_http_response(
        self, resp: httpx.Response, provider: str, *, model: str | None = None, attempts: int = 1
    ) -> None:
        detail, err_status = self._extract_error_fields(resp)
        suffix = f" ({detail})" if detail else ""
        if resp.status_code in (401, 403):
            raise LLMProviderError(
                f"{provider} authentication failed (HTTP {resp.status_code}){suffix}.",
                status_code=resp.status_code,
                provider=provider.lower(),
                model=model,
                error_status=err_status,
                retryable=False,
                attempts=attempts,
            )
        if resp.status_code == 429:
            raise LLMProviderError(
                f"{provider} rate limit exceeded (HTTP 429){suffix}.",
                status_code=429,
                provider=provider.lower(),
                model=model,
                error_status=err_status,
                retryable=True,
                attempts=attempts,
            )
        if resp.status_code >= 400:
            raise LLMProviderError(
                f"{provider} request failed (HTTP {resp.status_code}){suffix}.",
                status_code=resp.status_code,
                provider=provider.lower(),
                model=model,
                error_status=err_status,
                retryable=resp.status_code in self.RETRYABLE_STATUS_CODES,
                attempts=attempts,
            )

    def _call_openai(
        self, api_key: str, system_prompt: str, user_prompt: str, timeout: float
    ) -> dict[str, Any]:
        try:
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": "gpt-4o-mini",
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.1,
                },
                timeout=timeout,
            )
            self._handle_http_response(resp, "OpenAI")
            content = resp.json()["choices"][0]["message"]["content"]
            return json.loads(content)
        except LLMProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise LLMProviderError("OpenAI request timed out.") from exc
        except json.JSONDecodeError as exc:
            raise LLMProviderError("OpenAI returned malformed JSON output.") from exc
        except Exception as exc:
            raise LLMProviderError(f"OpenAI call failed: {type(exc).__name__}") from exc

    def _call_gemini_once(
        self,
        api_key: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        timeout: float,
        *,
        max_attempts: int | None = None,
    ) -> dict[str, Any]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        http_timeout = httpx.Timeout(connect=10.0, read=timeout, write=15.0, pool=10.0)
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.1,
            },
        }
        headers = {"x-goog-api-key": api_key}

        total_attempts = max_attempts or self.MAX_ATTEMPTS
        last_exc: LLMProviderError | None = None
        for attempt in range(1, total_attempts + 1):
            self.last_attempts = attempt
            self.last_model_used = model
            retry_after: float | None = None
            try:
                resp = httpx.post(url, headers=headers, json=payload, timeout=http_timeout)
                if resp.status_code in self.RETRYABLE_STATUS_CODES:
                    retry_after = self._parse_retry_after(resp)
                self._handle_http_response(resp, "Gemini", model=model, attempts=attempt)
                body = resp.json()
                candidates = body.get("candidates") or []
                if not candidates:
                    block_reason = (body.get("promptFeedback") or {}).get("blockReason", "unknown")
                    raise LLMProviderError(
                        f"Gemini returned no candidates (blockReason={block_reason}).",
                        provider="gemini",
                        model=model,
                        retryable=False,
                        attempts=attempt,
                    )
                first = candidates[0]
                parts = (first.get("content") or {}).get("parts") or []
                if not parts or "text" not in parts[0] or not str(parts[0]["text"]).strip():
                    finish_reason = first.get("finishReason", "unknown")
                    raise LLMProviderError(
                        f"Gemini returned empty candidate content (finishReason={finish_reason}).",
                        provider="gemini",
                        model=model,
                        retryable=False,
                        attempts=attempt,
                    )
                return json.loads(parts[0]["text"])
            except LLMProviderError as exc:
                last_exc = exc
                if not exc.retryable or attempt >= total_attempts:
                    raise
            except httpx.TimeoutException as exc:
                last_exc = LLMProviderError(
                    "Gemini request timed out.",
                    provider="gemini",
                    model=model,
                    retryable=True,
                    attempts=attempt,
                )
                if attempt >= total_attempts:
                    raise last_exc from exc
            except (httpx.ConnectError, httpx.RemoteProtocolError) as exc:
                last_exc = LLMProviderError(
                    f"Gemini connection failed: {type(exc).__name__}",
                    provider="gemini",
                    model=model,
                    retryable=True,
                    attempts=attempt,
                )
                if attempt >= total_attempts:
                    raise last_exc from exc
            except json.JSONDecodeError as exc:
                raise LLMProviderError(
                    "Gemini returned malformed JSON output.",
                    provider="gemini",
                    model=model,
                    retryable=False,
                    attempts=attempt,
                ) from exc
            except Exception as exc:
                raise LLMProviderError(
                    f"Gemini call failed: {type(exc).__name__}",
                    provider="gemini",
                    model=model,
                    retryable=False,
                    attempts=attempt,
                ) from exc

            time.sleep(self._compute_backoff(attempt - 1, retry_after=retry_after))

        assert last_exc is not None
        raise last_exc

    def _call_gemini(
        self,
        api_key: str,
        system_prompt: str,
        user_prompt: str,
        timeout: float,
        *,
        agent_role: str | None = None,
    ) -> dict[str, Any]:
        primary_model = self.resolve_model_for_agent(agent_role)
        fallback_model = (getattr(self._settings, "gemini_fallback_model", None) or "").strip()
        try:
            return self._call_gemini_once(api_key, primary_model, system_prompt, user_prompt, timeout)
        except LLMProviderError as primary_exc:
            if (
                fallback_model
                and fallback_model != primary_model
                and (primary_exc.retryable or primary_exc.status_code == 404)
            ):
                try:
                    return self._call_gemini_once(
                        api_key, fallback_model, system_prompt, user_prompt, timeout, max_attempts=1
                    )
                except LLMProviderError:
                    raise primary_exc from None
            raise

    def _call_anthropic(
        self, api_key: str, system_prompt: str, user_prompt: str, timeout: float
    ) -> dict[str, Any]:
        try:
            resp = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                },
                json={
                    "model": "claude-3-5-haiku-latest",
                    "max_tokens": 1024,
                    "system": system_prompt,
                    "messages": [{"role": "user", "content": user_prompt}],
                },
                timeout=timeout,
            )
            self._handle_http_response(resp, "Anthropic")
            text = resp.json()["content"][0]["text"]
            return json.loads(text)
        except LLMProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise LLMProviderError("Anthropic request timed out.") from exc
        except json.JSONDecodeError as exc:
            raise LLMProviderError("Anthropic returned malformed JSON output.") from exc
        except Exception as exc:
            raise LLMProviderError(f"Anthropic call failed: {type(exc).__name__}") from exc


def build_llm_provider(settings: Settings, mode: str) -> LLMProvider:
    """Select the appropriate LLM provider for the requested execution mode."""
    if mode == "demo":
        return DemoDeterministicProvider()
    return LiveHttpLLMProvider(settings)
