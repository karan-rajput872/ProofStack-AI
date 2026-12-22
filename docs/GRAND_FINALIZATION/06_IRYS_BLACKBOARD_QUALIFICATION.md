# Workstream 6 — Irys / Blackboard Integration & Durability

**Status:** `LOCALLY VERIFIED` (Local MCP & DB recovery verified; On-chain persistence `NOT APPLICABLE / NOT SUPPORTED BY @iqidis/blackboard-mcp`)

- **Truthful Capability Assessment (`backend/app/integrations/irys_adapter.py`):** `@iqidis/blackboard-mcp@0.1.3` operates over stdio with 14 native tools (`bb_create`, `bb_add_document`, `bb_add_entries`, `bb_add_signal`, `bb_get_state`, etc.) and persists state locally as JSON files under `.blackboard/<id>/state.json`. **It does NOT write to the Irys blockchain or a remote database.**
- **Local MCP & Demo Verification:** `test_real_mcp_tool_discovery_and_active_event_loop_safety`, `test_real_mcp_blackboard_persistence_a_through_g`, `test_mcp_failure_handling_test_h`, and `test_s3_storage_backend_and_durable_blackboard_recovery` verify local stdio MCP, demo store isolation, failure handling, and database-backed recovery.
