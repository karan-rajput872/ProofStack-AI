# ProofStack AI — Disaster Recovery & Backup Guide (Workstream I)

## 1. Local SQLite Backup & Verification
- **Create backup:** `powershell -ExecutionPolicy Bypass -File scripts\backup_database.ps1`
  - Verified on `backend\data\proofstack_dev.db`: created `4,247,552`-byte backup with SHA-256 manifest (`e3a4c6ccc3dfc46c50790374a3bc064904ad59a536d2838c518ceb0cebfdbcc7`).
- **Verify backup:** `powershell -ExecutionPolicy Bypass -File scripts\verify_backup.ps1 -BackupFile <path>`
- **Restore backup (requires explicit confirmation):** `powershell -ExecutionPolicy Bypass -File scripts\restore_database.ps1 -BackupFile <path> -TargetDb <dest> -ConfirmRestore`

## 2. Production PostgreSQL & S3 Recovery
- Use Neon point-in-time recovery / `pg_dump` + `pg_restore` for PostgreSQL.
- Enable S3 bucket versioning on Supabase Storage / AWS S3 to protect uploaded source documents and generated reports.
- Never run destructive Alembic downgrades in production without a verified pre-migration backup.
