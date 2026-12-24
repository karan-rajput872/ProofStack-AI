# Irys Datachain Architecture in ProofStack AI

ProofStack AI strictly separates three distinct persistence layers:

1. **Local Blackboard (`@iqidis/blackboard-mcp` + DB recovery):** Intermediate 6-agent coordination (`strategy`, `observation`, `analysis`, `gap` entries).
2. **Supabase S3-Compatible Object Storage:** Private user-uploaded source documents and generated Markdown/PDF/DOCX reports.
3. **Irys Datachain (`IrysStorageService` + `NodeIrysSdkAdapter`):** Explicitly user-approved, sanitized `research_execution_manifest` JSON payloads uploaded via `@irys/upload` + `@irys/upload-ethereum` (`backend/irys_bridge/upload.mjs`) and verified via `https://gateway.irys.xyz/<txId>` SHA-256 read-back.

Mock uploads (`MockIrysAdapter`) are tagged `is_mock=true` and `verification_result="MOCK_ONLY"`, never `VERIFIED`.
