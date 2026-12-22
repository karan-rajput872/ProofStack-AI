# Phase 6H Live Integration Qualification — ProofStack AI
- **Six-Agent Orchestration:** Planner, Analyst, Evidence, Contradiction, Verification, and Synthesis verified in deterministic `demo` mode with partial-completion failure isolation (`test_two_agent_failures_preserve_partial_completion`).
- **Live LLM Provider:** `live` mode error handling (401/429/timeout/malformed JSON) verified via mock HTTP (`test_live_llm_provider_error_paths_with_mock_http`); real external LLM requests are **BLOCKED** (no live API key configured).
- **Irys Blackboard:** Real local Node stdio MCP (`@iqidis/blackboard-mcp`) tests A–H passed (`test_phase2b_irys.py`); DB recovery verified (`test_s3_storage_backend_and_durable_blackboard_recovery`). Local JSON/DB persistence is not on-chain storage.
