# Phase 10B — Full-Suite Playwright E2E & UX Verification

**Date:** 2026-12-22
**Suite:** `@playwright/test` `1.66.1` (Chromium headless)
**Target:** Live local FastAPI (`127.0.0.1:8000`) + Next.js `16.5.3` (`localhost:3000`)

---

## 1. Root Cause Resolved

In Phase 9, `npx playwright test` only discovered 2 of 3 E2E files (`uploads-and-errors.spec.ts` and `workspace-isolation.spec.ts`), omitting `proofstack.spec.ts`. Inspection revealed `frontend/e2e/proofstack.spec.ts` carried the Windows OneDrive `ReparsePoint` file attribute (`Archive, ReparsePoint`), causing Node's directory traversal to skip it.

Recreating `frontend/e2e/proofstack.spec.ts` as a standard local file (`Archive`) restored full discovery (`Total: 3 tests in 3 files`).

Additionally, two selector races in `proofstack.spec.ts` were fixed:
1. Disambiguated the `"Research Workspace"` navbar link using `page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: "Research Workspace", exact: true })`.
2. Replaced `page.locator("select").first()` with `page.getByLabel("Select Research Session")` so Playwright waits for sessions to load instead of matching the `"Execution Mode"` `<select>`.

---

## 2. Full-Suite Execution Results

Command: `npx playwright test --reporter=list`
Result: **3 passed (15.7s)** — exit code `0`

1. `e2e/proofstack.spec.ts`: Full real-backend browser E2E (guest onboarding, dashboard, session creation, real `.txt` upload, 6-agent demo execution, Evidence & Irys Blackboard tabs, Knowledge Graph, Run #1 detail & report generation, logout) — **PASSED (11.9s)**
2. `e2e/uploads-and-errors.spec.ts`: Unsupported `.html` file rejection & nonexistent `/research-runs/nonexistent-run-id` error state — **PASSED (6.8s)**
3. `e2e/workspace-isolation.spec.ts`: Guest B cannot access Guest A's session via direct URL — **PASSED (6.9s)**
