# Phase 10J/10K/10N — Recovery Drill & Local Performance Baseline

**Date:** 2026-12-22

---

## 1. Isolated SQLite Backup & Restore Recovery Drill (`test_phase10_sqlite_backup_and_restore_recovery_drill`)

- Created a research session, uploaded a source document, executed a 6-agent demo run, and generated a Markdown report in an isolated primary directory (`primary.db` + `uploads/`).
- Recorded the original report download SHA-256 checksum.
- Copied `primary.db` and `uploads/` to an isolated `restored/` directory (`restored.db`), booted a fresh FastAPI application instance against `restored.db`, and verified:
  - Session retrieval (`GET /api/v1/research-sessions/{id}`) returned `200 OK` with intact title.
  - Report download (`GET /api/v1/reports/{id}/download`) returned `200 OK` with an identical SHA-256 checksum.

---

## 2. Local Latency & Concurrency Baseline (`test_phase10_latency_and_concurrency_baseline`)

Measured in-process via `TestClient` (4-worker `ThreadPoolExecutor` for 8 concurrent session creations; 10 sequential `/health` checks):

- `/health` p50 latency: **`11.89 ms`** (max: **`243.92 ms`**)
- Concurrent `POST /api/v1/research-sessions` p50 latency: **`149.62 ms`** (max: **`293.28 ms`**), 8/8 returned `201 Created`.

*Note: These are local SQLite + in-process ASGI measurements, not production network/PostgreSQL benchmarks.*
