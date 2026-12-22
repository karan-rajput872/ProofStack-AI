# Phase 9N Backup, Recovery & Rollback — ProofStack AI
- **Database:** Take a Neon branch/point-in-time snapshot before `alembic upgrade head`; use direct Neon URL for migrations and `-pooler` for runtime.
- **Object Storage:** SHA-256 checksums persisted in `research_sources.sha256_checksum` and `research_reports.content_hash` enable DB-to-S3 integrity reconciliation.
- **Rollback:** Promote previous immutable Vercel build, roll back Render deploy, and restore Neon branch snapshot if needed.
