# Phase 7M Demo Recovery — ProofStack AI
- Each **Enter Demo** click creates a fresh, isolated `guest-*` workspace without touching any other visitor's data.
- Clicking **Log out** revokes the current `auth_sessions` token and resets the UI cleanly for a fresh guest session.
- If local `.blackboard` JSON files are removed, `DemoBlackboardStore._load` restores entries/signals from `blackboard_states`.
