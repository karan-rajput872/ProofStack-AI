# Phase 5.1 Authentication Architecture — ProofStack AI

## 1. Strategy Selected: Project-Native HS256 Signed Sessions + Server-Issued Guest Workspaces
- **Why selected:** Zero external vendor lock-in, works offline and on free-tier Vercel + Render + Neon without extra SaaS accounts, supports both registered users (`scrypt` salted password hashing) and instant 1-click isolated hackathon guest workspaces (`POST /api/v1/auth/guest`), and supports server-side revocation via `auth_sessions`.
- **Token Security (`PyJWT`):**
  - Explicit `algorithms=["HS256"]` (prevents `alg=none` and RS256/HS256 confusion).
  - Enforces `iss` (`proofstack-ai`), `aud` (`proofstack-api`), `exp`, `iat`, `sub`, `jti`, and `workspace_id` claims.
  - Verifies `auth_sessions.revoked_at IS NULL` and `expires_at > now()` on every authenticated request.
  - Client-supplied `X-Test-Workspace-Id` is honored **only** when `APP_ENV=test` (never in `production` or `development`).
- **Cookie / Header Transport:** Supports `Authorization: Bearer <token>` and `HttpOnly`, `SameSite=Lax`, `Secure` (in production) session cookies.
