# Environment Variable Reference (Phase 10)

| Variable | Required In Production | Purpose |
|---|---|---|
| `APP_ENV` | Yes (`production`) | Enables strict production runtime validation |
| `EXECUTION_MODE` | Yes (`demo` or `live`) | Selects deterministic demo or live LLM execution |
| `DATABASE_URL` | Yes | PostgreSQL connection string (`postgresql+psycopg://...`) |
| `AUTH_SECRET_KEY` | Yes | HS256 JWT signing secret (min 32 characters) |
| `STORAGE_BACKEND` | Yes (`s3`) | `local` (dev) or `s3` (production) |
| `S3_BUCKET_NAME` / `S3_ENDPOINT_URL` / `S3_REGION` | When `STORAGE_BACKEND=s3` | S3-compatible bucket, endpoint, and region |
| `S3_ACCESS_KEY_ID` / `S3_SECRET_ACCESS_KEY` | When `STORAGE_BACKEND=s3` | S3 credentials |
| `CORS_ALLOWED_ORIGINS` | Yes | Comma-separated allowed frontend origins |
| `NEXT_PUBLIC_API_BASE_URL` | Yes (Frontend) | Public FastAPI backend URL |
| `IRYS_INTEGRATION_MODE` | Optional | `unconfigured` or `mcp` |
| `OPENAI_API_KEY` / `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` | When `EXECUTION_MODE=live` | Live LLM provider credentials |
