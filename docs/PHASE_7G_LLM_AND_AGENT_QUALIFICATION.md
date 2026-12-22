# Phase 7G LLM & Agent Qualification — ProofStack AI
- All 6 agents (`planner`, `analyst`, `evidence`, `contradiction`, `verification`, `synthesis`) verified in deterministic `demo` mode with `partially_completed` failure isolation (`test_two_agent_failures_preserve_partial_completion`).
- Live LLM error paths (401/429/timeout/malformed JSON) verified via mock HTTP (`test_live_llm_provider_error_paths_with_mock_http`); real external LLM requests are **BLOCKED** (no live API key configured).
