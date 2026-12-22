# ProofStack AI — Architecture Decision Records (ADRs)

## ADR-001: Monorepo with Independent Frontend & Backend Runtimes
- **Status:** Accepted
- **Context:** ProofStack AI combines a TypeScript/Next.js user interface with a Python/FastAPI backend that integrates Python-based `irys-stateful-swarms`.
- **Decision:** Organize the repository into `frontend/` (Next.js) and `backend/` (FastAPI) at the root, each with its own dependency manifest and `.env.example`.
- **Consequences:** Independent local startup in separate PowerShell terminals, clean CI separation, and zero coupling between Node and Python build toolchains.

## ADR-002: Irys Integration via Explicit Adapter Boundary
- **Status:** Accepted
- **Context:** `dl1683/irys-stateful-swarms` provides both a Python package (`src/swarm`, `src/mcp_server.py`) requiring Python `>=3.12,<3.14` and a Node MCP server (`@iqidis/blackboard-mcp`).
- **Decision:** Introduce `backend/app/integrations/irys_adapter.py` to probe availability (Python package import or MCP/CLI binary presence) and expose a stable internal interface without inventing unverified SDK calls.
- **Consequences:** Phase 1 truthfully reports Irys availability (`not_installed`, `configured`, or `operational`) and allows Phase 2 to plug in subprocess/MCP or direct Python execution cleanly.

## ADR-003: PostgreSQL-Compatible Persistence Without Hard Startup Coupling in Phase 1
- **Status:** Accepted
- **Context:** Production sessions require relational durability, but Phase 1 health and UI verification must run cleanly on developer machines without requiring a live PostgreSQL server.
- **Decision:** Use SQLAlchemy with a PostgreSQL-compatible `DATABASE_URL` configuration and an explicit reachability probe in `/api/v1/system/status` (using `psycopg` / socket check when configured) while allowing `/health` and `/api/v1/health` to succeed independently.
- **Consequences:** Zero-friction local onboarding in Phase 1 while preserving production PostgreSQL readiness.

## ADR-004: Explicit Separation of `demo` and `live` Execution Modes
- **Status:** Accepted
- **Context:** Reviewers and developers may run ProofStack AI without paid LLM API keys.
- **Decision:** Support `EXECUTION_MODE=demo` (deterministic, clearly labeled demonstration state) and `EXECUTION_MODE=live` (requires valid LLM credentials). Never present demo output as real AI reasoning.
- **Consequences:** Honest UX, predictable testing, and zero accidental API spend.

## ADR-005: No Premature Infrastructure (Vector DB, Redis, Kubernetes)
- **Status:** Accepted
- **Context:** Early hackathon projects often over-engineer infrastructure before validating core workflows.
- **Decision:** Defer vector databases, Redis, and container orchestration until a concrete bottleneck in Phase 2+ justifies them.
- **Consequences:** Fast iteration, minimal operational complexity, and focus on evidence provenance and blackboard reasoning.

## ADR-006: `uv` Recommended for Python Environment Management on Windows
- **Status:** Accepted
- **Context:** Inspection of the Windows development environment showed `uv 0.13.5` is installed while system `python` is not on PATH. `irys-stateful-swarms` requires Python `>=3.12,<3.14`.
- **Decision:** Document `uv venv --python 3.12` and `uv pip install -r requirements.txt` as the primary Windows setup path, while remaining compatible with standard `python -m venv`.
- **Consequences:** Reproducible Python 3.12 virtual environments without modifying machine-wide Windows environment variables.

## ADR-006: Phase 4 Reproducibility Snapshots, SSRF Guardrails & Pure-Python PDF/DOCX Exports
- **Context:** Phase 4 requires immutable run manifests, safe external URL registration, and portable multi-format report exports on Windows without native headless browser dependencies.
- **Decision:** Redact all sensitive keys before persisting run snapshots; enforce scheme, hostname, DNS/IP-range, redirect-hop, and response-size checks in `url_verification_service.py`; and generate Markdown, PDF (`fpdf2`), and DOCX (`python-docx`) artifacts stored in `LocalStorageBackend` with SHA-256 hashes.
- **Consequences:** Zero external binary dependencies (e.g. WeasyPrint/Chromium) for report generation, strict SSRF protection, and auditable artifact downloads.

## ADR-007: Zero-Cost Free-Tier Hosting Stack (Vercel Hobby + Render Free + Neon Free Postgres)
- **Context:** ProofStack AI requires a publicly accessible hackathon demo without paid billing or credit-card-gated infrastructure.
- **Decision:** Target Vercel Hobby (frontend), Render Free Docker Web Service (`render.yaml` + `backend/Dockerfile`), and Neon Free Serverless Postgres (no 30-day expiration, built-in PgBouncer), with optional Supabase Storage (no credit card) for durable uploads beyond Render's ephemeral disk.
- **Consequences:** Zero monthly cost; Render 15-minute idle spin-down (~1 min cold start) and ephemeral local disk limitations are explicitly documented.
