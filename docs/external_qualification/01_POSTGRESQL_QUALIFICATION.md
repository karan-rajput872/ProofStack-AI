# Workstream B — PostgreSQL / Neon Qualification

**Status:** `POSTGRESQL BLOCKED` (`TEST_POSTGRES_URL` / `DATABASE_URL` unset in shell and `.env` missing)

## 1. Safe Remediation Completed
- **Safe Integration Test ([test_phase25_hardening.py](file:///c:/Users/KIIT/OneDrive/Documents/Antigarvity%20Projets/ProofStack-AI/backend/tests/test_phase25_hardening.py)):**
  - Removed `Base.metadata.create_all(bind=engine)` from `test_postgres_integration_when_configured`.
  - Implemented `_run_safe_postgres_roundtrip(db_url, expected_alembic_head="0007_phase51_platform")`:
    - Verifies `alembic_version` equals `0007_phase51_platform` without running migrations.
    - Inserts a unique `ResearchSession` (`pg-qual-<uuid>`), commits, and reads it back.
    - Deletes only the exact test record in a `finally` block, verifies `db.get(...) is None`, closes the session, and disposes the engine.
  - Added local unit test `test_safe_postgres_roundtrip_helper_verifies_alembic_and_cleans_up` (verified locally on SQLite: `PASSED`).
- **Qualification Runner ([qualify_postgres.py](file:///c:/Users/KIIT/OneDrive/Documents/Antigarvity%20Projets/ProofStack-AI/scripts/qualify_postgres.py)):**
  - Prefers `TEST_POSTGRES_URL` (or postgresql `DATABASE_URL`), never substitutes SQLite, never prints credentials, and never runs migrations automatically.
  - Verifies connectivity (`SELECT version()`), table count, and `alembic_version == 0007_phase51_platform`, then runs `test_postgres_integration_when_configured`.
  - Verified missing-credentials behavior: exited `2` (`BLOCKED`) and wrote valid JSON to `docs/external_qualification/postgres-qualification.json`.

## 2. Distinction Between Local & External Verification
| Check | Scope | Result |
|---|---|---|
| Local roundtrip & cleanup unit test | Isolated temp SQLite DB with `alembic_version` | **PASS** (`test_safe_postgres_roundtrip_helper_verifies_alembic_and_cleans_up`) |
| Runner missing-credentials gate | `scripts/qualify_postgres.py` with env unset | **PASS** (exit `2`, valid JSON written) |
| Real Neon connectivity & schema | Direct Neon PostgreSQL endpoint | **BLOCKED** (`TEST_POSTGRES_URL` unset) |
| Persistent Neon roundtrip & cleanup | `test_postgres_integration_when_configured` | **SKIPPED / BLOCKED** (`TEST_POSTGRES_URL` unset) |
