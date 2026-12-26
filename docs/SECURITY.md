# ProofStack AI — Security Overview

- **Authentication & Isolation:** HS256 JWT tokens (`PyJWT`), `scrypt` password hashing, `auth_sessions` revocation table, server-issued `guest-*` workspaces, and mandatory backend `workspace_id` ownership checks on all resources.
- **Cross-Origin & Cookie Security:** Production cookies use `HttpOnly; Secure; SameSite=None` (matching `delete_cookie` on logout), `CORS_ALLOWED_ORIGINS` forbids `*` and `localhost` in production, and CSRF middleware checks `Origin`/`Referer` on cookie-authenticated mutations.
- **SSRF & Storage Hardening:** URL verification blocks private/loopback IPv4/IPv6 ranges, pins resolved IPs, caps response size (`2 MB`), and uses private S3 storage (`proofstack-documents`) with `_safe_key()` traversal guards.
- **Secret Handling:** `.env` and `.env.local` are gitignored; `redact_secrets()` and bridge stderr sanitizers scrub credentials before persistence or JSON output.
