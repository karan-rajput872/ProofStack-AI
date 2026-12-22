# Phase 5 Environment Configuration — ProofStack AI

## Backend Environment Variables (`backend/.env.example`)
- `APP_ENV`: `development` | `test` | `production` (production enforces `DATABASE_URL` and warns on `localhost` CORS)
- `EXECUTION_MODE`: `demo` | `live` (`live` requires a real `GEMINI_API_KEY`, `OPENAI_API_KEY`, or `ANTHROPIC_API_KEY`)
- `DATABASE_URL`: PostgreSQL URL (`postgresql+psycopg://...`)
- `CORS_ALLOWED_ORIGINS`: Comma-separated HTTPS origins (wildcard `*` rejected; `localhost` flagged in `production`)
- `IRYS_INTEGRATION_MODE`: `unconfigured` | `mcp_stdio` | `python_pkg` | `cli`
- `IRYS_BLACKBOARD_DIR`: Directory for local Blackboard JSON state

## Frontend Environment Variables (`frontend/.env.example`)
- `NEXT_PUBLIC_API_BASE_URL`: Deployed backend HTTPS URL (no trailing slash)
- `NEXT_PUBLIC_EXECUTION_MODE`: `demo` or `live`

## Security Rules
- Never place LLM API keys, `DATABASE_URL`, or signing secrets in `NEXT_PUBLIC_*`.
- `Settings.validate_runtime()` never prints or logs secret values.
