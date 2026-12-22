# ProofStack AI

**From AI-generated answers to evidence-backed intelligence.**

Built for **IRYS Presents Prove & Build — Hack2Skill (Challenge 02: Open-Source Engineering & Building)**.

---

## 1. Overview & Problem Statement

ProofStack AI is an evidence-first autonomous research workspace that coordinates six specialised AI agents around a persistent shared **Blackboard** powered by the [Irys Stateful Swarms](https://github.com/dl1683/irys-stateful-swarms) (`@iqidis/blackboard-mcp`) architecture.

Current AI research workflows suffer from unsupported claims, fragmented context, lost agent state, undetected contradictions, and non-reproducible outputs. ProofStack AI solves this by connecting multi-agent execution, source provenance (SHA-256), contradiction detection, 10-dimension claim quality assessments, an interactive knowledge graph, reproducible `ResearchRun` manifests, and multi-format report exports (Markdown, PDF, DOCX).

---

## 2. System Architecture

```mermaid
flowchart LR
    U[Researcher / Guest] --> FE[Next.js 15 Frontend]
    FE -->|HTTPS + JWT / Cookie + CSRF| API[FastAPI Backend]
    API --> AUTH[HS256 Auth + Rate Limiter]
    API --> ORCH[6-Agent Orchestrator]
    ORCH --> IRYS[IrysAdapter: MCP stdio / DB-Backed Demo Store]
    API --> DB[(SQLite Dev / Neon PostgreSQL)]
    API --> ST[(Local / S3-Compatible Storage)]
    API --> KG[Knowledge Graph & Claim Intelligence]
    API --> REP[Report Generator: MD / PDF / DOCX]
```

### Core Capabilities Implemented (Phases 1–7)
- **Authentication & Guest Isolation:** HS256 JWTs (`PyJWT`), `scrypt` password hashing, `auth_sessions` revocation, server-issued isolated `guest-*` workspaces, and DB-backed sliding-window rate limiting (`HTTP 429`).
- **Six-Agent Research Engine:** `planner`, `analyst`, `evidence`, `contradiction`, `verification`, and `synthesis` agents with bounded retries and `partially_completed` failure isolation.
- **Irys Blackboard Integration:** Real stdio MCP client (`@iqidis/blackboard-mcp@0.1.3`) + isolated `DemoBlackboardStore` with `BlackboardStateRecord` DB recovery across container restarts. *(Local JSON and DB persistence are application-managed, not on-chain storage.)*
- **Document Ingestion & Source Verification:** PDF, DOCX, TXT, CSV extraction, SHA-256 provenance, SSRF-safe URL verification (`http`/`https`, IPv4/IPv6/redirect-loop/2 MB streaming guards), and source-family clustering.
- **Knowledge Graph & Claim Intelligence:** `kg_nodes`, `kg_edges`, `kg_relationship_candidates`, 10-dimension explainable `ClaimAssessment`s, normalized `Topic`s, research gaps, and recommendations.
- **Reproducibility & Reporting:** Immutable secret-redacted `ResearchRun` snapshots, `/manifest`, `/reproduce`, deterministic `/compare`, and 7 report types exported in Markdown, PDF (`fpdf2`), and DOCX (`python-docx`) with `X-Content-SHA256`.

---

## 3. Local Setup & Verification (Windows PowerShell)

### Backend
```powershell
cd backend
Copy-Item .env.example .env
uv venv --python 3.12 .venv
uv pip install --link-mode=copy --python .venv\Scripts\python.exe -r requirements.txt
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.config_check
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### Frontend
```powershell
cd frontend
Copy-Item .env.example .env.local
npm install
npm run typecheck
npm test
cmd /c "if exist .next rmdir /s /q .next"
npm run build
npm run dev
```

---

## 4. Deployment Architecture & Known Limitations
- **Target Free-Tier Stack:** Vercel Hobby (Frontend) + Render Free Docker Web Service (`render.yaml`, `backend/Dockerfile`) + Neon Free PostgreSQL + Supabase Storage S3.
- **Known Limitations:** Real PostgreSQL (`TEST_POSTGRES_URL` unset), `docker` CLI, live S3 bucket, live LLM API keys, and live Chrome DevTools (`DevToolsActivePort`) were unavailable on the local qualification host and remain documented external gates.
