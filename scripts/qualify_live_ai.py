"""Live AI provider external qualification runner (Workstream D).

Checks GEMINI_API_KEY, OPENAI_API_KEY, or ANTHROPIC_API_KEY (in that priority order)
without printing keys or secrets. Never substitutes demo mode for a live pass.

Returns exit code:
  0 = PASS
  1 = FAIL
  2 = BLOCKED (credentials not configured)
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import time
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


_URL_QUERY_RE = re.compile(r"(https?://[^\s?]+)\?[^\s\"']+")
_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)
_KEY_PARAM_RE = re.compile(r"((?:api_key|key|token)=)[^\s&\"']+", re.IGNORECASE)


def sanitize_error_message(message: str, secrets: list[str | None]) -> str:
    """Strip any secret values, Bearer tokens, and URL query strings from error diagnostics."""
    cleaned = message
    for secret in secrets:
        if secret and secret.strip():
            cleaned = cleaned.replace(secret.strip(), "[REDACTED]")
    cleaned = _URL_QUERY_RE.sub(r"\1?[REDACTED]", cleaned)
    cleaned = _BEARER_RE.sub(r"\1[REDACTED]", cleaned)
    cleaned = _KEY_PARAM_RE.sub(r"\1[REDACTED]", cleaned)
    return cleaned[:300]


def run_live_ai_qualification(
    env: dict[str, str] | None = None,
    *,
    provider_factory: Callable[..., Any] | None = None,
) -> tuple[int, dict[str, Any]]:
    from app.core.config import Settings, is_real_secret
    from app.services.llm_provider import build_llm_provider

    source_env = env if env is not None else dict(os.environ)
    gemini = source_env.get("GEMINI_API_KEY")
    openai = source_env.get("OPENAI_API_KEY")
    anthropic = source_env.get("ANTHROPIC_API_KEY")

    provider_name = None
    if is_real_secret(gemini):
        provider_name = "gemini"
    elif is_real_secret(openai):
        provider_name = "openai"
    elif is_real_secret(anthropic):
        provider_name = "anthropic"

    if not provider_name:
        return 2, {
            "component": "live_ai",
            "status": "BLOCKED",
            "reason": "BLOCKED — LIVE AI PROVIDER CREDENTIALS NOT CONFIGURED (set GEMINI_API_KEY, OPENAI_API_KEY, or ANTHROPIC_API_KEY)",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    cfg_kwargs: dict[str, Any] = {
        "app_env": "development",
        "execution_mode": "live",
        "llm_provider": provider_name,
        "gemini_api_key": gemini,
        "openai_api_key": openai,
        "anthropic_api_key": anthropic,
    }
    if source_env.get("GEMINI_MODEL"):
        cfg_kwargs["gemini_model"] = source_env["GEMINI_MODEL"]
    cfg = Settings(**cfg_kwargs)
    factory = provider_factory or build_llm_provider

    system_prompt = 'You are a minimal health-check assistant. Reply strictly with JSON {"ok": true}.'
    user_prompt = "Confirm live provider connectivity."

    t0 = time.perf_counter()
    try:
        provider = factory(cfg, mode="live")
        if getattr(provider, "provider_name", "") == "demo_deterministic":
            raise RuntimeError("DemoDeterministicProvider cannot satisfy live qualification.")
        resp = provider.complete_json(system_prompt, user_prompt, timeout_seconds=45.0)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        attempts = int(getattr(provider, "last_attempts", 1) or 1)
        valid_ok = isinstance(resp, dict) and len(resp) > 0 and resp.get("ok") is True
        status = "PASS" if valid_ok else "FAIL"
        detail: dict[str, Any] = {
            "provider": provider_name,
            "attempts": attempts,
            "elapsed_ms": elapsed_ms,
            "response_received": isinstance(resp, dict) and len(resp) > 0,
            "ok_confirmed": valid_ok,
        }
        if provider_name == "gemini":
            detail["model"] = cfg.gemini_model
        if not valid_ok:
            detail["error"] = "InvalidOrIncompleteResponse: expected non-empty JSON dict with ok=true."
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        status = "FAIL"
        safe_msg = sanitize_error_message(str(exc), [gemini, openai, anthropic])
        detail = {
            "provider": provider_name,
            "attempts": int(getattr(exc, "attempts", 1) or 1),
            "elapsed_ms": elapsed_ms,
            "error_type": type(exc).__name__,
            "error": safe_msg or type(exc).__name__,
            "status_code": getattr(exc, "status_code", None),
            "error_status": getattr(exc, "error_status", None),
            "retryable": bool(getattr(exc, "retryable", False)),
        }
        if provider_name == "gemini":
            detail["model"] = cfg.gemini_model

    exit_code = 0 if status == "PASS" else 1
    result = {
        "component": "live_ai",
        "status": status,
        "test_type": "live_provider_connectivity",
        "external_vs_mocked": "external",
        "exit_code": exit_code,
        "detail": detail,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    return exit_code, result


def main() -> int:
    parser = argparse.ArgumentParser(description="Qualify a configured live AI provider.")
    parser.add_argument("--json-out", type=Path, default=None, help="Optional path for machine-readable JSON report.")
    args = parser.parse_args()

    rc, result = run_live_ai_qualification()
    if result["status"] == "BLOCKED":
        print(result["reason"])
    else:
        print(f"{result['status']} — Live AI qualification ({result['detail']['provider']})")

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
