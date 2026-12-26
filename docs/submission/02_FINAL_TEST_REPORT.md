# 02 — Final Test Report

| Test Category | Result | Evidence | Remaining Limitation |
| :--- | :--- | :--- | :--- |
| Backend unit & integration tests | `PASS` | `114 passed, 2 skipped, 1 warning` (`303.82s`, exit `0`) | 2 PG tests skipped (`TEST_POSTGRES_URL` unset) |
| Frontend lint (`eslint .`) | `PASS` | `0` errors, `0` warnings (exit `0`) | None |
| Frontend typecheck (`tsc --noEmit`) | `PASS` | `0` errors (exit `0`) | None |
| Frontend Vitest (`npx vitest run`) | `PASS` | `17 passed` across `pages.test.tsx` (12) & `remediation.test.tsx` (5) | Timeout UI test verified by build/typecheck; network mocks used |
| Frontend production build | `PASS` | `next build` (`Next.js 16.5.3` Turbopack, exit `0`) | None |
| Irys Node bridge tests | `PASS` | `9/9 passed` (`node --test backend\irys_bridge\test_bridge.mjs`) | None |
| Live Neon database | `PASS` | Production `/api/v1/health/ready` reports `postgresql` operational | Local disposable PG not provisioned |
| Live Supabase storage | `PASS` | `s3-qualification.json` (`2026-12-25T09:01:12Z`, `CLEANUP_VERIFIED`) + live report download `200` | None |
| Production auth & 6-agent workflow | `PASS` | Live Render API smoke: `guest` `201` → `session` `201` → `6 agents completed` → `report` `201` → `download` `200` → `logout` `200` | Local Chrome DevTools subagent blocked (`DevToolsActivePort` closed) |
