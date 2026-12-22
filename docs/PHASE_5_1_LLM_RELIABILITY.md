# Phase 5.1 LLM Reliability — ProofStack AI
- `live` mode fails closed (`HTTP 400`) when no real API key is configured; never silently falls back to synthetic data.
- `demo` mode executes deterministic 6-agent orchestration with bounded retries and `partially_completed` failure isolation.
