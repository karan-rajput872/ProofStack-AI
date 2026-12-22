# Phase 9K Observability & Operations — ProofStack AI
- **Endpoints:** `/health`, `/api/v1/health` (liveness), `/api/v1/health/ready` (readiness returning `200`/`503` without exposing secrets/DB URLs), and `/api/v1/system/status`.
- **Tracing:** `X-Request-ID` generated when absent and preserved when provided (`test_concurrent_guest_creation_and_request_id_propagation`).
- **Logging:** Secret-free structured stdout logging (`app/core/logging.py`).
