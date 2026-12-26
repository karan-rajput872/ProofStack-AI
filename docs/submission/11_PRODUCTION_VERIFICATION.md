# 11 — Production Verification

- **Published Commit:** `7c17e0dd1d30751ea0c0bfe0e5d52d344c005d14` (`main` == `origin/main`)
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
