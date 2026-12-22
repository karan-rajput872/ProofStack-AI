# Workstream 15 — Security Audit & Threat Modelling

**Status:** `LOCALLY VERIFIED`

| Surface | Control | Verification Evidence |
|---|---|---|
| Authentication | HS256 JWT + scrypt + DB session revocation | `test_registration_login_me_and_logout_revocation`, `test_phase51_hardening.py` |
| Workspace Isolation | Mandatory `workspace_id` scoping (`404` on cross-tenant) | `test_full_cross_workspace_isolation_all_endpoints`, `workspace-isolation.spec.ts` |
| CSRF / CORS | Origin/Referer validation + strict CORS allowlist | `test_csrf_origin_validation_and_request_id_header`, `test_cors_allows_configured_origin_and_blocks_others` |
| SSRF | IPv6/loopback/private-IP/redirect/streaming caps | `test_ssrf_hardening_ipv6_control_chars_ports_loops_and_streaming_cap` |
| Upload Security | Size, extension, MIME, traversal sanitization | `test_upload_security_empty_unsupported_traversal_and_malformed_pdf` |
| Secret Redaction | Recursive redaction in manifests & logs | `test_recursive_secret_redaction_covers_all_sensitive_keys_and_values` |
| Prompt Injection | Untrusted document text isolated from instructions | `test_prompt_injection_in_upload_and_concurrent_reports` |
| Production Deps | `npm audit --omit=dev` | `0 vulnerabilities` (5 dev-only advisories in `vitest`/`jsdom` deferred) |
