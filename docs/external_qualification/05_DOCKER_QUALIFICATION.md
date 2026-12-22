# Workstream F — Docker Build & Runtime Qualification

**Status:** `BLOCKED — CONTAINER RUNTIME NOT INSTALLED`

- **Qualification Script:** [qualify_docker.ps1](file:///c:/Users/KIIT/OneDrive/Documents/Antigarvity%20Projets/ProofStack-AI/scripts/qualify_docker.ps1)
- **Observed Run:** Exited `2` (`BLOCKED — CONTAINER RUNTIME NOT INSTALLED (docker and podman not found)`).
- **Static Review:** `backend/Dockerfile` uses `python:3.12-slim-bookworm`, Node.js 20 LTS, `@iqidis/blackboard-mcp@0.1.3`, non-root `appuser`, and `uvicorn` without `--reload`.
- **How to Unblock:** Install Docker Desktop and run `powershell -ExecutionPolicy Bypass -File scripts\qualify_docker.ps1`.
