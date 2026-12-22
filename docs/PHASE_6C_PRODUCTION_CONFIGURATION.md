# Phase 6C Production Configuration — ProofStack AI
Run `.\.venv\Scripts\python.exe -m app.config_check` to validate configuration without printing secret values.
- **Backend Required in Production:** `APP_ENV=production`, `DATABASE_URL`, `AUTH_SECRET_KEY` (>=16 chars), `CORS_ALLOWED_ORIGINS` (HTTPS origins only), `STORAGE_BACKEND=s3`, `S3_BUCKET_NAME`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`.
- **Frontend Required:** `NEXT_PUBLIC_API_BASE_URL`, `NEXT_PUBLIC_EXECUTION_MODE` (`demo` or `live`).
