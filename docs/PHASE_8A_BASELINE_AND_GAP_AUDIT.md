# Phase 8A Baseline & Gap Audit — ProofStack AI
- **Reproduced Baseline:** `app.config_check` PASS, backend `60 passed, 1 skipped`, `alembic current` = `0007_phase51_platform (head)`, frontend `tsc --noEmit` (0 errors), `vitest` (`10 passed`), `next build` succeeded.
- **Key Gaps Identified & Remediated in Phase 8:**
  1. `next@15.5.31` bundled `postcss@8.4.31` causing `npm audit --omit=dev` to fail (GHSA-qx2v-qp2m-jg93, GHSA-6g55-p6wh-862q, GHSA-fxqj-rqcc-2cmp, GHSA-r28c-9q8g-f849).
  2. Real Browser E2E was previously blocked (`DevToolsActivePort` ENOENT); `@playwright/test@^1.51.1` + Chromium v1260 now provide real headless browser E2E against live FastAPI + Next.js.
  3. `Navbar.tsx` hid `"Enter Demo"` when `auth_method === "dev_default"`; fixed so `"Enter Demo"` remains available until an isolated JWT session is active.
