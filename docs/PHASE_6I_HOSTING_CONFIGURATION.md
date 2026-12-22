# Phase 6I Hosting Configuration — ProofStack AI
- **`backend/Dockerfile`:** `python:3.12-slim-bookworm`, Node.js 20 LTS, pinned `@iqidis/blackboard-mcp@0.1.3`, non-root `appuser`, `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers`.
- **`render.yaml`:** `rootDir: backend`, `dockerfilePath: ./Dockerfile`, `plan: free`, `healthCheckPath: /api/v1/health/ready`, zero hardcoded secrets.
- **Status:** `docker` CLI is not installed on this Windows host, so container build/run is **BLOCKED** locally.
