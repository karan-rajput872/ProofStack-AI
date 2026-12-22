# Phase 5.1 PostgreSQL Qualification — ProofStack AI
- **Engine & Pooling (`backend/app/core/database.py`):** PostgreSQL connections use `pool_size=5`, `max_overflow=10`, `pool_recycle=300`, `pool_pre_ping=True`, and `connect_timeout=5` (Neon serverless friendly).
- **Migrations (`0001`–`0007`):** All models use PostgreSQL-compatible SQLAlchemy 2.0 types (`String`, `Integer`, `Float`, `Boolean`, `Text`, `DateTime(timezone=True)`, `JSON`).
- **Qualification Status:** **BLOCKED locally** — `psql`, `pg_isready`, `docker`, and `TEST_POSTGRES_URL` are unavailable on this host; `test_postgres_integration_when_configured` remains skipped until a Neon/PostgreSQL URL is authorized.
