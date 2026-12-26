# ProofStack AI — System Architecture

ProofStack AI separates client presentation, API orchestration, persistence, object storage, and blockchain provenance into clear boundaries:

1. **Frontend (`frontend/`):** Next.js `16.5.3` App Router UI communicating solely through `frontend/src/lib/api.ts` (`NEXT_PUBLIC_API_BASE_URL`) with `credentials: "include"` and `sessionStorage` Bearer token fallback.
2. **Backend (`backend/app/`):** FastAPI REST API (`/api/v1`) with strict `APP_ENV=production` runtime validation (`Settings.validate_runtime()`), workspace-scoped `Principal` dependency injection, and sliding-window rate limiting.
3. **Six-Agent Pipeline (`backend/app/agents/`, `services/execution_service.py`):** Executes `planner` → `analyst` → `evidence` → `contradiction` → `verification` → `synthesis`, persisting `AgentExecution`, `ExecutionEvent`, `ResearchClaim`, `EvidenceRecord`, `ContradictionRecord`, `ResearchGap`, and `BlackboardSnapshotMetadata`.
4. **Storage & Database:** Neon PostgreSQL (`alembic` head `0010_phase_irys_composite_fk`) + Supabase S3 private bucket `proofstack-documents` (`S3StorageBackend` with `save_at_key`, `_safe_key`, and `FileNotFoundError` 404 distinction).
5. **Irys Provenance (`backend/app/integrations/` + `backend/irys_bridge/`):** Isolated Node.js bridge (`@irys/upload` + `@irys/upload-ethereum`) gated behind `IRYS_ENABLED`, `IRYS_ALLOW_MAINNET`, `IRYS_FUNDING_AUTHORIZED`, and `IRYS_FUNDING_UNLOCK`.
