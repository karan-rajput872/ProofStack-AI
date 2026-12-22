# ProofStack AI — Phase 4 Test Strategy

1. **Backend Unit & Integration Tests (Pytest + SQLite + Mocked HTTP):**
   - `test_phase4_runs_and_verification.py`: `0006` migration upgrade/downgrade, `ResearchRun` lifecycle & invalid transitions, snapshot secret redaction, SSRF private-IP/scheme/redirect/size/timeout rejection, local document hash verification, and source-family clustering.
   - `test_phase4_reproducibility_and_reports.py`: 10-dimension evidence quality, `ClaimAssessment` history, run reproduction preserving historical runs, deterministic run comparison (added/removed/modified), Markdown/PDF/DOCX report generation & content verification, download authorization, and cross-workspace `404` isolation.
2. **PostgreSQL & Live LLM Qualification:**
   - Optional `TEST_POSTGRES_URL` test hook preserved; deterministic `demo` mode used for local tests; external limitations documented honestly.
3. **Frontend Tests (Vitest + RTL):**
   - Run history, `/research-runs/[runId]` detail rendering, source verification badges, run comparison, report generation/download controls, error/empty states, plus `tsc --noEmit` and `next build`.
