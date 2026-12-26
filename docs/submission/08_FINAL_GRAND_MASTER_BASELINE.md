# 08 — Final Grand Master Baseline Audit

**Date:** 2026-12-26  
**Branch / HEAD:** `main` @ `095ad1cea4990d006c12274596120f2527c24cec` (matches `origin/main`, clean working tree)  
**Production Frontend:** `https://proofstack-ai-zeta.vercel.app/` (`HTTP 200` on `/`, `/dashboard`, `/research`, `/knowledge-graph`)  
**Production Backend:** `https://proofstack-ai-backend.onrender.com` (`HTTP 200` on `/api/v1/health/ready`)  

---

## 1. Component & Integration Baseline

- **Backend:** FastAPI, Python `3.12.15`, SQLAlchemy `2.1.10`, Alembic `1.20.1` (`0010_phase_irys_composite_fk`), PyJWT, `scrypt` passwords, `auth_sessions` revocation, sliding-window rate limiting, 6-agent orchestrator (`planner`, `analyst`, `evidence`, `contradiction`, `verification`, `synthesis`).
- **Frontend:** Next.js `16.5.3` (Turbopack), React `19.1.0`, TypeScript `5.8.3`, Tailwind CSS `4.1.8`, `@xyflow/react` `13.1.0`, Vitest `5.1.2`.
- **Database:** Neon PostgreSQL (`neondb`, `0010_phase_irys_composite_fk`, operational).
- **Storage:** Supabase S3-compatible private bucket `proofstack-documents` (`ap-northeast-2`, operational).
- **AI Mode:** `EXECUTION_MODE=demo`, `LLM_PROVIDER=none` in production (Gemini `gemini-3.1-flash-lite` / `gemini-2.5-flash` implemented and unit-tested locally).
- **Irys Status:** `IRYS_INTEGRATION_MODE=unconfigured`, `IRYS_ENABLED=false`, `IRYS_ALLOW_MAINNET=false`, `IRYS_FUNDING_AUTHORIZED=false`, `IRYS_FUNDING_UNLOCK=false`. Historical synthetic Devnet tx `E5c1YAm9pShEPTzUaUqBkPz9V1mHjatKCdMPx3Nd9BSn` verified.

---

## 2. Identified Gaps (Ranked by Severity)

| ID | Severity | Area | Finding | Planned Resolution |
| :--- | :--- | :--- | :--- | :--- |
| `G-01` | `P2_MEDIUM` | `frontend/src/app/layout.tsx` | Missing application footer with repository/licence/navigation links. | Add accessible footer to `RootLayout`. |
| `G-02` | `P2_MEDIUM` | `frontend/src/components/Navbar.tsx` | Sign In / Register dialog does not close on `Escape` key press. | Add `Escape` keydown listener when modal is open. |
| `G-03` | `P2_MEDIUM` | `frontend/src/test/remediation.test.tsx` | Async execution polling (`queued` → `completed`) and `90s` timeout + `"Check Execution Status"` retry lack dedicated Vitest tests. | Add Vitest specs covering polling and timeout retry. |
| `G-04` | `P1_HIGH` | External (`scripts/final_submission_verify.ps1`, demo/video/social) | Missing repeatable PowerShell verification script and final consolidated submission/demo/GTM docs (`10`–`17`). | Create `scripts/final_submission_verify.ps1` and `docs/submission/10`–`17`. |
| `G-05` | `P3_LOW` | `backend/tests/` | 2 PostgreSQL-specific tests skipped locally because `TEST_POSTGRES_URL` is unset. | Document explicitly as `BLOCKED` locally; never target prod `neondb`. |
