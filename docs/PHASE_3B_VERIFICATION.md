# Phase 3B Verification Report — Intelligent Relationship Discovery

**Date:** 2026-12-20
**Checkpoint Status:** **VERIFIED (Deterministic + Mocked AI)** — Live external LLM calls not executed (no API keys configured on host).

---

## 1. Implemented Components
- **ORM Model (`RelationshipCandidate` in `backend/app/models/knowledge_graph.py`):**
  - Persists `kg_relationship_candidates` with `proposed_relationship_type`, `explanation`, `confidence`, `discovery_method` (`deterministic` | `AI-assisted`), `supporting_references`, `provider_metadata`, `review_status` (`pending` | `accepted` | `rejected`), `reviewed_by`, `reviewed_at`, `rejection_reason`, and unique constraint `uq_kg_candidate_unique_rel`.
- **Alembic Migration (`backend/alembic/versions/0003_phase3b_relationship_candidates.py`):**
  - Revises `0002_phase3_knowledge_graph`; `upgrade()` creates `kg_relationship_candidates`; `downgrade()` removes it cleanly.
- **Discovery & Review Service (`backend/app/services/relationship_discovery_service.py`):**
  - Deterministic rules: `CONTRADICTS` claim-to-claim edges from `ContradictionRecord` and normalized token-overlap `SIMILAR_TO` candidates (flagged `pending` review so similarity is never mistaken for factual agreement).
  - Optional AI-assisted discovery: reuses `build_llm_provider(settings, "live")`, treats node text as untrusted data, validates every proposal with `AICandidateProposal`, rejects self-edges/unknown nodes/invalid types, and returns `ai_status="provider_unavailable"` when no key is configured.
  - Human review workflow: `accept` creates an auditable `kg_edges` record idempotently; `reject` preserves the candidate and `rejection_reason` for audit history.
- **API Endpoints (`backend/app/api/v1/knowledge_graph.py`):**
  - `POST /api/v1/research-sessions/{session_id}/knowledge-graph/discover-relationships`
  - `GET /api/v1/research-sessions/{session_id}/relationships`
  - `GET /api/v1/research-sessions/{session_id}/relationships/{candidate_id}`
  - `POST /api/v1/research-sessions/{session_id}/relationships/{candidate_id}/review`

---

## 2. Confidence & Review Model
- `confidence` (`0.0–1.0`) is kept separate from `review_status`, `discovery_method`, and `supporting_references`.
- Deterministic `SIMILAR_TO` confidence is normalized Jaccard token overlap (`round(min(0.95, jaccard), 2)`), not statistical probability.
- AI-suggested confidence is model-reported and never triggers automatic acceptance.

---

## 3. Verification & Limitations
- **Test Command:** `.\.venv\Scripts\python.exe -m pytest -v` (in `backend/`)
- **Actual Result:** `32 passed, 1 skipped, 10 warnings in 66.30s` (exit code `0`; `test_postgres_integration_when_configured` skipped as PostgreSQL is unavailable locally).
- **Live LLM:** Live external LLM calls were not executed (mocked via `httpx` in `test_ai_candidate_validation_and_rejection_and_error_paths`).
- **Next Action:** Await user approval before beginning **Checkpoint 3 — Phase 3C (Evidence Reasoning and Claim Intelligence)**.
