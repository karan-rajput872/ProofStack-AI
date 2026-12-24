# ProofStack AI

**From AI-generated answers to evidence-backed intelligence.**

Built for **IRYS Presents Prove & Build — Hack2Skill (Challenge 02: Open-Source Engineering & Building)**.

---

## 1. Overview & Problem Statement

ProofStack AI is an evidence-first autonomous research workspace that coordinates six specialised AI agents around a persistent shared **Blackboard** powered by the [Irys Stateful Swarms](https://github.com/dl1683/irys-stateful-swarms) (`@iqidis/blackboard-mcp`) architecture, paired with verifiable provenance on the **Irys Datachain** (`@irys/upload` + `@irys/upload-ethereum`).

Current AI research workflows suffer from unsupported claims, fragmented context, lost agent state, undetected contradictions, and non-reproducible outputs. ProofStack AI solves this by connecting multi-agent execution, source provenance (SHA-256), contradiction detection, 10-dimension claim quality assessments, an interactive knowledge graph, reproducible `ResearchRun` manifests, multi-format report exports (Markdown, PDF, DOCX), and privacy-safe Irys Datachain provenance.

---

## 2. System Architecture

```mermaid
flowchart LR
    U[Researcher / Guest] --> FE[Next.js 16 Frontend]
    FE -->|HTTPS + JWT / Cookie + CSRF| API[FastAPI Backend]
    API --> AUTH[HS256 Auth + Rate Limiter]
    API --> ORCH[6-Agent Orchestrator]
    ORCH --> BB[IrysAdapter: MCP stdio / DB-Backed Demo Store]
    API --> DB[(SQLite Dev / Neon PostgreSQL)]
    API --> ST[(Local / Supabase S3 Storage)]
    API --> KG[Knowledge Graph & Claim Intelligence]
    API --> REP[Report Generator: MD / PDF / DOCX]
    API --> IRYS[IrysStorageService + Node SDK Bridge]
    IRYS -->|Sepolia L1 Fund / Devnet Upload| DEVNET[(Irys Devnet + Gateway)]
```

### Core Capabilities
- **Authentication & Guest Isolation:** HS256 JWTs (`PyJWT`), `scrypt` password hashing, `auth_sessions` revocation, server-issued isolated `guest-*` workspaces, and DB-backed sliding-window rate limiting (`HTTP 429`).
- **Six-Agent Research Engine:** `planner`, `analyst`, `evidence`, `contradiction`, `verification`, and `synthesis` agents with bounded retries and `partially_completed` failure isolation.
- **Irys Blackboard Integration:** Real stdio MCP client (`@iqidis/blackboard-mcp@0.1.3`) + isolated `DemoBlackboardStore` with `BlackboardStateRecord` DB recovery across restarts.
- **Irys Datachain Provenance & Funding Safety:** Privacy-preserving manifest v2.0, mandatory 64-hex `approved_content_hash` + `409` drift guard, timestamp-free SHA-256 idempotency, crash-safe pre-broadcast `tx_id` persistence (`irys_funding_state.json`), 20% gas safety margin, `IRYS_FUNDING_MAX_WEI` cap, Mainnet block (`IRYS_ALLOW_MAINNET=false`), and pinned-IP DNS-rebinding-safe gateway readback (`irys_sdk_adapter.py`).
- **Document Ingestion & Source Verification:** PDF, DOCX, TXT, CSV extraction, SHA-256 provenance, SSRF-safe URL verification (`http`/`https`, IPv4/IPv6/redirect-loop/2 MB streaming guards), and source-family clustering.
- **Knowledge Graph & Claim Intelligence:** `kg_nodes`, `kg_edges`, `kg_relationship_candidates`, 10-dimension explainable `ClaimAssessment`s, normalized `Topic`s, research gaps, and recommendations.
- **Reproducibility & Reporting:** Immutable secret-redacted `ResearchRun` snapshots, `/manifest`, `/reproduce`, deterministic `/compare`, and 7 report types exported in Markdown, PDF (`fpdf2`), and DOCX (`python-docx`) with `X-Content-SHA256`.

---

## 3. Local Setup, Preview & Verification (Windows PowerShell)

### Terminal 1 — Backend (`http://127.0.0.1:8000`)
```powershell
cd backend
Copy-Item .env.example .env
uv venv --python 3.12 .venv
uv pip install --link-mode=copy --python .venv\Scripts\python.exe -r requirements.txt
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.config_check
.\.venv\Scripts\uvicorn.exe app.main:app --port 8000
```
- **API Docs:** `http://127.0.0.1:8000/docs`
- **Health Check:** `http://127.0.0.1:8000/health`

### Terminal 2 — Frontend (`http://127.0.0.1:3000`)
```powershell
cd frontend
Copy-Item .env.example .env.local
npm install
npm run dev
```

### Automated Test & Qualification Commands
```powershell
# Node Irys bridge tests
node --test backend\irys_bridge\test_bridge.mjs

# Backend full test suite
cd backend; .\.venv\Scripts\python.exe -m pytest -v

# Frontend typecheck, unit tests, and production build
cd frontend; npm run typecheck; npx vitest run; npm run build

# Read-only Irys Devnet qualification checks
powershell -ExecutionPolicy Bypass -File scripts\qualify_irys_live.ps1 -PreflightOnly
powershell -ExecutionPolicy Bypass -File scripts\qualify_irys_live.ps1 -FundingCheck
powershell -ExecutionPolicy Bypass -File scripts\qualify_irys_live.ps1 -FundingDryRun
powershell -ExecutionPolicy Bypass -File scripts\qualify_irys_live.ps1 -InspectFundingState
powershell -ExecutionPolicy Bypass -File scripts\qualify_irys_live.ps1 -PrepareOnly
```

---

## 4. Demo Workflow
1. Open `http://127.0.0.1:3000` and continue as a Guest or register/login.
2. Create a research session and launch a 6-agent run from `/research`.
3. Inspect collected evidence, contradictions, verification scores, and synthesized report in `/research-runs/[runId]`.
4. Explore entity relationships in `/knowledge-graph`.
5. Inspect Irys manifest preparation, privacy classification, and Devnet funding readiness in the **Irys Provenance Panel** (no upload occurs without explicit authorization).

---

## 5. Known Limitations & Qualification Status
- **Irys Devnet Qualification (`VERIFIED`):** Sepolia Devnet funding (`0xe4b0cff06dd5b6fc7bea669651064cc138f02ad4813bff4dc2fb28c0b5bcd9dd`, `0x0dc9f084a8a4de8326689c61f39599b01c7591a2898f9d24170a6fd7b7aa1ddd`) and single synthetic Devnet upload (`E5c1YAm9pShEPTzUaUqBkPz9V1mHjatKCdMPx3Nd9BSn`, `164` bytes, SHA-256 `77cd1a232e13d3a32b40b5526c61d991d5111577456100181b753e587640d44d`) passed live gateway readback verification (`https://gateway.irys.xyz/E5c1YAm9pShEPTzUaUqBkPz9V1mHjatKCdMPx3Nd9BSn`). Devnet retains uploads for ~60 days; Mainnet remains blocked (`IRYS_ALLOW_MAINNET=false`) and execution locks remain disabled (`IRYS_ENABLED=false`, `IRYS_FUNDING_AUTHORIZED=false`, `IRYS_FUNDING_UNLOCK=false`).
- **Docker & Live PostgreSQL Suite (`BLOCKED_EXTERNAL`):** Local `psql`, `docker`, and `TEST_POSTGRES_URL` are unavailable on this host, so PostgreSQL `0010` integration tests (`test_postgres_irys_composite_fk_when_configured`, `test_postgres_integration_when_configured`) remain explicitly skipped unless a disposable `0010`-migrated test database is targeted.
