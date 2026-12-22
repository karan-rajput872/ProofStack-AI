# ProofStack AI — Phase 3.1 Prioritised Remediation Plan

**Date:** 2026-12-21
**Scope:** Minimal, non-destructive fixes for P1/P2 audit findings. No new dependencies; no schema changes required.

---

## 1. P1 — Core Functionality & API Completeness
1. **Add Node Detail, Neighbour Traversal, and Edge Detail Endpoints** (`backend/app/repositories/knowledge_graph_repo.py`, `backend/app/services/knowledge_graph_sync_service.py`, `backend/app/api/v1/knowledge_graph.py`):
   - `GET /api/v1/research-sessions/{session_id}/knowledge-graph/nodes/{node_id}`
   - `GET /api/v1/research-sessions/{session_id}/knowledge-graph/nodes/{node_id}/neighbours`
   - `GET /api/v1/research-sessions/{session_id}/knowledge-graph/edges/{edge_id}`
   - Enforce workspace & session scoping on every lookup (`404` on mismatch).
2. **Propagate `requires_review` on Rejected Claim Assessments** (`backend/app/services/claim_intelligence_service.py`):
   - When `review_claim_assessment()` receives `decision == "reject"`, set `claim.verification_status = "requires_review"` so rejected assessments do not leave a stale `"supported"` status.
3. **Add `GET .../topics/{topic_id}` & `GET .../research-gaps` Alias** (`backend/app/services/research_discovery_service.py`, `backend/app/api/v1/research_intelligence.py`):
   - Complete the Phase 3D endpoint surface and add gap lifecycle + cross-workspace isolation tests in `test_phase3d_discovery.py`.
4. **Run `ClaimEvidenceService.assess_claim()` in Phase 3F Post-Execution Sync** (`backend/app/services/execution_service.py`):
   - Automatically generate `v1` `ClaimAssessment` snapshots for newly created claims during `_sync_intelligence_non_blocking()`.

## 2. P2 — Frontend Usability, Test Coverage & Local DB Sync
1. **Add Explicit `Refresh` Button & AI-Unavailable Notice** in `frontend/src/app/knowledge-graph/page.tsx`.
2. **Expand Frontend Vitest Suite** (`frontend/src/test/pages.test.tsx`):
   - Test node selection + detail panel, edge selection + detail panel, search + filters + clear, candidate accept/reject review, empty graph state, API error state, and Dashboard intelligence metrics.
3. **Non-Destructive Local Dev DB Upgrade:** Run `alembic upgrade head` on `backend/data/proofstack_dev.db`.
