# Phase 5 Storage & File Persistence Readiness — ProofStack AI

- `LocalStorageBackend` (`backend/app/services/storage_service.py`) enforces path-traversal protection (`_safe_resolve`), SHA-256 checksums, and 10 MB upload limits (`max_upload_size_bytes`).
- **Deployment Limitation:** On ephemeral container platforms (e.g., Render Free Web Service), local disk files in `data/uploads` and `.blackboard` are wiped when the container restarts or spins down after 15 minutes of inactivity.
- **Recommended Production Path:** Implement an S3-compatible `StorageBackend` targeting **Supabase Storage Free Tier** (1 GB, no credit card) or **Cloudflare R2** (10 GB, credit card required) before relying on long-term public file persistence.
