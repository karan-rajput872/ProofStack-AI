# Phase 4.1 Acceptance Audit Plan — ProofStack AI

## 1. Audit Scope
Independent verification and targeted hardening of Phase 4A–4F:
- **4A:** `ResearchRun` lifecycle, snapshot integrity, secret redaction, and `ResearchExecutionService` integration.
- **4B:** SSRF-safe URL verification (`url_verification_service.py`), local SHA-256 provenance, and source-family clustering (`source_verification_service.py`).
- **4C:** 10-dimension explainable evidence quality (`claim_intelligence_service.py`).
- **4D:** Reproducibility manifests, controlled replay, and deterministic run comparison (`research_run_service.py`).
- **4E:** Multi-format report generation (`.md`, `.pdf`, `.docx`) and authorized downloads (`report_generation_service.py`, `reports.py`).
- **4F:** Frontend `/research-runs/[runId]`, `/research`, `/dashboard`, and `api.ts`.
- **Database & Cross-Phase:** Migration `0006_phase4_repro_reports`, workspace isolation, and Phase 1–3.1 regression.

## 2. Recorded Baseline (Pre-Remediation)
- **Alembic:** `0006_phase4_repro_reports (head)`
- **Backend (`pytest -v`):** `47 passed, 1 skipped, 19 warnings in 186.78s` (exit code `0`; `test_postgres_integration_when_configured` skipped because `TEST_POSTGRES_URL` is unset).
- **Frontend (`tsc --noEmit`):** 0 errors (exit code `0`).
- **Frontend (`vitest run`):** `8 passed (8)` in `19.90s` (exit code `0`).
- **Frontend (`next build`):** Compiled in `18.0s` (`7/7` static pages + `/research-runs/[runId]`) after clearing stale OneDrive `.next` directory (without clearing `.next`, OneDrive triggered `EINVAL: invalid argument, readlink` on `app-path-routes-manifest.json`).

## 3. Initial Audit Findings & Remediation Priorities
1. **P1 — SSRF Streaming & Parsing Hardening (`url_verification_service.py`):**
   - `http_client.get(...)` buffers the entire response before slicing `_MAX_REMOTE_BYTES`; must stream chunks and abort immediately if > 2 MB.
   - `validate_public_url` does not reject ASCII control characters, malformed/out-of-range ports (`ValueError`), IPv4-mapped IPv6 (`::ffff:127.0.0.1`), or relative redirect `Location` headers (`urljoin`).
   - DNS rebinding TOCTOU caveat must be documented (or mitigated via conservative validation).
2. **P1 — Recursive Secret Redaction Coverage (`research_run_service.py`):**
   - `_SENSITIVE_KEY_TOKENS` currently misses `bearer`, `database_url`, `connection_string`, `dsn`, and secret-shaped string values (`Bearer ...`, `postgresql://user:pass@...`).
3. **P2 — Report Comparison & Filename Sanitization (`report_generation_service.py`):**
   - `research_run_comparison_report` ignores `compare_run_id` when selecting which `ResearchRunComparison` to render.
   - `Content-Disposition` filename should be explicitly sanitized against path separators/quotes/newlines.
4. **P2 — Test Coverage Expansion:**
   - Expand backend tests for: streaming >2 MB abort, IPv4-mapped IPv6 & control-char URLs, invalid port, relative/loop redirects, `bearer`/`database_url`/`connection_string` nested redaction, all 7 report types, run comparison edge cases, and invalid run state transitions.
   - Expand frontend Vitest tests for: run comparison, source verification, report export, and error/empty states.

## 4. External Dependencies & Known Limitations
- Local PostgreSQL (`psql`/`pg_isready`), live external LLM API keys, and interactive Chrome DevTools click-through are unavailable on this host.
