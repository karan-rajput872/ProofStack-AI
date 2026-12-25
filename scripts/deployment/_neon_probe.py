"""Read-only Neon PostgreSQL preflight and Alembic migration planner."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys
from typing import Any
from urllib.parse import parse_qs, urlparse

from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
EXPECTED_HEAD = "0010_phase_irys_composite_fk"
ALLOWED_SSLMODES = frozenset({"require", "verify-full"})
PROOFSTACK_CORE_TABLES = frozenset(
    {
        "research_sessions",
        "sources",
        "evidence_items",
        "knowledge_nodes",
        "irys_artifacts",
        "irys_transactions",
    }
)


def sanitize_error(exc: BaseException, raw_url: str | None = None) -> str:
    """Return an error string with credentials and connection URLs redacted."""
    msg = f"{type(exc).__name__}: {exc}"
    if raw_url:
        msg = msg.replace(raw_url, "[REDACTED_DATABASE_URL]")
    msg = re.sub(r"postgres(?:ql)?(?:\+\w+)?://[^\s\"']+", "[REDACTED_DATABASE_URL]", msg, flags=re.IGNORECASE)
    return msg


def _get_local_alembic_chain() -> tuple[list[str], list[str]]:
    cfg = AlembicConfig(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    script = ScriptDirectory.from_config(cfg)
    heads = list(script.get_heads())
    revs = [rev.revision for rev in script.walk_revisions(base="base", head="heads")]
    revs.reverse()
    return revs, heads


def extract_sslmode(database_url: str) -> str | None:
    """Extract sslmode query parameter from database URL without exposing credentials."""
    parsed = urlparse(database_url)
    values = parse_qs(parsed.query).get("sslmode")
    if not values:
        return None
    mode = values[-1].strip().lower()
    return mode or None


def inspect_client_tls(conn: Any, configured_sslmode: str | None) -> dict[str, Any]:
    """Inspect psycopg 3 pgconn.ssl_in_use on an active SQLAlchemy connection."""
    dbapi_conn = getattr(conn, "connection", None)
    driver_conn = getattr(dbapi_conn, "driver_connection", None) or dbapi_conn
    pgconn = getattr(driver_conn, "pgconn", None)
    raw_ssl = getattr(pgconn, "ssl_in_use", None) if pgconn is not None else None

    if not isinstance(raw_ssl, bool):
        return {
            "configured_sslmode": configured_sslmode,
            "client_tls_active": None,
            "client_tls_verified": False,
            "tls_status": "TLS_STATUS_UNKNOWN",
        }

    verified = bool(raw_ssl and configured_sslmode in ALLOWED_SSLMODES)
    return {
        "configured_sslmode": configured_sslmode,
        "client_tls_active": raw_ssl,
        "client_tls_verified": verified,
        "tls_status": "TLS_VERIFIED" if verified else "TLS_INACTIVE",
    }


def run_preflight(database_url: str | None = None, *, engine_factory: Any = None) -> tuple[int, dict[str, Any]]:
    """Run strictly read-only PostgreSQL inspection and classify schema + TLS state."""
    url = (database_url if database_url is not None else os.environ.get("DATABASE_URL", "")).strip()
    if not url:
        return 2, {
            "classification": "NEON_CONNECTION_BLOCKED",
            "reason": "DATABASE_URL is not provided.",
            "configured_sslmode": None,
            "client_tls_active": None,
            "client_tls_verified": False,
            "tls_status": "BLOCKED_MISSING_URL",
        }

    parsed = urlparse(url)
    if not parsed.scheme.lower().startswith("postgresql"):
        return 2, {
            "classification": "NEON_CONNECTION_BLOCKED",
            "reason": "DATABASE_URL must use a PostgreSQL scheme (postgresql:// or postgresql+psycopg://).",
            "configured_sslmode": None,
            "client_tls_active": None,
            "client_tls_verified": False,
            "tls_status": "BLOCKED_INVALID_SCHEME",
        }

    configured_sslmode = extract_sslmode(url)
    if configured_sslmode not in ALLOWED_SSLMODES:
        return 2, {
            "classification": "NEON_CONNECTION_BLOCKED",
            "reason": "Neon production preflight requires sslmode=require or sslmode=verify-full in DATABASE_URL.",
            "configured_sslmode": configured_sslmode,
            "client_tls_active": None,
            "client_tls_verified": False,
            "tls_status": "BLOCKED_SSLMODE_REQUIRED",
        }

    engine = None
    try:
        if engine_factory is not None:
            engine = engine_factory(url)
        else:
            engine = create_engine(
                url,
                poolclass=NullPool,
                connect_args={"connect_timeout": 10},
            )
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            client_tls = inspect_client_tls(conn, configured_sslmode)
            current_db = conn.execute(text("SELECT current_database()")).scalar_one()
            current_user = conn.execute(text("SELECT current_user")).scalar_one()
            server_version = conn.execute(text("SELECT version()")).scalar_one()
            current_schema = conn.execute(text("SELECT current_schema()")).scalar_one()
            table_rows = conn.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = current_schema() AND table_type = 'BASE TABLE' "
                    "ORDER BY table_name"
                )
            ).scalars().all()
            tables = [str(t) for t in table_rows]

            pg_stat_ssl: dict[str, Any] = {"ssl_active": None, "ssl_version": None}
            try:
                ssl_row = conn.execute(
                    text("SELECT ssl, version FROM pg_stat_ssl WHERE pid = pg_backend_pid()")
                ).first()
                if ssl_row is not None:
                    pg_stat_ssl = {"ssl_active": bool(ssl_row[0]), "ssl_version": ssl_row[1]}
            except Exception:
                pg_stat_ssl = {"ssl_active": "unknown", "ssl_version": None}

            alembic_exists = "alembic_version" in tables
            alembic_revisions: list[str] = []
            if alembic_exists:
                rev_rows = conn.execute(text("SELECT version_num FROM alembic_version")).scalars().all()
                alembic_revisions = [str(r) for r in rev_rows]

        app_tables = [t for t in tables if t != "alembic_version"]
        proofstack_matches = sorted(PROOFSTACK_CORE_TABLES.intersection(app_tables))

        if not client_tls["client_tls_verified"]:
            return 2, {
                "classification": "NEON_CONNECTION_BLOCKED",
                "reason": (
                    "Client-side TLS could not be verified on the active connection "
                    f"(tls_status={client_tls['tls_status']})."
                ),
                "dialect": "postgresql",
                "database": str(current_db),
                "user": str(current_user),
                "schema": str(current_schema),
                "server_version": str(server_version),
                "configured_sslmode": client_tls["configured_sslmode"],
                "client_tls_active": client_tls["client_tls_active"],
                "client_tls_verified": client_tls["client_tls_verified"],
                "tls_status": client_tls["tls_status"],
                "pg_stat_ssl": pg_stat_ssl,
                "alembic_version_table_exists": alembic_exists,
                "alembic_revisions": alembic_revisions,
                "application_table_count": len(app_tables),
                "application_tables": app_tables,
                "proofstack_core_tables_present": proofstack_matches,
            }

        if not tables:
            classification = "NEON_CONNECTION_PASS_EMPTY_OR_UNINITIALIZED"
            uncertainty_note = (
                f"No BASE TABLE objects were found in schema '{current_schema}'; "
                "other schemas, views, or extensions were not enumerated."
            )
        elif proofstack_matches or alembic_exists:
            classification = "NEON_CONNECTION_PASS_PROOFSTACK_SCHEMA_PRESENT"
            uncertainty_note = None
        else:
            classification = "NEON_CONNECTION_PASS_EXISTING_SCHEMA"
            uncertainty_note = None

        return 0, {
            "classification": classification,
            "dialect": "postgresql",
            "database": str(current_db),
            "user": str(current_user),
            "schema": str(current_schema),
            "server_version": str(server_version),
            "configured_sslmode": client_tls["configured_sslmode"],
            "client_tls_active": client_tls["client_tls_active"],
            "client_tls_verified": client_tls["client_tls_verified"],
            "tls_status": client_tls["tls_status"],
            "pg_stat_ssl": pg_stat_ssl,
            "alembic_version_table_exists": alembic_exists,
            "alembic_revisions": alembic_revisions,
            "application_table_count": len(app_tables),
            "application_tables": app_tables,
            "proofstack_core_tables_present": proofstack_matches,
            "uncertainty_note": uncertainty_note,
        }
    except Exception as exc:
        return 1, {
            "classification": "NEON_CONNECTION_FAILED",
            "configured_sslmode": configured_sslmode,
            "client_tls_active": None,
            "client_tls_verified": False,
            "tls_status": "CONNECTION_FAILED",
            "error": sanitize_error(exc, url),
        }
    finally:
        if engine is not None:
            engine.dispose()


def run_migration_plan(database_url: str | None = None) -> tuple[int, dict[str, Any]]:
    """Plan Alembic migration safely without modifying database state."""
    rc, preflight = run_preflight(database_url)
    if rc != 0:
        return rc, {
            "status": "STOPPED",
            "preflight": preflight,
            "proposed_command": None,
        }

    if preflight.get("dialect") != "postgresql":
        return 1, {
            "status": "STOPPED",
            "reason": "Target database is not PostgreSQL.",
            "preflight": preflight,
            "proposed_command": None,
        }

    local_chain, local_heads = _get_local_alembic_chain()
    if local_heads != [EXPECTED_HEAD]:
        return 1, {
            "status": "STOPPED",
            "reason": f"Local Alembic head mismatch: expected [{EXPECTED_HEAD}], got {local_heads}.",
            "preflight": preflight,
            "proposed_command": None,
        }

    revs = preflight["alembic_revisions"]
    alembic_exists = preflight["alembic_version_table_exists"]
    app_tables = preflight["application_tables"]

    if alembic_exists and len(revs) != 1:
        return 1, {
            "status": "STOPPED",
            "reason": f"alembic_version must contain exactly 1 revision row; found {len(revs)} ({revs}).",
            "preflight": preflight,
            "proposed_command": None,
        }

    if not alembic_exists and len(app_tables) > 0:
        return 1, {
            "status": "STOPPED",
            "reason": (
                "Existing application tables found without an alembic_version table; "
                "refusing automatic migration or stamping."
            ),
            "preflight": preflight,
            "proposed_command": None,
        }

    current_rev = revs[0] if revs else None
    if current_rev is not None and current_rev not in local_chain:
        return 1, {
            "status": "STOPPED",
            "reason": (
                f"Database revision '{current_rev}' is unknown or ahead of local Alembic chain "
                f"(head: '{EXPECTED_HEAD}')."
            ),
            "preflight": preflight,
            "proposed_command": None,
        }

    if current_rev == EXPECTED_HEAD:
        pending_revisions: list[str] = []
        plan_status = "UP_TO_DATE"
    elif current_rev is None:
        pending_revisions = list(local_chain)
        plan_status = "MIGRATIONS_PENDING"
    else:
        idx = local_chain.index(current_rev)
        pending_revisions = local_chain[idx + 1 :]
        plan_status = "MIGRATIONS_PENDING" if pending_revisions else "UP_TO_DATE"

    return 0, {
        "status": plan_status,
        "database": preflight["database"],
        "schema": preflight["schema"],
        "current_revision": current_rev,
        "expected_head": EXPECTED_HEAD,
        "local_chain": local_chain,
        "pending_revisions": pending_revisions,
        "proposed_command": (
            ".\\scripts\\deployment\\03_neon_apply_migrations.ps1 -AuthorizeProductionMigration"
            if pending_revisions
            else None
        ),
        "preflight": preflight,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only Neon PostgreSQL preflight and migration planner.")
    parser.add_argument("--mode", choices=("preflight", "plan"), required=True)
    args = parser.parse_args(argv)

    if args.mode == "preflight":
        rc, payload = run_preflight()
    else:
        rc, payload = run_migration_plan()

    print(json.dumps(payload, indent=2))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
