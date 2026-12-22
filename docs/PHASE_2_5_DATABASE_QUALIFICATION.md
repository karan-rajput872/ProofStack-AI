# Phase 2.5A — Database & Persistence Qualification

- **Qualification Status:** `VERIFIED WITH LIMITATIONS`
- **Database Verified:** SQLite (`sqlite:///...` with `PRAGMA foreign_keys=ON` and Alembic `0001_initial_phase2` upgrade/downgrade/upgrade cycle).
- **PostgreSQL Status:** `BLOCKED` (externally unavailable — `psql`, `pg_isready`, and `docker` are not installed on this host). Opt-in test `test_postgres_integration_when_configured` is ready and skipped cleanly when `TEST_POSTGRES_URL` is unset.
- **Hardening Applied:** Added `dispose_all_engines()` in `backend/app/core/database.py` wired to FastAPI `lifespan` shutdown in `backend/app/main.py`.
- **Verified Behaviors:**
  - Transaction rollback (`test_transaction_rollback_leaves_clean_state`).
  - Foreign-key constraint enforcement (`test_foreign_key_constraint_enforced_for_sources`).
  - Cross-workspace isolation across all 11 read endpoints and 2 mutation endpoints (`test_full_cross_workspace_isolation_all_endpoints`).
