# 11 — Production Verification

- **Frontend URL:** `https://proofstack-ai-zeta.vercel.app/`
  - `/` → `HTTP 200` (`PASS`)
  - `/dashboard` → `HTTP 200` (`PASS`)
  - `/research` → `HTTP 200` (`PASS`)
  - `/knowledge-graph` → `HTTP 200` (`PASS`)
- **Backend URL:** `https://proofstack-ai-backend.onrender.com`
  - `/api/v1/health/ready` → `HTTP 200` (`PASS`)
  - `execution_mode`: `demo`
  - `database`: `postgresql` (`operational: true`)
  - `storage`: `s3` (`proofstack-documents`, `operational: true`)
  - `llm_provider`: `none` (deterministic demo mode active)
  - `irys`: `unconfigured` (safety locks `false`)
- **Published Commit vs Local Updates:** Production currently runs `095ad1c`. Local Grand Master additions (`layout.tsx` footer, `Navbar.tsx` Escape-key modal close, 2 new Vitest tests, `scripts/final_submission_verify.ps1`, and `docs/submission/08`–`17`) await user approval to commit and push.
