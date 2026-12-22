# Phase 2C — Multi-Agent Research Execution Engine

## 1. Specialized Agent Pipeline (`backend/app/agents/`)
All six agents inherit from `BaseResearchAgent` (`backend/app/agents/base.py`):
1. `ResearchPlannerAgent` (`planner`): Decomposes the research task into sub-objectives on the Blackboard.
2. `ResearchAnalystAgent` (`analyst`): Extracts source-grounded observations from `EvidenceRecord`s (or records an explicit `missing_sources` gap if none exist).
3. `EvidenceAgent` (`evidence`): Links claims to extracted evidence IDs and preserves provenance.
4. `ContradictionAgent` (`contradiction`): Identifies conflicting findings while recording `temporal_or_scope_note`.
5. `VerificationAgent` (`verification`): Marks claims `supported`, `contradicted`, or `unsupported`.
6. `SynthesisAgent` (`synthesis`): Produces a traceable summary preserving disagreements and gaps.

## 2. Execution Orchestration & Error Recovery (`backend/app/services/execution_service.py`)
- Supports async background execution (`run_async=True`) and synchronous test execution (`run_async=False`).
- Persists `AgentExecution` rows and `ExecutionEvent` records at every step.
- Bounded retries per agent; if an agent fails after retries, it is marked `failed`, an `agent_failed` event is persisted, and the execution completes as `partially_completed` rather than discarding prior findings.
- Live mode validates both LLM API key configuration and Irys operational readiness before starting.

## 3. API Endpoints
- `POST /api/v1/research-sessions/{session_id}/executions`
- `GET /api/v1/research-sessions/{session_id}/executions`
- `GET /api/v1/executions/{execution_id}`
- `GET /api/v1/executions/{execution_id}/events`
- `GET /api/v1/executions/{execution_id}/results`
- `POST /api/v1/executions/{execution_id}/cancel`
