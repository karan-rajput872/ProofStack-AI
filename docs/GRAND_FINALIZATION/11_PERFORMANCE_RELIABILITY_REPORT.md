# Workstream 11 — Performance, Concurrency & Reliability

**Status:** `LOCALLY VERIFIED`

- Local ASGI `TestClient` measurements (`test_phase10_latency_and_concurrency_baseline`):
  - `/health` p50: **`11.89 ms`** (max: **`243.92 ms`**)
  - Concurrent `POST /api/v1/research-sessions` (4 workers, 8 requests) p50: **`149.62 ms`** (max: **`293.28 ms`**), 8/8 `201 Created`.
- Concurrent report generation (`markdown`, `pdf`, `docx` in parallel via `ThreadPoolExecutor(max_workers=3)`) verified `201 Created` (`test_prompt_injection_in_upload_and_concurrent_reports`).
- Partial agent failure isolation, storage outage fail-closed behavior, and transaction rollback verified.
