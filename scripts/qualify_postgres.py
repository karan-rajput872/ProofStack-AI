"""PostgreSQL / Neon external qualification runner (Workstream B).

Prefers TEST_POSTGRES_URL (or postgresql DATABASE_URL) without printing credentials.
Never silently substitutes SQLite and never runs migrations or schema creation.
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
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
EXPECTED_ALEMBIC_HEAD = "0007_phase51_platform"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def main() -> int:
    parser = argparse.ArgumentParser(description="Qualify real PostgreSQL / Neon connectivity and migrated schema.")
    parser.add_argument("--json-out", type=Path, default=None, help="Optional path for machine-readable JSON report.")
    args = parser.parse_args()

    pg_url = os.environ.get("TEST_POSTGRES_URL") or os.environ.get("DATABASE_URL")
    if not pg_url or not pg_url.strip().startswith("postgresql"):
        result = {
            "component": "postgresql",
            "status": "BLOCKED",
            "reason": "BLOCKED — POSTGRESQL CREDENTIALS NOT CONFIGURED (set TEST_POSTGRES_URL or postgresql DATABASE_URL)",
            "expected_alembic_head": EXPECTED_ALEMBIC_HEAD,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        print(result["reason"])
        if args.json_out:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(json.dumps(result, indent=2), encoding="utf-8")
        return 2

    from sqlalchemy import inspect, text
    from app.core.database import build_engine

    checks: dict[str, object] = {}
    engine = build_engine(pg_url)
    try:
        with engine.connect() as conn:
            ver = conn.execute(text("SELECT version()")).scalar()
            checks["connectivity"] = "PASS"
            checks["server_version"] = str(ver).split(",")[0] if ver else "unknown"
            inspector = inspect(conn)
            tables = inspector.get_table_names()
            checks["table_count"] = len(tables)
            alembic_ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()
            checks["alembic_head"] = str(alembic_ver) if alembic_ver else None
            if alembic_ver != EXPECTED_ALEMBIC_HEAD:
                raise RuntimeError(f"Alembic head mismatch: expected {EXPECTED_ALEMBIC_HEAD}, found {alembic_ver}")
            checks["alembic_head_match"] = "PASS"
    except Exception as exc:
        result = {
            "component": "postgresql",
            "status": "FAIL",
            "error": type(exc).__name__,
            "checks": checks,
            "expected_alembic_head": EXPECTED_ALEMBIC_HEAD,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        print(f"FAIL — PostgreSQL preflight check failed: {type(exc).__name__}")
        if args.json_out:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(json.dumps(result, indent=2), encoding="utf-8")
        return 1
    finally:
        engine.dispose()

    # Execute only the safe PostgreSQL integration test (no migrations, no create_all)
    env = os.environ.copy()
    env["TEST_POSTGRES_URL"] = pg_url
    py = str(BACKEND_DIR / ".venv" / "Scripts" / "python.exe")
    proc = subprocess.run(
        [
            py,
            "-m",
            "pytest",
            "tests/test_phase25_hardening.py",
            "-k",
            "test_postgres_integration_when_configured",
            "-v",
        ],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
    )
    status = "PASS" if proc.returncode == 0 else "FAIL"
    checks["integration_test"] = status
    result = {
        "component": "postgresql",
        "status": status,
        "expected_alembic_head": EXPECTED_ALEMBIC_HEAD,
        "checks": checks,
        "pytest_returncode": proc.returncode,
        "pytest_output_tail": proc.stdout.strip().splitlines()[-10:] if proc.stdout else [],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    print(f"{status} — PostgreSQL qualification (pytest rc={proc.returncode}, tables={checks.get('table_count')}, head={checks.get('alembic_head')})")
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
