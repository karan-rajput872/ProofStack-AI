# Phase 2.5B — Real Irys Blackboard Qualification

- **Qualification Status:** `VERIFIED` (for local `@iqidis/blackboard-mcp` stdio integration) / `VERIFIED` (for isolated `DemoBlackboardStore`).
- **Official Package Verified:** `@iqidis/blackboard-mcp` v0.2.4 (`packages/blackboard-mcp/dist/index.js`) over MCP stdio with `BLACKBOARD_MCP_OUTPUT=json`.
- **Hardening Applied:** Added `_run_coro()` with active-event-loop thread fallback and `asyncio.wait_for(..., timeout=20.0)` in `backend/app/integrations/irys_adapter.py`, plus `IrysAdapter.list_tools()`.
- **Verified Behaviors:**
  - Tool discovery: `test_real_mcp_tool_discovery_and_active_event_loop_safety` verified all 14 native tools (`bb_create` through `bb_export`) and safe execution inside a running `asyncio` loop.
  - Persistence Tests A–G (`test_real_mcp_blackboard_persistence_a_through_g`): Real initialization, entry write, read, contradiction + signal update, separate connection / process restart retrieval, and session isolation.
  - Failure Handling Test H (`test_mcp_failure_handling_test_h`): Unavailable MCP server raises `IrysIntegrationError`.
- **Integrity Note:** Persistence is local JSON (`.blackboard/<id>/state.json`), **not** blockchain storage.
