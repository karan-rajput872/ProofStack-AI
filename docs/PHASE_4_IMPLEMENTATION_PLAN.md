# ProofStack AI — Phase 4 Implementation Plan

**Date:** 2026-12-21
**Scope:** Checkpoints 4A through 4F — Research Run Management, Source Verification, Evidence Quality Intelligence, Reproducibility & Comparison, Structured Reporting (MD/PDF/DOCX), and Frontend Integration.

---

## 1. Baseline & Architecture Assessment
- **Verified Baseline (Phase 3.1):** Backend `41 passed, 1 skipped`, Frontend `7 passed`, TypeScript `0` errors, `next build` `7/7` pages, Alembic `0005_phase3d_discovery (head)`.
- **Existing Reusable Components:** `ResearchExecution`, `ExecutionEvent`, `ResearchSource`, `EvidenceRecord`, `ResearchClaim`, `ClaimAssessment`, `KnowledgeGraphSyncService`, `IrysAdapter`, `LLMProvider`, `LocalStorageBackend`, `python-docx` (already installed for DOCX export).
- **New Dependency Decision:** Add `fpdf2>=2.8.0,<3.0.0` (pure-Python, zero C/GTK system dependencies on Windows) to `backend/requirements.txt` for Phase 4E PDF report export; `python-docx` is already installed for DOCX export; Markdown is stdlib.

---

## 2. Database Schema Extension (`0006_phase4_reproducibility_reporting.py`)
Minimal, focused tables revising `0005_phase3d_discovery`:
1. **`research_runs`:** First-class run lifecycle (`queued` -> `running` -> `completed` | `failed` | `cancelled`), `run_number`, `execution_id` (nullable FK to `research_executions`), immutable `configuration_snapshot` / `agent_configuration_snapshot` / `provider_configuration_snapshot` (secrets redacted), `source_manifest`, `result_manifest`, `reproducibility_status`, `duration_ms`.
2. **`source_verifications`:** Versioned verification history per `ResearchSource` (`pending`, `verified`, `partially_verified`, `unavailable`, `invalid`, `requires_review`, `not_applicable`), SSRF-safe URL validation results, `content_hash`, `canonical_url`, `publisher`, `publication_date`, `verification_version`.
3. **`research_run_comparisons`:** Deterministic diff records between two runs (`added`, `removed`, `modified`, `unchanged` across sources, claims, contradictions, gaps, and configuration).
4. **`research_reports`:** Versioned report metadata (`report_type`, `report_format`, `report_version`, `content_hash`, `storage_reference`, `status`, `run_id`).

---

## 3. Sequential Checkpoints (4A–4F)
- **4A:** `ResearchRun` model, `ResearchRunService` + state machine, secret-redacted snapshots, integration with `ResearchExecutionService`, and `/research-runs` APIs.
- **4B:** `SourceVerification` model, SSRF-safe URL validator (blocking localhost/private IPs/`javascript:`/`file:`/`data:`, redirect/size/timeout limits), local document provenance & source-family clustering.
- **4C:** Explainable 10-dimension evidence-quality evaluation extending `ClaimEvidenceService` and `ClaimAssessment` with human-readable & machine-readable explanations and audit history.
- **4D:** Reproducibility manifest, controlled run reproduction (`POST /research-runs/{run_id}/reproduce`), and deterministic run comparison (`POST /research-runs/compare`).
- **4E:** `ReportGenerationService` supporting all 7 report types in Markdown, PDF (`fpdf2`), and DOCX (`python-docx`) with SHA-256 hashes, safe filenames, and authorized downloads.
- **4F:** Frontend `/research-runs/[runId]` detail page, Run History & Comparison UI, Source Verification badges, Report Center, Dashboard run metrics, Vitest tests, `tsc`, and `next build`.
