# ProofStack AI — Development Roadmap

## Phase 1: Foundation & Architecture (Current)
- [x] Official `dl1683/irys-stateful-swarms` technical investigation
- [x] Product Requirements, System Architecture, ADRs, and API Contract
- [ ] Monorepo foundation (`frontend/`, `backend/`, `docs/`, `samples/`, `scripts/`)
- [ ] FastAPI backend with `/health`, `/api/v1/health`, `/api/v1/system/status`, config validation, CORS, and Pytest suite
- [ ] Next.js dark-first frontend (`/`, `/dashboard`, `/research`) with Vitest & production build verification
- [ ] Windows PowerShell setup & verification report

## Phase 2: Core Research Engine & Blackboard Integration (Completed with Documented Limitations)
- [x] PostgreSQL-compatible schema & Alembic migrations (`0001_initial_phase2`)
- [x] `IrysAdapter` execution bridge (`@iqidis/blackboard-mcp` stdio client + isolated `DemoBlackboardStore`)
- [x] Document ingestion endpoints (`.pdf`, `.docx`, `.txt`, `.csv`) with SHA-256 & provenance metadata
- [x] Multi-agent execution engine (`planner`, `analyst`, `evidence`, `contradiction`, `verification`, `synthesis`)
- [x] Frontend integration across `/dashboard` and `/research`

## Phase 3: Contradiction Analysis, Knowledge Graph & Reporting (Implemented with Documented Limitations)
- [x] Relational Knowledge Graph (`kg_nodes`, `kg_edges`) & Alembic migrations `0002`–`0005`
- [x] Deterministic & optional AI relationship discovery (`kg_relationship_candidates`) with human review
- [x] Versioned Claim & Evidence Intelligence (`claim_assessments`) with content-hash deduplication
- [x] Topic classification (`topics`), gap lifecycle, state-derived recommendations, timeline, and coverage
- [x] Interactive `@xyflow/react` Knowledge Graph Explorer (`/knowledge-graph`) & Dashboard metrics
- [x] Non-blocking post-execution intelligence sync & Blackboard cross-referencing

## Phase 4 — Reproducible Research, Source Verification & Reporting (Completed)
- [x] 4A: `ResearchRun` lifecycle (`queued -> running -> completed | failed | cancelled`), secret-redacted configuration/agent/provider/source snapshots, and execution integration
- [x] 4B: `SourceVerification` versioned audit records, SSRF-safe URL validator (scheme, localhost/private IP, redirect & size guards), local SHA-256 provenance, and source-family clustering
- [x] 4C: 10-dimension explainable evidence quality breakdown and human/machine-readable explanations in `ClaimAssessment.evidence_summary`
- [x] 4D: Reproducibility manifests, controlled run replay (`exact_replay` / `configuration_replay` / `partial_reproduction` / `reproduction_blocked`), and deterministic run comparison (`ResearchRunComparison`)
- [x] 4E: Multi-format `ReportGenerationService` supporting 7 report types in Markdown (`.md`), PDF (`.pdf` via `fpdf2`), and DOCX (`.docx` via `python-docx`) with SHA-256 checksums and authorized downloads
- [x] 4F: Frontend `/research-runs/[runId]` manifest & report center, Workspace Run History & Comparison UI, Source Verification actions, and Dashboard Recent Runs

## Phase 5 — Deployment Preparation & Production Readiness (Awaiting Approval)
- [x] 5A–5B: Free-tier hosting architecture (Vercel Hobby + Render Free + Neon Free Postgres + optional Supabase Storage), `backend/Dockerfile`, `backend/.dockerignore`, `render.yaml`, and production config validation
- [x] 5C–5I: `/api/v1/health/ready` readiness probe, migration/storage/Irys/LLM/security readiness docs, and Phase 5 deployment readiness tests
- [ ] 5J (External Gate): Public deployment & Neon PostgreSQL migration pending explicit user approval

## Phase 5.1 — Production Hardening & Secure Public-Demo Readiness (Implemented; External Gates Documented)
- [x] 5.1A–5.1C: HS256 JWT authentication (`PyJWT`), server-issued isolated Guest workspaces (`/api/v1/auth/guest`, `register`, `login`, `logout`, `me`), and DB-backed sliding-window rate limiting (`HTTP 429` + `Retry-After`)
- [x] 5.1D–5.1E: `S3StorageBackend` (`boto3`) + `BlackboardStateRecord` durable DB recovery for ephemeral container restarts; pinned `@iqidis/blackboard-mcp@0.1.3` in `Dockerfile`
- [x] 5.1F–5.1L: Neon-tuned PostgreSQL pooling, Alembic `0007_phase51_platform`, `Navbar` Guest Demo onboarding, and Phase 5.1 verification docs
