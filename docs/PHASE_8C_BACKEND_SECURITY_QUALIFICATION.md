# Phase 8C Backend Security Qualification — ProofStack AI
- Verified HS256 JWT allowlist, `iss`/`aud`/`exp`/`nbf`/`jti`, `auth_sessions` revocation, `scrypt` passwords, `SameSite=None; Secure` + Origin/Referer CSRF middleware (`403`), Guest A/B isolation (`404`), DB-backed rate limiting (`429 Retry-After`), and SSRF streaming/IPv6/redirect guards (DNS rebinding TOCTOU documented).
