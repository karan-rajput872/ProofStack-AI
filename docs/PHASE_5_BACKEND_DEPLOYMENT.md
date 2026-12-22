# Phase 5 Backend Deployment Readiness — ProofStack AI

- **Entry Point:** `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers` (defined in `backend/Dockerfile`, no `--reload`).
- **Container Image:** `python:3.12-slim-bookworm` + Node.js 20 LTS (for `@iqidis/blackboard-mcp`) running as non-root `appuser`.
- **Health Endpoints:**
  - `GET /health` and `GET /api/v1/health`: Fast liveness probes.
  - `GET /api/v1/health/ready`: Readiness probe returning `200` when storage & runtime config are valid (and PostgreSQL is operational when `APP_ENV=production`), or `503` otherwise. Optional LLM absence in `demo` mode does not fail readiness.
- **Blueprint:** `render.yaml` configured for Render Free Web Service with `healthCheckPath: /api/v1/health/ready` and zero hardcoded secrets.
