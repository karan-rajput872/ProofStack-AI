# Phase 5.1 Container & Hosting Readiness — ProofStack AI
- **`backend/Dockerfile`:** `python:3.12-slim-bookworm` + Node.js 20 LTS + pinned `@iqidis/blackboard-mcp@0.1.3` installed at build time; non-root `appuser`; `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers`.
- **`render.yaml`:** Free Web Service targeting `/api/v1/health/ready`, `APP_ENV=production`, zero hardcoded secrets.
- **Local Container Status:** `docker` CLI is not installed on this Windows host, so container image build/run was not executed locally.
