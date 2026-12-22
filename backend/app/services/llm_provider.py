"""Provider-agnostic LLM abstraction for demo and live execution modes."""

from __future__ import annotations

import json
from typing import Any, Protocol

import httpx

from app.core.config import Settings


class LLMProviderError(RuntimeError):
    """Raised when a live LLM provider call fails or returns invalid output."""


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

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.provider_name = settings.llm_provider

    def complete_json(
        self, system_prompt: str, user_prompt: str, *, timeout_seconds: float = 30.0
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
                self._settings.gemini_api_key, system_prompt, user_prompt, timeout_seconds
            )
        if self.provider_name == "anthropic" and self._settings.anthropic_api_key:
            return self._call_anthropic(
                self._settings.anthropic_api_key, system_prompt, user_prompt, timeout_seconds
            )
        raise LLMProviderError(f"Unsupported or unconfigured LLM provider: {self.provider_name}")

    def _handle_http_response(self, resp: httpx.Response, provider: str) -> None:
        if resp.status_code in (401, 403):
            raise LLMProviderError(f"{provider} authentication failed (HTTP {resp.status_code}).")
        if resp.status_code == 429:
            raise LLMProviderError(f"{provider} rate limit exceeded (HTTP 429).")
        resp.raise_for_status()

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

    def _call_gemini(
        self, api_key: str, system_prompt: str, user_prompt: str, timeout: float
    ) -> dict[str, Any]:
        try:
            resp = httpx.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}",
                json={
                    "contents": [
                        {"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}
                    ],
                    "generationConfig": {
                        "responseMimeType": "application/json",
                        "temperature": 0.1,
                    },
                },
                timeout=timeout,
            )
            self._handle_http_response(resp, "Gemini")
            text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text)
        except LLMProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise LLMProviderError("Gemini request timed out.") from exc
        except json.JSONDecodeError as exc:
            raise LLMProviderError("Gemini returned malformed JSON output.") from exc
        except Exception as exc:
            raise LLMProviderError(f"Gemini call failed: {type(exc).__name__}") from exc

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
