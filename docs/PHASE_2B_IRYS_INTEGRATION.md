# Phase 2B — Genuine Irys Blackboard Integration

## 1. Inspected Official Implementation
- **Package:** `@iqidis/blackboard-mcp` (`dl1683/irys-stateful-swarms/packages/blackboard-mcp`)
- **Transport:** MCP over stdio (`mcp` Python SDK `stdio_client` + `ClientSession`)
- **Output Mode:** Launching with `BLACKBOARD_MCP_OUTPUT=json` and `CLAUDE_PROJECT_DIR=<irys_blackboard_dir>` returns structured JSON payloads and persists state locally at `.blackboard/<bb_id>/state.json`.
- **14 Native Tools Verified:** `bb_create`, `bb_add_document`, `bb_add_entries`, `bb_add_signal`, `bb_get_state`, `bb_mark_read`, `bb_search`, `bb_convergence`, `bb_synthesis`, `bb_iterate`, `bb_snapshot`, `bb_list`, `bb_diagram`, `bb_export`.

## 2. Application Mapping (`backend/app/integrations/irys_adapter.py`)
- `initialize_blackboard()` -> `bb_create`
- `register_document()` -> `bb_add_document`
- `write_entry()` -> `bb_add_entries` (maps ProofStack entry types to native `observation`/`analysis`/`calculation`/`strategy`/`gap` + `proofstack:<type>` tag)
- `track_signal()` -> `bb_add_signal`
- `retrieve_state()` -> `bb_get_state`
- `search_entries()` -> `bb_search`
- `get_convergence()` -> `bb_convergence`

## 3. Persistence & Integrity Guarantees
- **What is persisted:** Entries, signals, document registrations, and contradiction/disputed states in local JSON (`state.json`).
- **What is NOT claimed:** No blockchain, on-chain, or decentralized Irys datachain storage is claimed or performed by `@iqidis/blackboard-mcp`.
- **Demo vs Live:** Demo mode uses an isolated `DemoBlackboardStore` under `.blackboard/demo/` and never reports `mcp_stdio` mode.
