# Phase 5.1 Monitoring & Health — ProofStack AI
- `GET /health` & `GET /api/v1/health`: Fast liveness checks.
- `GET /api/v1/health/ready`: Checks runtime config, storage backend health, and PostgreSQL connectivity in `APP_ENV=production` without leaking secrets, DB URLs, or stack traces.
