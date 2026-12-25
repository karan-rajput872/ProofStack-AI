"""Focused tests for client-side Neon TLS verification in scripts/deployment/_neon_probe.py."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[2]
DEPLOY_SCRIPTS_DIR = REPO_ROOT / "scripts" / "deployment"
if str(DEPLOY_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(DEPLOY_SCRIPTS_DIR))

import _neon_probe as probe  # noqa: E402


class _FakeScalarResult:
    def __init__(self, value):
        self._value = value

    def scalar_one(self):
        return self._value

    def scalars(self):
        return self

    def all(self):
        return list(self._value)

    def first(self):
        return self._value


class _FakeConnection:
    def __init__(self, *, ssl_in_use: object = True, include_pgconn: bool = True, pg_stat_ssl=(False, None)):
        pgconn = SimpleNamespace(ssl_in_use=ssl_in_use) if include_pgconn else SimpleNamespace()
        self.connection = SimpleNamespace(driver_connection=SimpleNamespace(pgconn=pgconn))
        self._pg_stat_ssl = pg_stat_ssl

    def execution_options(self, **_kwargs):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, stmt):
        sql = str(stmt)
        if "current_database()" in sql:
            return _FakeScalarResult("neondb")
        if "current_user" in sql:
            return _FakeScalarResult("neondb_owner")
        if "version()" in sql:
            return _FakeScalarResult("PostgreSQL 17.4")
        if "information_schema.tables" in sql:
            return _FakeScalarResult(["alembic_version", "research_sessions"])
        if "current_schema()" in sql:
            return _FakeScalarResult("public")
        if "pg_stat_ssl" in sql:
            return _FakeScalarResult(self._pg_stat_ssl)
        if "alembic_version" in sql:
            return _FakeScalarResult(["0007_phase51_platform"])
        raise AssertionError(f"Unexpected SQL: {sql}")


class _FakeEngine:
    def __init__(self, conn: _FakeConnection) -> None:
        self._conn = conn
        self.disposed = False

    def connect(self):
        return self._conn

    def dispose(self):
        self.disposed = True


def test_tls_active_with_require() -> None:
    engine = _FakeEngine(_FakeConnection(ssl_in_use=True, pg_stat_ssl=(False, None)))
    rc, payload = probe.run_preflight(
        "postgresql+psycopg://user:SuperSecretPass@ep-test.neon.tech/neondb?sslmode=require",
        engine_factory=lambda _url: engine,
    )
    assert rc == 0
    assert payload["classification"] == "NEON_CONNECTION_PASS_PROOFSTACK_SCHEMA_PRESENT"
    assert payload["configured_sslmode"] == "require"
    assert payload["client_tls_active"] is True
    assert payload["client_tls_verified"] is True
    assert payload["tls_status"] == "TLS_VERIFIED"
    assert payload["pg_stat_ssl"] == {"ssl_active": False, "ssl_version": None}
    assert engine.disposed is True


def test_tls_active_with_verify_full() -> None:
    engine = _FakeEngine(_FakeConnection(ssl_in_use=True, pg_stat_ssl=(True, "TLSv1.3")))
    rc, payload = probe.run_preflight(
        "postgresql+psycopg://user:SuperSecretPass@ep-test.neon.tech/neondb?sslmode=verify-full",
        engine_factory=lambda _url: engine,
    )
    assert rc == 0
    assert payload["configured_sslmode"] == "verify-full"
    assert payload["client_tls_active"] is True
    assert payload["client_tls_verified"] is True
    assert payload["tls_status"] == "TLS_VERIFIED"
    assert payload["pg_stat_ssl"] == {"ssl_active": True, "ssl_version": "TLSv1.3"}


def test_tls_inactive_blocks_preflight() -> None:
    engine = _FakeEngine(_FakeConnection(ssl_in_use=False))
    rc, payload = probe.run_preflight(
        "postgresql+psycopg://user:SuperSecretPass@ep-test.neon.tech/neondb?sslmode=require",
        engine_factory=lambda _url: engine,
    )
    assert rc == 2
    assert payload["classification"] == "NEON_CONNECTION_BLOCKED"
    assert payload["client_tls_active"] is False
    assert payload["client_tls_verified"] is False
    assert payload["tls_status"] == "TLS_INACTIVE"


def test_missing_or_weak_sslmode_blocks_before_connect() -> None:
    called = {"count": 0}

    def _never_connect(_url: str):
        called["count"] += 1
        raise AssertionError("Should not connect when sslmode is missing or weak")

    for url in (
        "postgresql+psycopg://user:SuperSecretPass@ep-test.neon.tech/neondb",
        "postgresql+psycopg://user:SuperSecretPass@ep-test.neon.tech/neondb?sslmode=prefer",
        "postgresql+psycopg://user:SuperSecretPass@ep-test.neon.tech/neondb?sslmode=disable",
    ):
        rc, payload = probe.run_preflight(url, engine_factory=_never_connect)
        assert rc == 2
        assert payload["classification"] == "NEON_CONNECTION_BLOCKED"
        assert payload["tls_status"] == "BLOCKED_SSLMODE_REQUIRED"
        assert payload["client_tls_verified"] is False
    assert called["count"] == 0


def test_unsupported_driver_inspection_reports_unknown_never_pass() -> None:
    engine = _FakeEngine(_FakeConnection(include_pgconn=False))
    rc, payload = probe.run_preflight(
        "postgresql+psycopg://user:SuperSecretPass@ep-test.neon.tech/neondb?sslmode=require",
        engine_factory=lambda _url: engine,
    )
    assert rc == 2
    assert payload["classification"] == "NEON_CONNECTION_BLOCKED"
    assert payload["client_tls_active"] is None
    assert payload["client_tls_verified"] is False
    assert payload["tls_status"] == "TLS_STATUS_UNKNOWN"


def test_secret_redaction_on_success_block_and_failure() -> None:
    secret = "UltraSecretNeonPass98765"
    url = f"postgresql+psycopg://neonuser:{secret}@ep-test.neon.tech/neondb?sslmode=require"

    def _failing_engine(_u: str):
        raise RuntimeError(f"Connection failed for {url}")

    rc, payload = probe.run_preflight(url, engine_factory=_failing_engine)
    assert rc == 1
    assert payload["classification"] == "NEON_CONNECTION_FAILED"
    dumped = json.dumps(payload)
    assert secret not in dumped
    assert "neonuser" not in dumped
    assert "[REDACTED_DATABASE_URL]" in dumped
