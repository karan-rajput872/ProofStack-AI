# Phase 7A Repository Baseline — ProofStack AI
- **Python:** `3.12.15` (`backend/.venv/Scripts/python.exe`)
- **Node.js / npm:** `v24.19.0` / `11.17.0`
- **Alembic Current / Head:** `0007_phase51_platform (head)`
- **Config Check:** `.\.venv\Scripts\python.exe -m app.config_check` -> Exit code `0` (`CONFIG_CHECK=PASS`)
- **npm audit (`--omit=dev --audit-level=high`):** 2 vulnerabilities (`1 moderate, 1 high`) in Next.js's transitive `postcss <=8.5.22` (remediation requires breaking upgrade to `next@16.5.3`; documented in `PHASE_7B_SECURITY_AND_DEPENDENCY_AUDIT.md`).
- **External Tools:** `docker` and `psql` not installed; Chrome remote debugging (`DevToolsActivePort`) unavailable.
