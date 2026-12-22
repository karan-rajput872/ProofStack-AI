"""Live AI provider external qualification runner (Workstream D).

Checks GEMINI_API_KEY, OPENAI_API_KEY, or ANTHROPIC_API_KEY without printing keys.
Never substitutes demo mode for a live provider pass. Returns exit code:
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
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def main() -> int:
    parser = argparse.ArgumentParser(description="Qualify a configured live AI provider.")
    parser.add_argument("--json-out", type=Path, default=None, help="Optional path for machine-readable JSON report.")
    args = parser.parse_args()

    from app.core.config import Settings, is_real_secret
    from app.services.llm_provider import build_llm_provider

    gemini = os.environ.get("GEMINI_API_KEY")
    openai = os.environ.get("OPENAI_API_KEY")
    anthropic = os.environ.get("ANTHROPIC_API_KEY")

    provider_name = None
    if is_real_secret(gemini):
        provider_name = "gemini"
    elif is_real_secret(openai):
        provider_name = "openai"
    elif is_real_secret(anthropic):
        provider_name = "anthropic"

    if not provider_name:
        result = {
            "component": "live_ai",
            "status": "BLOCKED",
            "reason": "BLOCKED — LIVE AI PROVIDER CREDENTIALS NOT CONFIGURED (set GEMINI_API_KEY, OPENAI_API_KEY, or ANTHROPIC_API_KEY)",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        print(result["reason"])
        if args.json_out:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(json.dumps(result, indent=2), encoding="utf-8")
        return 2

    cfg = Settings(
        app_env="development",
        execution_mode="live",
        llm_provider=provider_name,
        gemini_api_key=gemini,
        openai_api_key=openai,
        anthropic_api_key=anthropic,
    )
    try:
        provider = build_llm_provider(cfg)
        resp = provider.generate_structured(
            system_prompt="You are a minimal health-check assistant. Reply with JSON {\"ok\": true}.",
            user_prompt="Confirm connectivity.",
        )
        ok = bool(resp)
        status = "PASS" if ok else "FAIL"
        detail = {"provider": provider_name, "response_received": ok}
    except Exception as exc:
        status = "FAIL"
        detail = {"provider": provider_name, "error": type(exc).__name__}

    result = {
        "component": "live_ai",
        "status": status,
        "detail": detail,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    print(f"{status} — Live AI qualification ({provider_name})")
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
