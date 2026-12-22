# Workstream 4 — Real PostgreSQL / Neon Qualification

**Status:** `BLOCKED` (External PostgreSQL unavailable on host)

- **Local Qualification:** Alembic migrations `0001` through `0007_phase51_platform` verified on SQLite; `backend/alembic.ini` updated with `path_separator = os` eliminating Alembic deprecation warnings.
- **External Qualification (`BLOCKED`):** `psql` is not installed and `TEST_POSTGRES_URL` / `DATABASE_URL` are unset. `tests/test_phase25_hardening.py::test_postgres_integration_when_configured` is skipped cleanly.
- **Prerequisite to Unblock:** Set `TEST_POSTGRES_URL=postgresql+psycopg://...` against an approved Neon/PostgreSQL instance and re-run `pytest -v`.
