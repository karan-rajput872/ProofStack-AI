# Phase 5 Database Readiness — ProofStack AI

## 1. Migration Inventory
- Current Alembic head: `0006_phase4_repro_reports` (migrating cleanly from `0001` through `0006`).
- All models use SQLAlchemy 2.0 `Mapped`/`mapped_column` with PostgreSQL-compatible `String`, `Integer`, `Float`, `Text`, `DateTime(timezone=True)`, and `JSON` types, plus `psycopg[binary]` installed.

## 2. Safe Production Migration Procedure (Neon PostgreSQL)
1. Use the **direct** (non-pooler) Neon connection string for `alembic upgrade head`, and the `-pooler` connection string for runtime `DATABASE_URL`.
2. Inspect target revision: `.\.venv\Scripts\alembic.exe current` and `.\.venv\Scripts\alembic.exe heads`.
3. Take a Neon branch/snapshot backup before upgrading.
4. Run `alembic upgrade head` only after explicit user approval.
5. Verify `GET /api/v1/health/ready` returns `200 OK` with `database.operational: true`.

## 3. Qualification Status
- SQLite upgrade/downgrade roundtrips (`0001`–`0006`) are verified.
- Real PostgreSQL execution remains **BLOCKED** locally (`TEST_POSTGRES_URL` unset; `psql`/`pg_isready` unavailable).
