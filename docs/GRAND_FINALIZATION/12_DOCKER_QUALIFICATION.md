# Workstream 12 — Docker & Reproducible Environment

**Status:** `BLOCKED` (`docker` / `podman` CLI not installed on host)

- Inspected `backend/Dockerfile` (`python:3.12-slim-bookworm`, Node.js 20 LTS, `@iqidis/blackboard-mcp@0.1.3`, non-root `appuser`, `uvicorn` on `${PORT:-8000}` without `--reload`).
- `docker` and `podman` are not installed on this Windows host, so live image build and container runtime execution are **BLOCKED**.
- **Prerequisite to Unblock:** Install Docker Desktop and run `docker build -t proofstack-backend ./backend`.
