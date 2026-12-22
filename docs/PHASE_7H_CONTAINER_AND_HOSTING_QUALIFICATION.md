# Phase 7H Container & Hosting Qualification — ProofStack AI
- `backend/Dockerfile` (`python:3.12-slim-bookworm`, Node.js 20 LTS, pinned `@iqidis/blackboard-mcp@0.1.3`, non-root `appuser`, `uvicorn --proxy-headers`) and `render.yaml` verified against static artifact tests (`test_deployment_artifacts_exist_and_have_no_reload_or_secrets`).
- **Status:** Container build/run is **BLOCKED** locally (`docker` CLI not installed).
