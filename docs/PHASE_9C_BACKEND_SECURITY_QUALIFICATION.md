# Phase 9C Backend Security Qualification — ProofStack AI
- **Auth & Sessions:** HS256 JWT allowlist, `iss`/`aud`/`exp`/`nbf`/`jti`, `auth_sessions` revocation, `scrypt` passwords.
- **CSRF & CORS:** `SameSite=None; Secure` cookies in `production` + Origin/Referer CSRF middleware (`403 csrf_origin_rejected`); exact-origin CORS.
- **Upload Security (`test_upload_security_empty_unsupported_traversal_and_malformed_pdf`):** Rejects empty (`400`) and unsupported `.html` (`400`), sanitizes `../../etc/passwd.txt`, handles malformed PDFs without 500/stack traces.
- **Request Tracing:** `X-Request-ID` preserved when provided (`test_concurrent_guest_creation_and_request_id_propagation`).
- **SSRF:** Streaming 2 MB cap, IPv4/IPv6/redirect-loop guards (DNS rebinding TOCTOU documented).
