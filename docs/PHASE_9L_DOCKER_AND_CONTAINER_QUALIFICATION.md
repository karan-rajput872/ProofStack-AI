# Phase 9L Docker & Container Qualification — ProofStack AI
- `backend/Dockerfile`: `python:3.12-slim-bookworm`, Node.js 20 LTS, pinned `@iqidis/blackboard-mcp@0.1.3`, non-root `appuser`, `uvicorn --proxy-headers`.
- `render.yaml`: Free Web Service targeting `/api/v1/health/ready`, zero hardcoded secrets.
- **Status:** Container build/run is **BLOCKED** locally (`docker` CLI not installed on this Windows host).
