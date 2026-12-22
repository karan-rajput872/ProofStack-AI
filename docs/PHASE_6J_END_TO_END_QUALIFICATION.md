# Phase 6J End-to-End Qualification — ProofStack AI
Verified in `backend/tests/test_phase6_e2e_qualification.py`:
- **Scenario A (Guest E2E):** Guest A creates session, uploads `urban_air_pollution_brief.txt` and `urban_lez_conflict_study.txt`, executes 6-agent run, and generates/downloads Markdown report with SHA-256 verification.
- **Scenario B (Guest Isolation):** Guest B receives `404` on Guest A's session, run, and report download.
- **Scenario C & D (Restart Persistence):** Fresh `create_app` instance over the same DB & storage restores Guest A's session, manifest, and report download (`X-Content-SHA256` match).
- **Scenario E (Failure & CSRF):** Disallowed cookie `Origin` rejected (`403 csrf_origin_rejected`); rate limiting (`429 Retry-After`) and token revocation (`401`) verified.
