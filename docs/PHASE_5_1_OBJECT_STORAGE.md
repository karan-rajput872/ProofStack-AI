# Phase 5.1 Object Storage — ProofStack AI
- **Adapters (`backend/app/services/storage_service.py`):** `LocalStorageBackend` (`STORAGE_BACKEND=local`) and `S3StorageBackend` (`STORAGE_BACKEND=s3` via `boto3`, compatible with Supabase Storage S3, Cloudflare R2, and AWS S3).
- **Ownership & Safety:** Object keys are server-generated (`sessions/<session_id>/<uuid><ext>`), traversal-guarded (`_safe_key`), and streamed/downloaded only after `Principal.workspace_id` ownership verification.
- **Verification:** `S3StorageBackend` save/retrieve/exists/metadata/delete/presigned-URL verified in `test_s3_storage_backend_and_durable_blackboard_recovery` (using an in-memory mock S3 client; real external bucket upload deferred until user approval).
