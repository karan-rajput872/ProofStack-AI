# ProofStack AI — Phase Zero Baseline Audit

**Date:** 2026-12-25  
**Repository:** `karan-rajput872/ProofStack-AI` (`main` @ `ca9674c987d2aa06bc5cc55fa36652037d8cd010`)  
**Live Frontend:** `https://proofstack-ai-zeta.vercel.app/`  
**Live Backend:** `https://proofstack-ai-backend.onrender.com`  

---

## 1. Repository Architecture

- **Frontend (`frontend/`):** Next.js `16.5.3` (App Router, Turbopack), React `19.1.0`, TypeScript `5.8.3`, Tailwind CSS `4.1.8`, `@xyflow/react` `13.1.0`, `lucide-react`, Vitest `5.1.2`, Playwright `1.66.1`.
- **Backend (`backend/`):** FastAPI, Python `3.12.15`, SQLAlchemy `2.1.10`, Pydantic v2, Alembic `1.20.1` (`0010_phase_irys_composite_fk`), `psycopg` `3.3.10`, `boto3`, `PyJWT`, `httpx`.
- **Database:** Neon PostgreSQL (`0010_phase_irys_composite_fk`, operational in live `/api/v1/health/ready`).
- **Object Storage:** Supabase S3-compatible private bucket `proofstack-documents` (`ap-northeast-2`, operational in live `/api/v1/health/ready`).
- **AI / Agents:** 6-agent pipeline (`planner`, `analyst`, `evidence`, `contradiction`, `verification`, `synthesis`) with deterministic demo mode (`EXECUTION_MODE=demo`, `LLM_PROVIDER=none`) and Gemini live-provider adapter (`gemini-3.1-flash-lite` / `gemini-2.5-flash`).
- **Irys Provenance:** Node.js bridge (`backend/irys_bridge/`) + read-only/disabled locks (`IRYS_ENABLED=false`, `IRYS_ALLOW_MAINNET=false`, `IRYS_FUNDING_AUTHORIZED=false`, `IRYS_FUNDING_UNLOCK=false`). Verified historical Devnet tx `E5c1YAm9pShEPTzUaUqBkPz9V1mHjatKCdMPx3Nd9BSn`.

---

## 2. Frontend Route Inventory

| Route | Purpose | Classification |
| :--- | :--- | :--- |
| `/` | Product overview & entry CTAs | `PARTIALLY_IMPLEMENTED` (stale Phase 1 copy) |
| `/dashboard` | Workspace metrics, sessions, recent runs, system status | `PARTIALLY_IMPLEMENTED` (raw 401 before auth; no auth-change reload) |
| `/research` | Session creation, source upload, 6-agent execution, evidence/contradictions/blackboard/runs/reports | `BROKEN` (async `202 queued` execution is not polled; `<a>` report download lacks Bearer header; live mode selectable when unconfigured) |
| `/knowledge-graph` | Interactive `@xyflow/react` graph, node/edge details, filters, relationship review | `PARTIALLY_IMPLEMENTED` (raw 401 before auth; no auth-change reload) |
| `/research-runs/[runId]` | Run manifest, reproduction, report export, `IrysProvenancePanel` | `PARTIALLY_IMPLEMENTED` (`<a>` report download lacks Bearer header) |

---

## 3. Backend API Inventory (`/api/v1`)

- `health.py`: `GET /health`, `GET /health/ready`, `GET /system/status` — `COMPLETE_AND_VERIFIED`
- `auth.py`: `POST /auth/guest`, `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me` — `PARTIALLY_IMPLEMENTED` (`delete_cookie` missing `samesite`/`secure` in production)
- `research_sessions.py`: CRUD + archive + blackboard — `COMPLETE_AND_VERIFIED`
- `sources.py`: Upload/text ingestion + source verification — `COMPLETE_AND_VERIFIED`
- `executions.py`: `POST /research-sessions/{id}/executions` (`202`), list/get/events/results/cancel — `COMPLETE_AND_VERIFIED`
- `research_runs.py` & `reports.py`: Runs, manifest, compare, reproduce, report generate/list/download — `COMPLETE_AND_VERIFIED`
- `knowledge_graph.py`, `claim_intelligence.py`, `research_intelligence.py`: Sync, graph query, relationship candidates, claim assessments, topics/gaps/recommendations/timeline — `COMPLETE_AND_VERIFIED`
- `irys.py`: Status, funding, preview, records, upload, verify — `COMPLETE_AND_VERIFIED` (intentionally locked in production)

---

## 4. Known Production Limitations

1. Render Free cold starts (~30–60s after inactivity) and ephemeral disk (mitigated by Neon PostgreSQL + Supabase S3).
2. `EXECUTION_MODE=demo`, `LLM_PROVIDER=none` in production (deterministic research mode active).
3. `IRYS_ENABLED=false` in production (historical Devnet qualification preserved; live uploads disabled).
4. `TEST_POSTGRES_URL` is not set in local dev, so 2 PG-only pytest cases are skipped locally.
