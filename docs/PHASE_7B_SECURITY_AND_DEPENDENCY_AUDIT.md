# Phase 7B Security & Dependency Audit — ProofStack AI
- **Auth & CSRF:** `HS256` allowlist, `iss`/`aud`/`exp`/`nbf`/`jti`, `auth_sessions` revocation, `scrypt` password hashing, `SameSite=None; Secure` cookies in `production` paired with Origin/Referer CSRF middleware (`403 csrf_origin_rejected`), and tab-scoped `sessionStorage` Bearer fallback.
- **Rate Limiting & SSRF:** DB-backed `RateLimitEvent` (`429 Retry-After`); SSRF `http`/`https` allowlist, IPv4/IPv6/redirect-loop/2 MB streaming cap (DNS rebinding TOCTOU documented).
- **npm audit:** 2 transitive advisories in `next` -> `postcss <=8.5.22` (no breaking upgrade applied in Phase 7).
- **Backend Dependencies:** `fastapi`, `uvicorn`, `sqlalchemy`, `alembic`, `psycopg[binary]`, `PyJWT==2.15.1`, `boto3==1.45.5`, `fpdf2==2.9.0`, `python-docx`, `pypdf`, `mcp`, `httpx`, `pytest`.
