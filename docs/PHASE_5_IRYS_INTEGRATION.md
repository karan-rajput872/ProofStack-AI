# Phase 5 Irys Blackboard & Agent Integration — ProofStack AI

- **Modes:**
  - `unconfigured` (DemoBlackboardStore): Deterministic JSON-backed store in `IRYS_BLACKBOARD_DIR/.blackboard/demo/<id>/state.json`, isolated per session.
  - `mcp_stdio`: Real stdio MCP client spawning `npx -y @iqidis/blackboard-mcp` (verified in `test_phase2b_irys.py` tests A–H and `test_phase25_hardening.py`).
- **Truthfulness Note:** Local JSON Blackboard persistence (`state.json`) is **not** on-chain Irys blockchain storage. On ephemeral hosts (Render Free), local Blackboard files are reset on container spin-down/redeploy unless backed by persistent storage.
- **Agent Orchestration:** Six specialized agents (`planner`, `analyst`, `evidence`, `contradiction`, `verification`, `synthesis`) run with bounded retries, failure isolation (`partially_completed`), and non-blocking Phase 3 intelligence sync.
