# 01 — Security Review

- **Scope:** Full backend (`backend/app/`), frontend (`frontend/src/`), container (`backend/Dockerfile`), deployment (`render.yaml`, `frontend/vercel.json`), and repository files.
- **Authentication & Isolation:** HS256 JWTs + `HttpOnly; Secure; SameSite=None` cookies (and matching `delete_cookie` on logout), `scrypt` passwords, `auth_sessions` revocation, server-issued `guest-*` workspaces, and workspace ownership checks on all endpoints.
- **SSRF & Storage:** Private/loopback IP blocking, pinned-IP transport, `2 MB` streaming cap, private Supabase S3 bucket (`proofstack-documents`), and authenticated `downloadReport()` Blob fetch.
- **Secrets & Safety Locks:** Zero live secrets in tracked files; `.env` and `.env.local` gitignored; `IRYS_ENABLED=false`, `IRYS_ALLOW_MAINNET=false`, `IRYS_FUNDING_AUTHORIZED=false`, `IRYS_FUNDING_UNLOCK=false`.
- **Residual Risk:** `TEST_POSTGRES_URL` is unset locally, so 2 PG integration tests remain skipped in local pytest runs (Neon production schema is at `0010_phase_irys_composite_fk`).
