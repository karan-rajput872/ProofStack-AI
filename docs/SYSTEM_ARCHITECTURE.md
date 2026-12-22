# ProofStack AI — System Architecture

## 1. Architectural Principles

1. **Wrap, Do Not Duplicate:** ProofStack AI leverages `irys-stateful-swarms` for blackboard state, signal deduplication, contradiction propagation, and convergence checks rather than reimplementing those primitives.
2. **Pragmatic Infrastructure:** No premature vector databases, Redis, or Kubernetes. Start with FastAPI + PostgreSQL-compatible persistence + local/structured blackboard storage.
3. **Truthful Observability:** Health and status endpoints distinguish between *service running*, *dependency configured*, *dependency reachable*, and *integration operational*.
4. **Strict Mode Separation:** `demo` mode is deterministic and clearly labeled; `live` mode requires explicit LLM and database configuration.

---

## 2. Layered Architecture

```
+-------------------------------------------------------------------+
| A. Presentation Layer (Next.js / React / TypeScript / Tailwind)   |
|    Routes: / (Landing), /dashboard (Overview), /research (Shell)  |
+---------------------------------+---------------------------------+
                                  | HTTPS / REST (JSON)
+---------------------------------v---------------------------------+
| B. API Layer (FastAPI / Pydantic / CORS / Error Handling)         |
|    /health, /api/v1/health, /api/v1/system/status                 |
+---------------------------------+---------------------------------+
                                  |
        +-------------------------+-------------------------+
        |                                                   |
+-------v-----------------------+   +-----------------------v-------+
| C. Orchestration Layer        |   | F. Persistence Layer          |
|    Task lifecycle & dispatch  |   |    SQLAlchemy + PostgreSQL    |
+-------+-----------------------+   |    Sessions & audit metadata  |
        |                           +-------------------------------+
+-------v-----------------------+
| D. Stateful Intelligence Layer|
|    IrysAdapter -> Blackboard  |
|    Entries, Signals, Converge |
+-------+-----------------------+
        |
+-------v-----------------------+   +-------------------------------+
| E. Evidence Layer             |   | G. Reporting Layer            |
|    Source refs & verification |   |    Traceable Markdown/JSON    |
+-------------------------------+   +-------------------------------+
```

### Layer Responsibilities

- **A. Presentation Layer (`frontend/`):** Next.js App Router UI with strict TypeScript, Tailwind CSS, and Lucide icons. Communicates with FastAPI via `NEXT_PUBLIC_API_BASE_URL`.
- **B. API Layer (`backend/app/api/`):** FastAPI routers, request/response Pydantic schemas, centralized exception handlers, structured logging, and explicit CORS middleware.
- **C. Orchestration Layer (`backend/app/services/`):** Coordinates research task submission, execution mode routing (`demo` vs `live`), and future worker dispatch.
- **D. Stateful Intelligence Layer (`backend/app/integrations/irys_adapter.py`):** Clean adapter boundary to `irys-stateful-swarms` (CLI/subprocess, Python package, or MCP stdio bridge).
- **E. Evidence Layer (Planned Phase 2):** Manages ingested document references, extracted quotes, and claim verification metadata linked to blackboard entries.
- **F. Persistence Layer (`backend/app/core/database.py`, `models/`):** PostgreSQL-compatible SQLAlchemy configuration for durable user/session metadata, without requiring a live PostgreSQL server for Phase 1 health checks.
- **G. Reporting Layer (Planned Phase 2):** Consumes Irys convergence reports and synthesis packets to generate traceable user-facing reports.

---

## 3. Data Flow & State Lifecycle (Phase 1 -> Phase 2)

1. **Phase 1 (Current):** Frontend queries `GET /api/v1/system/status` to display real backend, database, LLM, and Irys integration readiness.
2. **Phase 2 (Planned):**
   - User submits task -> FastAPI creates a `ResearchSession` record in PostgreSQL -> Orchestrator initializes an Irys `Blackboard` -> Workers ingest sources and append typed `Entry` and `Signal` records -> Contradictions trigger `disputed` status -> Convergence gate approves synthesis -> Reporting layer emits structured report + persistent blackboard snapshot.

---

## 4. Error Handling & Security Boundaries

- **Centralized Exception Handling:** FastAPI registers global handlers for `HTTPException`, `RequestValidationError`, and unhandled `Exception`, returning consistent JSON error envelopes without stack traces or filesystem paths.
- **Configuration Validation:** `pydantic-settings` validates environment variables at startup. Invalid configurations (e.g., `EXECUTION_MODE=live` without an LLM key or invalid `CORS_ORIGINS`) are surfaced safely.
- **CORS:** Strictly restricted to `CORS_ALLOWED_ORIGINS` (defaulting to `http://localhost:3000` in development).
- **Secret Hygiene:** `.env` files are gitignored; `.env.example` files contain placeholders only; status endpoints report boolean `configured` flags, never raw keys or connection strings with passwords.

---

## 5. Future Scaling Considerations

- Background task execution (FastAPI `BackgroundTasks` or a lightweight worker queue) when multi-iteration swarm runs exceed HTTP request timeouts.
- Streaming progress updates via Server-Sent Events (SSE) from the orchestration layer to `/research`.
- Optional PostgreSQL `JSONB` storage for blackboard snapshots to enable multi-instance backend deployments.

## Phase 4 Reproducibility, Source Verification & Reporting Layer
- **ResearchRun Lifecycle (`research_runs`)**: First-class execution run records linked to `ResearchExecution`, storing secret-redacted configuration/agent/provider snapshots, source SHA-256 manifests, result manifests, and replay lineage (`reproduced_from_run_id`).
- **Source Verification (`source_verifications`)**: Versioned verification pipeline supporting local SHA-256 provenance checks, SSRF-safe URL validation (`http`/`https` only, blocking private/loopback/link-local IPs and unsafe redirects), and source-family clustering.
- **10-Dimension Explainable Evidence Quality**: Extended `ClaimAssessment.evidence_summary` with `quality_dimensions` and `quality_explanation`.
- **Run Comparison & Multi-Format Reporting (`research_run_comparisons`, `research_reports`)**: Deterministic diff engine and `ReportGenerationService` exporting 7 report types in Markdown, PDF (`fpdf2`), and DOCX (`python-docx`) via `LocalStorageBackend`.

## Phase 5 Deployment Architecture
- **Frontend:** Vercel Hobby Plan (Next.js 15, HTTPS, `NEXT_PUBLIC_API_BASE_URL`).
- **Backend:** Render Free Web Service (`backend/Dockerfile` with Python 3.12 + Node.js 20 LTS for `@iqidis/blackboard-mcp`, `uvicorn --proxy-headers`, `/api/v1/health/ready`).
- **Database:** Neon Serverless Postgres Free Tier (`DATABASE_URL` pooled runtime + direct migration URL).

## Phase 5.1 Production Hardening Layer
- **Authentication & Guest Isolation:** `UserAccount` + `AuthSession` (`0007_phase51_platform`) with `PyJWT` HS256 tokens (`iss`/`aud`/`exp`/`nbf`/`jti`), `scrypt` passwords, and server-issued isolated `guest-*` workspaces.
- **Rate Limiting:** `RateLimitEvent` DB-backed sliding window (`HTTP 429` + `Retry-After`).
- **Durable Storage & Blackboard:** `S3StorageBackend` (`boto3`) and `BlackboardStateRecord` DB recovery in `DemoBlackboardStore`.
