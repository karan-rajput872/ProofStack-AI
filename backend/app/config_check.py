"""Phase 6C CLI configuration validator (never prints secret values).

Usage:
    python -m app.config_check
"""

from __future__ import annotations

import sys

from app.core.config import get_settings, is_real_secret


def main() -> int:
    settings = get_settings()
    valid, issues = settings.validate_runtime()

    print(f"app_env={settings.app_env}")
    print(f"execution_mode={settings.execution_mode}")
    print(f"storage_backend={settings.storage_backend}")
    print(f"irys_integration_mode={settings.irys_integration_mode}")
    print(f"database_url_configured={bool(settings.database_url and settings.database_url.strip())}")
    print(f"auth_secret_configured={is_real_secret(settings.auth_secret_key)}")
    print(f"llm_key_configured={settings.active_llm_key_configured()}")
    print(f"cors_origins_count={len(settings.cors_origins_list)}")

    if valid:
        print("CONFIG_CHECK=PASS")
        return 0

    print("CONFIG_CHECK=FAIL")
    for issue in issues:
        print(f"ISSUE: {issue}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
