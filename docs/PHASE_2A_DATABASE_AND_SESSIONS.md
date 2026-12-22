# Phase 2A — Database & Persistent Research Session Foundation

## 1. Persistence Division of Responsibility
- **Application Database (PostgreSQL-compatible SQLAlchemy + Alembic):** Stores `research_sessions`, `research_sources`, `blackboard_snapshots`, `research_executions`, `agent_executions`, `execution_events`, `evidence_records`, `research_claims`, `claim_evidence_links`, `contradiction_records`, and `research_gaps`.
- **Irys Blackboard:** Stores structured shared reasoning state (`entries`, `signals`, `documents`, `disputed` flags) in `.blackboard/<id>/state.json` (or `.blackboard/demo/<id>/state.json` in demo mode).

## 2. Database Availability & Testing Strategy
- When `DATABASE_URL` is configured (`postgresql+psycopg://...`), ProofStack AI connects to PostgreSQL.
- When `DATABASE_URL` is unset in local development, ProofStack AI uses `sqlite:///./data/proofstack_dev.db` so local workflows persist across restarts without requiring a separate PostgreSQL server.
- **Honest Verification Note:** Local environment inspection showed `psql`/`pg_isready` are not installed; therefore Phase 2A automated tests and Alembic `upgrade`/`downgrade` cycles were verified on SQLite, while PostgreSQL schema compatibility is maintained via standard SQLAlchemy/Alembic types.

## 3. Ownership & Isolation
- `get_current_principal` (`backend/app/core/security.py`) resolves `Principal(workspace_id, auth_method)`.
- In `production`, unauthenticated requests return `401 Unauthorized` (client-supplied workspace headers are rejected).
- In `test`, `X-Test-Workspace-Id` enables deterministic cross-workspace isolation tests.
- Every repository query filters by `workspace_id` and `session_id`.

## 4. API Endpoints
- `POST /api/v1/research-sessions`
- `GET /api/v1/research-sessions` (supports `status`, `include_archived`, `limit`, `offset`)
- `GET /api/v1/research-sessions/{session_id}`
- `PATCH /api/v1/research-sessions/{session_id}` (enforces `ALLOWED_SESSION_TRANSITIONS`)
- `POST /api/v1/research-sessions/{session_id}/archive`
