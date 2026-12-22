# Phase 5.1 Blackboard Persistence — ProofStack AI
- **Durable Store (`blackboard_states`):** `DemoBlackboardStore._save` persists entries and signals to `BlackboardStateRecord` in SQLite/PostgreSQL; `DemoBlackboardStore._load` restores `state.json` from `BlackboardStateRecord` automatically if the local file is missing (e.g., after Render container restart).
- **Truthfulness:** Local JSON and DB-backed Blackboard state are application-managed persistence, **not** on-chain Irys blockchain writes.
- **Verification:** Ephemeral disk wipe + automatic DB recovery verified in `test_s3_storage_backend_and_durable_blackboard_recovery`.
