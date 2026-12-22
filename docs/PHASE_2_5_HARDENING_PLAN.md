# ProofStack AI — Phase 2.5 Hardening & Qualification Plan

**Date:** 2026-12-20
**Scope:** Checkpoints 2.5A through 2.5G — Qualification, Security Hardening, Reliability, and Live End-to-End Verification.

---

## 1. Baseline Status Observed
- **Environment:** Windows 11, Node `v24.19.0`, Python `3.12.15` (`uv`), no `psql`/`pg_isready`/`docker` installed, no `.env`/`.env.local` with external LLM API keys.
- **Backend Baseline:** `18 passed` (Phase 1 + 2A + 2B real `@iqidis/blackboard-mcp` + 2C/2D pipeline).
- **Frontend Baseline:** `tsc --noEmit` (0 errors), Vitest (`4 passed`), `next build` (`6/6` static pages).

---

## 2. Identified Hardening Targets & Risks

1. **Event-Loop Safety & Timeouts in `IrysAdapter` (`backend/app/integrations/irys_adapter.py`):**
   - `asyncio.run(...)` fails if invoked from an active event loop and lacks an explicit timeout guard.
   - **Fix:** Add `_run_coro()` with running-loop thread fallback and `asyncio.wait_for(..., timeout=mcp_timeout_seconds)` so hung MCP subprocesses cannot block indefinitely. Verify `list_tools()` discovery against the real `@iqidis/blackboard-mcp` server.
2. **Engine Lifecycle Cleanup (`backend/app/core/database.py` & `backend/app/main.py`):**
   - Cached SQLAlchemy engines in `_engine_cache` are not disposed on FastAPI shutdown.
   - **Fix:** Add `dispose_all_engines()` and a FastAPI `lifespan` handler to dispose engines cleanly on shutdown.
3. **Concurrent Duplicate Executions (`backend/app/services/execution_service.py`):**
   - Starting a second execution while one is `queued` or `running` on the same session can race.
   - **Fix:** Reject duplicate concurrent execution starts on the same session with `409 Conflict`.
4. **Memory-Safe Upload Reading & Failed-Upload Cleanup (`backend/app/api/v1/sources.py`, `backend/app/services/ingestion_service.py`):**
   - `await file.read()` reads unbounded bytes before size validation; failed extraction leaves an orphaned file in local storage.
   - **Fix:** Read at most `max_upload_size_bytes + 1` bytes, and delete the stored file if extraction fails (`ValueError`).
5. **LLM Error Granularity (`backend/app/services/llm_provider.py`):**
   - Distinguish HTTP `401`/`403` auth errors, `429` rate limits, timeouts, and malformed JSON responses cleanly without leaking API keys.
6. **Complete Cross-Workspace Isolation & Failure Testing:**
   - Verify isolation across *all* endpoints (sessions, sources, evidence, claims, contradictions, gaps, executions, events, results, blackboard).
7. **Live End-to-End Browser & Server Qualification (2.5G):**
   - Start real `uvicorn` backend + `next start` frontend, verify health, create session, upload sample documents, run execution, inspect Evidence/Conflicts/Blackboard tabs, refresh browser, and verify persistence.

---

## 3. Acceptance Criteria
- All Phase 2.5 qualification tests pass in `pytest`, `vitest`, `tsc --noEmit`, and `next build`.
- Real `@iqidis/blackboard-mcp` tool discovery (`list_tools`), persistence (`Tests A–H`), and timeout/crash handling verified.
- Live local server + browser E2E workflow verified and documented truthfully.
- PostgreSQL and live LLM limitations clearly documented as externally blocked.
