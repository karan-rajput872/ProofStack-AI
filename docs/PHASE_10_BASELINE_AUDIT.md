# Phase 10A — Baseline Audit & Reproducibility

**Date:** 2026-12-22
**Milestone:** Phase 10 — Final Release Qualification, Real Infrastructure Integration, Security Validation & Production Readiness
**Baseline Verdict:** **REPRODUCED** (local SQLite + Demo/MCP; external infrastructure remains unavailable on this host)

---

## 1. Environment & Tooling Inventory

| Component / Check | Observed State | Notes |
|---|---|---|
| Git repository | Not initialized (`fatal: not a git repository`) | Verified via `git status --short --branch` |
| Python | `3.12.15` | `backend\.venv\Scripts\python.exe` |
| Node.js / npm | `v24.19.0` / `11.17.0` | Windows host |
| `uv` / `npx` | FOUND | `<USER_PROFILE>\.local\bin\uv.exe`, `C:\Program Files\nodejs\npx.ps1` |
| `docker` / `podman` | `NOT_FOUND` | Container build/runtime qualification blocked |
| `psql` | `NOT_FOUND` | Local PostgreSQL CLI unavailable |
| `TEST_POSTGRES_URL` / `DATABASE_URL` | `UNSET` | Real PostgreSQL qualification blocked |
| `OPENAI_API_KEY` / `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` | `UNSET` | Live LLM qualification blocked |
| `S3_BUCKET` / `AWS_ACCESS_KEY_ID` | `UNSET` | Real S3 object storage qualification blocked |

---

## 2. Backend Baseline Results

- `alembic current`: `0007_phase51_platform (head)`
- `alembic heads`: `0007_phase51_platform (head)`
- `python -m app.config_check`: `CONFIG_CHECK=PASS` (`app_env=development`, `execution_mode=demo`, `storage_backend=local`, `irys_integration_mode=unconfigured`)
- `pytest -v`: **64 passed, 1 skipped, 23 warnings** in `250.04s`
  - Skipped: `tests/test_phase25_hardening.py::test_postgres_integration_when_configured` (`TEST_POSTGRES_URL` not set)
  - Notable warning: `backend\app\api\v1\sources.py:41` (`HTTP_422_UNPROCESSABLE_ENTITY` deprecated in Starlette; should be `HTTP_422_UNPROCESSABLE_CONTENT`)

---

## 3. Frontend Baseline Results

- `npm audit --omit=dev`: `found 0 vulnerabilities` (exit code 0)
- `npm audit` (including devDependencies): `5 vulnerabilities (1 moderate, 2 high, 2 critical)` in `vitest`, `@vitest/mocker`, `tinypool`, `jsdom`, `parse5` (dev/test-only; fix requires breaking `vitest@5.1.2` / `jsdom@31.3.0`)
- `npm run typecheck`: `0` errors (exit code 0)
- `npm test` (Vitest): **10 passed** (`src/test/pages.test.tsx`, exit code 0)
- `npm run build` (Next.js `16.5.3` Turbopack): **Succeeded** (`6/6` routes: `/`, `/_not-found`, `/dashboard`, `/knowledge-graph`, `/research`, `/research-runs/[runId]`)
- `npx playwright --version`: `1.66.1`
- `npx playwright test --list`: Listed **only 2 tests in 2 files** (`uploads-and-errors.spec.ts`, `workspace-isolation.spec.ts`). `e2e/proofstack.spec.ts` was ignored because OneDrive marked it with `Archive, ReparsePoint` file attributes.

---

## 4. Phase 10 Baseline Remediation Targets

1. Clear the `ReparsePoint` attribute on `frontend/e2e/proofstack.spec.ts` and verify all 3 Playwright specs execute together in one full-suite invocation.
2. Eliminate the `HTTP_422_UNPROCESSABLE_ENTITY` deprecation warning in `backend/app/`.
3. Expand Phase 10 backend qualification tests (`test_phase10_qualification.py`) covering API payload contracts, report SHA-256 integrity, isolated SQLite backup/restore recovery drill, retry/idempotency, and local latency/concurrency measurements.
4. Keep external qualifications (`PostgreSQL`, `S3`, `Live LLM`, `Docker`, `Public Deployment`) honestly marked `BLOCKED` until credentials/infrastructure are provided.
