# Phase 7F Auth & Workspace Security — ProofStack AI
- Missing, forged `X-Test-Workspace-Id`, `alg=none`, expired, and revoked tokens are rejected (`401`) in `APP_ENV=production` (`test_production_auth_rejects_missing_forged_expired_and_revoked_tokens`).
- Guest A/B isolation (`404` across sessions, runs, and report downloads) and `429 Retry-After` rate limiting verified (`test_guest_isolation_and_rate_limiting_in_production_mode`, `test_phase6_e2e_qualification.py`).
- `SameSite=None; Secure` HTTPS cookie + CSRF Origin validation (`403 csrf_origin_rejected`) verified.
