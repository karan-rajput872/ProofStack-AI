# ProofStack AI — Phase 3 Implementation Plan

**Created:** 2026-12-20
**Scope:** Checkpoints 1–6 (Phase 3A Knowledge Graph Foundation through Phase 3F Research Intelligence Integration).

---

## 1. Existing Architecture Assessment & Phase 2 Compatibility

- **Repository State:** No `.git` repository initialized; clean monorepo with `backend/`, `frontend/`, `docs/`, `samples/`, `scripts/`.
- **Phase 2 Baseline Verified:**
  - Backend Pytest: `25 passed, 1 skipped` (`test_postgres_integration_when_configured` skipped as PostgreSQL is not installed locally).
  - Phase 2 Compatibility Gate (10/10 verified in existing test suite): session creation/retrieval, document upload/extraction, source/evidence/claim/contradiction/gap retrieval, demo execution, results retrieval, and Blackboard inspection (`DemoBlackboardStore` + real `@iqidis/blackboard-mcp` stdio).
- **Reusable Phase 2 Components:**
  - `app.core.database` (`Base`, `get_db`, `get_session_factory`)
  - `app.core.security` (`Principal`, `get_current_principal`)
  - `app.models.research` (`ResearchSession`, `ResearchSource`, `ResearchExecution`, `EvidenceRecord`, `ResearchClaim`, `ClaimEvidenceLink`, `ContradictionRecord`, `ResearchGap`, `ExecutionEvent`)
  - `app.integrations.irys_adapter` (`IrysAdapter`)
  - `app.services.llm_provider` (`LLMProvider`, `build_llm_provider`)
  - Frontend `src/lib/api.ts`, `StatusBadge`, `Navbar`, `/dashboard`, and `/research`.

---

## 2. Proposed Phase 3 Architecture

No separate graph database (Neo4j), Redis, or vector database will be introduced. Phase 3 extends the existing PostgreSQL-compatible SQLAlchemy relational schema with indexed graph tables (`kg_nodes`, `kg_edges`, `kg_relationship_candidates`), claim assessment history (`claim_assessments`), topic taxonomy (`topics`, `topic_entity_links`), and recommendations (`research_recommendations`).

### 2.1 Graph Data Model (Phase 3A)
- **Node Types (`kg_nodes`):** `research_session`, `research_execution`, `source`, `evidence`, `claim`, `finding`, `agent`, `topic`, `contradiction`, `research_gap`, `hypothesis`, `decision`, `report`.
  - Unique constraint on `(workspace_id, session_id, entity_type, entity_reference_id)` prevents duplicate nodes during idempotent sync.
- **Controlled Relationship Vocabulary (`kg_edges`):** `CONTAINS`, `PRODUCED`, `EXTRACTED_FROM`, `SUPPORTS`, `CONTRADICTS`, `REFERENCES`, `RELATES_TO`, `DERIVED_FROM`, `VERIFIED_BY`, `ANALYSED_BY`, `CONTRIBUTED_TO`, `BELONGS_TO_TOPIC`, `DEPENDS_ON`, `SUPERSEDES`, `UNRESOLVED_WITH`.
  - Origins: `deterministic`, `agent_generated`, `human_confirmed`, `imported`.
  - Cross-workspace edges are strictly rejected at both service and repository boundaries.

### 2.2 Database Migration (Alembic)
- Single migration `0002_phase3_knowledge_graph.py` revising `0001_initial_phase2` with full `upgrade()` and `downgrade()` paths, foreign keys, and composite indexes on `(workspace_id, session_id)` and `(source_node_id, target_node_id)`.

### 2.3 Intelligence Services (Phase 3B–3D)
- **`KnowledgeGraphSyncService` (3A):** Idempotently synchronizes sessions, sources, evidence, claims, contradictions, gaps, and executions into `kg_nodes` and `kg_edges`.
- **`RelationshipDiscoveryService` (3B):**
  - *Deterministic:* Shared source IDs, shared topics, claim-evidence links, contradiction links, normalized phrase overlap.
  - *AI-Assisted (optional):* Bounded candidate suggestions stored in `kg_relationship_candidates` with `origin="agent_generated"`, `review_status="pending"`, and explicit `low`/`moderate`/`high`/`unassessed` labels (never calibrated probability).
- **`ClaimEvidenceService` (3C):**
  - Evaluates each claim against linked evidence, deduplicates identical `content_hash` evidence so duplicates do not inflate corroboration, classifies evidence (`direct_support`, `indirect_support`, `direct_contradiction`, `indirect_contradiction`, `contextual`, `inconclusive`), and appends immutable `ClaimAssessment` version rows.
  - Supports human review on contradictions and relationship candidates attributed to `Principal`.
- **`ResearchDiscoveryService` (3D):**
  - Normalized `Topic` management (deduplicated by `normalized_name`), gap intelligence, state-derived `ResearchRecommendation`s, `TimelineService` aggregating persisted events/assessments, and `CoverageService` with explicit numerators/denominators.

### 2.4 Backend API Design (Phase 3)
- `GET /api/v1/research-sessions/{session_id}/knowledge-graph` (bounded `limit`, `entity_type`, `relationship_type`, `topic_id`)
- `GET /api/v1/research-sessions/{session_id}/knowledge-graph/nodes/{node_id}` & `.../neighbours`
- `POST /api/v1/research-sessions/{session_id}/knowledge-graph/sync`
- `POST /api/v1/research-sessions/{session_id}/knowledge-graph/discover-relationships`
- `GET /api/v1/research-sessions/{session_id}/relationships` & `POST .../relationships/{rel_id}/review`
- `GET /api/v1/research-sessions/{session_id}/claim-assessments` & `POST .../claims/{claim_id}/reassess`
- `GET/POST /api/v1/research-sessions/{session_id}/topics`
- `GET /api/v1/research-sessions/{session_id}/research-intelligence/{gaps,recommendations,coverage}`
- `GET /api/v1/research-sessions/{session_id}/timeline`
- `GET /api/v1/research-intelligence/dashboard`

### 2.5 Frontend Design (Phase 3E)
- **Visualization Library:** Evaluate `@xyflow/react` (React Flow v12, React 19 compatible, built-in pan/zoom/minimap/controls and keyboard accessibility) — single graph library, client-side boundary (`"use client"`), paired with an accessible structured table fallback.
- **Routes:** Add `/knowledge-graph` (linked in `Navbar` and `/research`) and extend `/dashboard` with real intelligence metrics from `GET /api/v1/research-intelligence/dashboard`.

---

## 3. Sequential Checkpoints & Acceptance Criteria

1. **Checkpoint 1 (3A):** `kg_nodes`, `kg_edges`, Alembic `0002`, `KnowledgeGraphSyncService`, idempotency, workspace isolation, and Pytest suite.
2. **Checkpoint 2 (3B):** Deterministic + optional AI `RelationshipDiscoveryService`, candidate validation, review workflow, and Pytest suite.
3. **Checkpoint 3 (3C):** `ClaimEvidenceService`, versioned `ClaimAssessment`, evidence strength explanation, human review, and Pytest suite.
4. **Checkpoint 4 (3D):** `Topic` normalization, `ResearchGap` & `ResearchRecommendation` derivation, `Timeline`, `Coverage`, and Pytest suite.
5. **Checkpoint 5 (3E):** Interactive `/knowledge-graph` page, node/edge detail panels, filters, neighbour exploration, accessible list view, `/dashboard` intelligence metrics, Vitest, `tsc`, and `next build`.
6. **Checkpoint 6 (3F):** Automatic non-blocking graph sync & enrichment on execution completion, Blackboard cross-referencing, full E2E acceptance scenario, and `docs/PHASE_3_VERIFICATION.md`.

---

## 4. Risks & Limitations
- **PostgreSQL & Live LLM Credentials:** Unavailable in local host environment; SQLite + `demo` mode will be verified alongside opt-in PostgreSQL and mocked LLM candidate tests.
- **Graph Scale:** Bounded by server-side `limit` (default 100 nodes / 200 edges) and neighbourhood depth queries.
