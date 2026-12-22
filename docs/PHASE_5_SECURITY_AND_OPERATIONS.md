# Phase 5 Security & Operational Readiness — ProofStack AI

- **Authentication & Workspace Isolation:** `get_current_principal` rejects unauthenticated requests in `APP_ENV=production` with `HTTP 401` (requires plugging in a real JWT/session verifier before opening public multi-user `production` traffic; `APP_ENV=development` uses `DEV_WORKSPACE_ID` for single-tenant demo).
- **SSRF Guardrails:** `url_verification_service.py` enforces `http`/`https`, blocks private/loopback/link-local/IPv4-mapped IPv6/control-char/invalid-port URLs, validates redirects per hop (max 3 + loop detection), and streams responses with a 2 MB cap. DNS rebinding TOCTOU remains a documented caveat mitigated by an egress proxy in production.
- **Secrets & Logging:** `redact_secrets` scrubs nested secrets/Bearer tokens/DSNs from run snapshots; startup and error logs never emit stack traces, API keys, or full `DATABASE_URL` strings to public responses.
