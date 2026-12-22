# ProofStack AI â€” Phase 1 Verification Report

**Date:** 2026-12-20
**Environment:** Windows 11 PowerShell, Node.js `v24.19.0`, npm `11.17.0`, `uv 0.13.5`, Python `3.12.15` (via `uv`)

---

## 1. Backend Automated Tests (Pytest)

**Command:**
```powershell
Set-Location "<USER_PROFILE>\OneDrive\Documents\Antigarvity Projets\ProofStack-AI\backend"
.\.venv\Scripts\python.exe -m pytest -v
```

**Observed Output:**
```text
============================= test session starts =============================
platform win32 -- Python 3.12.15, pytest-8.4.2, pluggy-1.7.0 -- <PROJECT_ROOT>\backend\.venv\Scripts\python.exe
collected 7 items

tests/test_app.py::test_root_health_returns_ok PASSED                    [ 14%]
tests/test_app.py::test_api_v1_health_returns_ok PASSED                  [ 28%]
tests/test_app.py::test_system_status_distinguishes_configured_and_operational PASSED [ 42%]
tests/test_app.py::test_invalid_live_mode_without_llm_key_reports_config_issue PASSED [ 57%]
tests/test_app.py::test_invalid_cors_origin_raises_validation_error PASSED [ 71%]
tests/test_app.py::test_error_handling_uses_standard_envelope PASSED     [ 85%]
tests/test_app.py::test_cors_allows_configured_origin_and_blocks_others PASSED [100%]

======================== 7 passed, 1 warning in 8.31s =========================
```

**Status:** PASS (7/7 tests passed)

---

## 2. Frontend TypeScript Check

**Command:**
```powershell
Set-Location "<USER_PROFILE>\OneDrive\Documents\Antigarvity Projets\ProofStack-AI\frontend"
npm run typecheck
```

**Observed Output:** `tsc --noEmit` exited with code `0` and zero TypeScript errors.
**Status:** PASS

---

## 3. Frontend Automated Tests (Vitest)

**Command:**
```powershell
Set-Location "<USER_PROFILE>\OneDrive\Documents\Antigarvity Projets\ProofStack-AI\frontend"
npm test
```

**Observed Output:**
```text
 RUN  v3.2.7 <PROJECT_ROOT>/frontend

 âœ“ src/test/pages.test.tsx (4 tests) 382ms

 Test Files  1 passed (1)
      Tests  4 passed (4)
```

**Status:** PASS (4/4 tests passed)

---

## 4. Frontend Production Build (Next.js)

**Command:**
```powershell
Set-Location "<USER_PROFILE>\OneDrive\Documents\Antigarvity Projets\ProofStack-AI\frontend"
npm run build
```

**Observed Output:**
```text
   â–² Next.js 15.5.31

   Creating an optimized production build ...
 âœ“ Compiled successfully in 23.0s
   Linting and checking validity of types ...
   Collecting page data ...
   Generating static pages (6/6)
   Finalizing page optimization ...

Route (app)                                 Size  First Load JS
â”Œ â—‹ /                                      162 B         106 kB
â”œ â—‹ /_not-found                            995 B         104 kB
â”œ â—‹ /dashboard                           3.05 kB         109 kB
â”” â—‹ /research                             3.1 kB         106 kB
```

**Status:** PASS (Production build succeeded; note minor Next.js warning about an unrelated `<USER_PROFILE>\package-lock.json` outside the workspace).

---

## 5. Security & Hygiene Verification

- `.env` and `.env.local` are excluded in `.gitignore` and not created with real keys.
- `.env.example` files contain placeholders only.
- `CORS_ALLOWED_ORIGINS` rejects `*` and invalid URLs.
- API error responses use standardized envelopes without internal filesystem paths or tracebacks.
- `EXECUTION_MODE=demo` is clearly separated from `EXECUTION_MODE=live`.
