# Workstream 17 — Release Checklist

- [x] `app.config_check` passes locally (`CONFIG_CHECK=PASS`)
- [x] Alembic head at `0007_phase51_platform`
- [x] Backend pytest suite passes post-final-edit
- [x] Frontend `npm audit --omit=dev` reports 0 vulnerabilities
- [x] TypeScript `tsc --noEmit` reports 0 errors
- [x] Vitest unit suite passes (`10 passed`)
- [x] Next.js production build succeeds (`6/6` routes)
- [x] All 3 Playwright E2E specs pass together against live local servers
- [ ] External PostgreSQL / Neon qualification (`BLOCKED` — `TEST_POSTGRES_URL` unset)
- [ ] External S3 / Supabase qualification (`BLOCKED` — S3 env vars unset)
- [ ] Live LLM qualification (`BLOCKED` — API keys unset)
- [ ] Docker image build & runtime (`BLOCKED` — `docker` CLI missing)
- [ ] Public deployment (`BLOCKED` — awaiting explicit user approval)
