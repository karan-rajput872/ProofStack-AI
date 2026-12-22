# Phase 8I Playwright Browser Qualification — ProofStack AI
- **Tooling:** `@playwright/test@^1.51.1` + Chromium v1260 (`frontend/playwright.config.ts`, `frontend/e2e/proofstack.spec.ts`).
- **Command:** `npx playwright test --reporter=list` against live local FastAPI (`127.0.0.1:8000`) and live Next.js `16.5.3` production server (`localhost:3000`).
- **Result:** **1 passed (6.2s)**, exit code `0`.
- **Verified Journey:** Landing page → **Enter Demo** (`Guest: guest-...`) → Dashboard → Research Workspace → Create Session (`Playwright E2E Audit`) → Upload `samples/urban_air_pollution_brief.txt` → `Run Research` (6-agent execution) → `Evidence` & `Irys Blackboard` tabs → Knowledge Graph → `Run #1` (`/research-runs/<runId>`) → `Generate Report` → `Download` link → `Log out`.
