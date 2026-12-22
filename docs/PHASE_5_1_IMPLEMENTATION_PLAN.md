# Phase 5.1 Implementation Plan — ProofStack AI

## 1. Baseline & Existing Gaps
- **Verified Baseline:** Backend `53 passed, 1 skipped` (`0006_phase4_repro_reports`), Frontend `tsc --noEmit` (0 errors), `vitest` (`9 passed`), `next build` (`7/7` static + `/research-runs/[runId]`).
- **Critical Gaps Addressed in Phase 5.1:**
  1. **5.1A/5.1B (Auth & Guest Isolation):** `get_current_principal` currently rejects all requests with `HTTP 401` in `production`. We will implement server-signed HS256 JWTs (`PyJWT`) with `UserAccount`, `AuthSession` (revocation + expiry), and server-issued isolated Guest workspaces (`POST /api/v1/auth/guest`, `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`).
  2. **5.1C (Rate Limiting):** Database-backed sliding-window rate limiter (`rate_limit_events`) protecting guest creation, auth, uploads, executions, reproductions, URL verification, and report generation (`HTTP 429` + `Retry-After`).
  3. **5.1D/5.1G (Persistent Object Storage):** `StorageBackend` protocol extended with `S3StorageBackend` (`boto3`, supporting Supabase Storage / R2 / S3) selected via `STORAGE_BACKEND=local|s3`, preserving `LocalStorageBackend` for local dev/testing.
  4. **5.1E (Persistent Blackboard):** `BlackboardStateRecord` (`blackboard_states`) in PostgreSQL/SQLite so `IrysAdapter` persists & recovers Blackboard entries/signals across container restarts even on ephemeral filesystems, while retaining `DemoBlackboardStore` and real `@iqidis/blackboard-mcp` stdio support.
  5. **5.1F (PostgreSQL Readiness):** Pool sizing (`pool_size`, `max_overflow`, `pool_recycle=300`) tuned for Neon serverless Postgres in `database.py`; Alembic migration `0007_phase51_auth_storage_bb`.
  6. **5.1H–5.1K (SSRF, Docker, LLM, Health/Logging):** `Dockerfile` pinned `@iqidis/blackboard-mcp` build-time install, connection-level DNS-pinned HTTPX transport option + documented TOCTOU boundary, structured request IDs, and secret-safe health checks.
  7. **5.1L (Frontend Demo & Auth Experience):** Auth/Guest entry bar, session restoration, logout, and clear Demo vs Live mode indicators.

## 2. External Blockers
- Local `docker` and `psql` are not installed on this Windows host; Docker build and real PostgreSQL execution remain externally gated unless available.
