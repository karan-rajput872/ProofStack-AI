# ProofStack AI — Phase 2 Implementation Plan

**Created:** 2026-12-20
**Scope:** Phase 2A (Database & Sessions), Phase 2B (Genuine Irys Blackboard Integration), Phase 2C (Multi-Agent Execution Engine), Phase 2D (Document Ingestion & Evidence Pipeline), and Frontend Integration.

---

## 1. Baseline & Environment Inspection Summary

- **Git:** Workspace is not initialized as a Git repository. No destructive Git actions will be taken.
- **Database:** `psql` / `pg_isready` are not installed locally; no live PostgreSQL instance is currently running.
- **Environment:** `backend/.env` and `frontend/.env.local` are absent (no external LLM API keys configured).
- **Node.js & Python:** Node `v24.19.0` (`node.exe`, `npx.ps1`) and Python `3.12.15` (`backend/.venv`) are available.
- **Baseline Tests:** Backend Pytest (`7 passed`), Frontend TypeScript & Vitest baseline verified.
- **Next.js Warning Fix:** Added `outputFileTracingRoot: path.join(__dirname)` in `frontend/next.config.ts` so Next.js resolves the workspace root locally without modifying `<USER_PROFILE>\package-lock.json`.

---

## 2. Sequential Implementation Strategy

### Checkpoint 1 — Phase 2A: Database & Persistent Research Session Foundation
- **Dependencies:** Add `alembic>=1.14.0` to `backend/requirements.txt`.
- **Database Strategy:**
  - PostgreSQL-compatible SQLAlchemy 2.0 models (`ResearchSession`, `ResearchSource`, `ResearchExecution`, `AgentExecution`, `ExecutionEvent`, `EvidenceRecord`, `ResearchClaim`, `ClaimEvidenceLink`, `ContradictionRecord`, `ResearchGap`).
  - Default local development fallback to a local SQLite file (`sqlite:///./proofstack_dev.db`) when `DATABASE_URL` is unset, while supporting full PostgreSQL `postgresql+psycopg://...` URLs in production/integration environments.
  - Clearly distinguish SQLite-verified tests from PostgreSQL-verified tests in all documentation and status reports.
- **Ownership & Isolation:**
  - Clean `get_current_principal` FastAPI dependency returning an explicit `Principal(workspace_id=...)` in development mode (`DEV_DEFAULT_WORKSPACE_ID="dev-workspace"`) and test principals in Pytest overrides, never trusting arbitrary client-supplied `owner_id` fields in request bodies.
- **Migrations:** Single Alembic configuration (`backend/alembic.ini`, `backend/alembic/`) with initial schema migration and verified `upgrade` / `downgrade` paths.
- **APIs:** `POST/GET /api/v1/research-sessions`, `GET/PATCH /api/v1/research-sessions/{session_id}`, `POST /api/v1/research-sessions/{session_id}/archive`.

### Checkpoint 2 — Phase 2B: Genuine Irys Blackboard Integration
- **Real Integration Target:** `@iqidis/blackboard-mcp` (Node MCP server over stdio, from `dl1683/irys-stateful-swarms/packages/blackboard-mcp`) using the official Python `mcp` SDK (`mcp>=1.0.0`).
- **Verification Strategy:**
  - Build `@iqidis/blackboard-mcp` or invoke via `node` / `npx` stdio client in `IrysAdapter` (`backend/app/integrations/irys_adapter.py`).
  - Map application methods (`check_availability`, `initialize_blackboard`, `get_blackboard`, `write_entry`, `read_entries`, `search_entries`, `track_signal`, `retrieve_state`, `inspect_capabilities`) directly to the verified 14 MCP tools (`bb_create`, `bb_add_entries`, `bb_get_state`, `bb_search`, `bb_add_signal`, `bb_convergence`, `bb_synthesis`, `bb_list`, etc.).
  - Run **Tests A–H** (Initialization, Write, Read, Update, Separate Connection, Process Restart, Session Isolation, Failure Handling) against the real MCP server process, plus isolated demo/unit tests.
  - Explicitly document that `@iqidis/blackboard-mcp` persists state locally as `.blackboard/<bb_id>/state.json` (not blockchain/on-chain storage).

### Checkpoint 3 — Phase 2C: Multi-Agent Research Execution Engine
- **Agents:** Shared `BaseResearchAgent` interface with 6 specialized roles: `ResearchPlannerAgent`, `ResearchAnalystAgent`, `EvidenceAgent`, `ContradictionAgent`, `VerificationAgent`, `SynthesisAgent`.
- **LLM Provider Abstraction:** `LLMProvider` interface supporting `DemoDeterministicProvider` (zero API calls, clearly labeled) and `GeminiProvider` / `OpenAIProvider` / `AnthropicProvider` (via `httpx` or official SDKs when configured in `live` mode).
- **Orchestration:** `ResearchExecutionService` running bounded async background tasks with explicit state transitions, per-agent timeouts, bounded retries, failure isolation (`partially_completed` on partial failure), cancellation, and persisted `ExecutionEvent` records.
- **APIs:** `POST/GET /api/v1/research-sessions/{session_id}/executions`, `GET /api/v1/executions/{execution_id}`, `GET .../events`, `GET .../results`, `POST .../cancel`.

### Checkpoint 4 — Phase 2D: Document Ingestion & Evidence Intelligence Pipeline
- **Dependencies:** `pypdf>=5.0.0` (or `pdfplumber`) and `python-docx>=1.1.0` for PDF/DOCX extraction alongside stdlib `csv` and `txt`.
- **Storage Abstraction:** `StorageBackend` interface with `LocalStorageBackend` storing uploaded files outside public frontend directories using generated UUID storage keys and SHA-256 checksums.
- **Pipeline:** Upload validation (extension, MIME, size limit, filename sanitization, empty/corrupt checks) -> Storage -> Extraction (preserving page numbers for PDF, paragraphs/sections for DOCX, headers/rows for CSV, UTF-8 normalization for TXT) -> `EvidenceRecord` -> `ResearchClaim` + `ClaimEvidenceLink` -> `ContradictionRecord` (preserving temporal/scope context) & `ResearchGap`.
- **APIs:** `POST/GET /api/v1/research-sessions/{session_id}/sources`, `GET /api/v1/research-sessions/{session_id}/evidence`, `GET /api/v1/research-sessions/{session_id}/claims`.

### Checkpoint 5 — Frontend Integration & End-to-End Verification
- Integrate real backend APIs into `/dashboard`, `/research`, and session detail/history views with strict TypeScript types, clear `demo` vs `live` indicators, evidence/provenance inspector, contradiction/gap review, and Blackboard state viewer.
- Execute the full urban air pollution E2E acceptance scenario across browser/API and session reload.

---

## 3. Risks & Mitigations

- **No local PostgreSQL:** Mitigated by Alembic + SQLAlchemy supporting both PostgreSQL and local SQLite dev/test DBs, while reporting PostgreSQL verification status truthfully.
- **No external LLM API keys:** Mitigated by a deterministic `demo` mode provider that executes the full multi-agent + Blackboard + evidence pipeline without fabricating live AI claims.
- **`npx @iqidis/blackboard-mcp` network/startup latency:** Mitigated by inspecting/installing or running `@iqidis/blackboard-mcp` locally and testing real stdio MCP persistence.
