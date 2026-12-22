# Workstream A â€” Release Baseline Audit

**Date:** 2026-12-22
**Repository:** `<PROJECT_ROOT>` (no `.git` directory initialized)

| Component | Existing Implementation | Current Verification | Remaining Issue | Required Action | Classification |
|---|---|---|---|---|---|
| Backend API & Services | FastAPI + Python `3.12.15`, 6 agents | `70 passed, 1 skipped` (pytest) | PostgreSQL integration skipped | Run `scripts/qualify_postgres.py` with real `TEST_POSTGRES_URL` | `LOCALLY VERIFIED` |
| Database & Migrations | SQLAlchemy 2 + Alembic `0007_phase51_platform` | SQLite roundtrips pass | No live PostgreSQL run | Qualify on Neon/PostgreSQL | `BLOCKED` |
| Object Storage | `LocalStorageBackend` + `S3StorageBackend` (`boto3`) | Local & mocked S3 outage pass | `render.yaml` had wrong S3 var names (`S3_BUCKET`/`AWS_*` vs `S3_BUCKET_NAME`/`S3_*`) | Fixed `render.yaml`; run `scripts/qualify_object_storage.py` | `BLOCKED` |
| Live AI Providers | `llm_provider.py` (Gemini, OpenAI, Anthropic) + Demo | Demo + mocked HTTP error pass | No live API key configured | Run `scripts/qualify_live_ai.py` with real key | `BLOCKED` |
| Irys / Blackboard | `@iqidis/blackboard-mcp@0.1.3` + DB recovery | Local stdio MCP + DB recovery pass | No on-chain transaction support | Document local JSON vs DB recovery truthfully | `LOCALLY VERIFIED` |
| Frontend & E2E | Next.js `16.5.3`, React `19.3.1`, Vitest, Playwright `1.66.1` | `10` Vitest, `4` Playwright, `next build` pass | 5 dev-only npm advisories (`vitest`/`jsdom`) | Document accepted dev-only risk | `LOCALLY VERIFIED` |
| Container Runtime | `backend/Dockerfile`, `render.yaml` | Static inspection pass | `docker`/`podman` not installed | Run `scripts/qualify_docker.ps1` when Docker is installed | `BLOCKED` |
