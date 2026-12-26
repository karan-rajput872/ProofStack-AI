# 10 — Final Qualification Report

| Area | Command | Exit Code | Result | Notes |
| :--- | :--- | :--- | :--- | :--- |
| Frontend ESLint | `cd frontend; npm run lint` | `0` | `PASS` | 0 errors, 0 warnings |
| Frontend TypeScript | `cd frontend; npm run typecheck` | `0` | `PASS` | 0 errors |
| Frontend Vitest | `cd frontend; npx vitest run` | `0` | `19 passed (19)` | `pages.test.tsx` (12) + `remediation.test.tsx` (7), `10.06s` |
| Frontend Build | `cd frontend; npm run build` | `0` | `PASS` | Next.js `16.5.3` Turbopack |
| Node Irys Bridge | `node --test backend\irys_bridge\test_bridge.mjs` | `0` | `9 passed (9)` | `6.50s` |
| Backend Pytest | `cd backend; .\.venv\Scripts\python.exe -m pytest -v` | `0` | `114 passed, 2 skipped` | `317.20s`, 1 warning (`StarletteDeprecationWarning`); 2 PG tests skipped (`TEST_POSTGRES_URL` unset) |
| Docker Build | Local check | `N/A` | `BLOCKED_DOCKER_NOT_INSTALLED` | Docker/Podman not installed locally; Render builds via `backend/Dockerfile` |
| Git Diff Check | `git diff --check` | `0` | `PASS` | 0 whitespace errors |
