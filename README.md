# ProofStack AI

**From AI-generated answers to evidence-backed intelligence.**

Built for **IRYS Presents Prove & Build — Hack2Skill (Challenge 02: Build & Contribute)**.

- **Live Frontend:** https://proofstack-ai-zeta.vercel.app/
- **Backend Readiness:** https://proofstack-ai-backend.onrender.com/api/v1/health/ready
- **Repository:** https://github.com/karan-rajput872/ProofStack-AI
- **Licence:** [MIT](LICENSE)

---

## 1. Overview & Problem Statement

ProofStack AI transforms AI-assisted research into an evidence-first, traceable, and reproducible process. Standard AI chat tools produce confident prose without persistent provenance, contradiction tracking, or reproducible run manifests. ProofStack AI coordinates six specialized agents around a structured Blackboard, links claims to source excerpts, surfaces conflicting evidence instead of hiding it, builds a navigable Knowledge Graph, and exports verifiable Markdown, PDF, and DOCX reports.

---

## 2. Core Features

- **Six-Agent Research Orchestration:** `planner`, `analyst`, `evidence`, `contradiction`, `verification`, and `synthesis` agents with persisted execution events, retries, and `partially_completed` failure isolation.
- **Evidence & Source Provenance:** PDF, DOCX, TXT, and CSV ingestion with SHA-256 checksums, SSRF-safe URL verification, and source-to-claim traceability.
- **Contradiction & Gap Detection:** Distinguishes supporting, conflicting, and insufficient-evidence claims without fabricating consensus.
- **Interactive Knowledge Graph:** `@xyflow/react` graph over persisted `kg_nodes`, `kg_edges`, and human-reviewable `kg_relationship_candidates`.
- **Reproducible Runs & Multi-Format Reports:** Immutable `ResearchRun` snapshots (`/manifest`, `/reproduce`, `/compare`) and 7 report types exported as Markdown, PDF (`fpdf2`), and DOCX (`python-docx`) with `X-Content-SHA256`.
- **Authentication & Workspace Isolation:** HS256 JWT / `HttpOnly` cookie auth (`scrypt` passwords, `auth_sessions` revocation), isolated `guest-*` demo workspaces, CSRF origin checks, and sliding-window rate limiting.
- **Persistent Cloud Storage & Database:** Neon PostgreSQL (`alembic` head `0010_phase_irys_composite_fk`) and private Supabase S3-compatible storage (`proofstack-documents`, `ap-northeast-2`).
- **Irys Datachain Provenance (Optional / Devnet Qualified):** Privacy-preserving manifest v2.0, Node SDK bridge (`@irys/upload@0.0.15` + `@irys/upload-ethereum@0.0.16`), and pinned-IP DNS-rebinding-safe gateway verification (locked `false` in production).

---

## 3. Architecture & Agent Workflow

```mermaid
flowchart LR
    U[Researcher / Guest] --> FE[Next.js 16 Frontend on Vercel]
    FE -->|HTTPS + Bearer / Cookie + CSRF| API[FastAPI Backend on Render]
    API --> AUTH[HS256 Auth + Rate Limiter]
    API --> ORCH[6-Agent Orchestrator]
    ORCH --> BB[IrysAdapter: MCP stdio / DB Demo Store]
    API --> DB[(Neon PostgreSQL)]
    API --> ST[(Supabase S3 Private Bucket)]
    API --> KG[Knowledge Graph & Claim Intelligence]
    API --> REP[Report Generator: MD / PDF / DOCX]
    API --> IRYS[IrysStorageService + Node SDK Bridge]
    IRYS -->|Devnet Qualified / Prod Locked| DEVNET[(Irys Devnet + Gateway)]
```

```mermaid
sequenceDiagram
    participant User
    participant Planner
    participant Analyst
    participant Evidence
    participant Contradiction
    participant Verification
    participant Synthesis
    User->>Planner: Submit research question
    Planner->>Analyst: Structured plan & sub-tasks
    Analyst->>Evidence: Candidate claims & patterns
    Evidence->>Contradiction: Source-grounded excerpts
    Contradiction->>Verification: Conflicts & open gaps
    Verification->>Synthesis: Claim support & reliability audit
    Synthesis->>User: Reproducible report & Knowledge Graph
```

---

## 4. Technology Stack

- **Frontend:** Next.js `16.5.3`, React `19.1.0`, TypeScript `5.8.3`, Tailwind CSS `4.1.8`, `@xyflow/react` `13.1.0`, `lucide-react`, Vitest `5.1.2`.
- **Backend:** Python `3.12`, FastAPI, SQLAlchemy `2.1`, Pydantic v2, Alembic `1.20` (`0010_phase_irys_composite_fk`), `psycopg` `3.3`, `boto3`, `PyJWT`, `httpx`.
- **Node / Irys Tooling:** Node.js `24` LTS, `@iqidis/blackboard-mcp@0.2.4` (Docker), `@irys/upload@0.0.15`, `@irys/upload-ethereum@0.0.16`.

---

## 5. Local Setup (Windows PowerShell)

### Backend (`http://127.0.0.1:8000`)
```powershell
cd backend
Copy-Item .env.example .env
uv venv --python 3.12 .venv
uv pip install --link-mode=copy --python .venv\Scripts\python.exe -r requirements.txt
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.config_check
.\.venv\Scripts\uvicorn.exe app.main:app --port 8000
```

### Frontend (`http://127.0.0.1:3000`)
```powershell
cd frontend
Copy-Item .env.example .env.local
npm ci
npm run dev
```

---

## 6. Environment Variable Reference

Never commit `.env` or `.env.local`. See [backend/.env.example](backend/.env.example) and [frontend/.env.example](frontend/.env.example):
- **Backend Required in Production:** `APP_ENV=production`, `EXECUTION_MODE`, `DATABASE_URL`, `AUTH_SECRET_KEY`, `CORS_ALLOWED_ORIGINS`, `STORAGE_BACKEND=s3`, `S3_BUCKET_NAME`, `S3_REGION`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`.
- **Optional / Safety-Locked:** `LLM_PROVIDER` (`none` in demo, `gemini` with `GEMINI_API_KEY`), `IRYS_ENABLED=false`, `IRYS_ALLOW_MAINNET=false`, `IRYS_FUNDING_AUTHORIZED=false`, `IRYS_FUNDING_UNLOCK=false`.
- **Frontend:** `NEXT_PUBLIC_API_BASE_URL` (no backend secrets in `NEXT_PUBLIC_*`).

---

## 7. Testing & Verification

```powershell
# Backend (114 passed, 2 PG tests skipped when TEST_POSTGRES_URL is unset)
cd backend; .\.venv\Scripts\python.exe -m pytest -v

# Node Irys bridge (9 passed)
node --test backend\irys_bridge\test_bridge.mjs

# Frontend (lint, typecheck, 17 Vitest tests, Next.js production build)
cd frontend; npm run lint; npm run typecheck; npx vitest run; npm run build
```

---

## 8. Known Limitations

- **Public Demo Mode:** Live Render backend runs in deterministic `EXECUTION_MODE=demo` (`LLM_PROVIDER=none`) without a live Gemini key.
- **Irys Production Locks:** `IRYS_ENABLED=false` and `IRYS_ALLOW_MAINNET=false` in production. Historical synthetic Devnet qualification passed (`E5c1YAm9pShEPTzUaUqBkPz9V1mHjatKCdMPx3Nd9BSn`, SHA-256 `77cd1a232e13d3a32b40b5526c61d991d5111577456100181b753e587640d44d`).
- **PostgreSQL Test Skips:** Local `pytest` skips 2 PostgreSQL-specific tests when `TEST_POSTGRES_URL` is unset.

---

## 9. Documentation, Contributing & Licence

- [Architecture](docs/ARCHITECTURE.md) • [API Reference](docs/API_REFERENCE.md) • [Irys Integration](docs/IRYS_INTEGRATION.md) • [Security](docs/SECURITY.md) • [Deployment Runbook](docs/DEPLOYMENT_RUNBOOK.md) • [Contributing](docs/CONTRIBUTING.md)
- Licensed under the [MIT License](LICENSE).
