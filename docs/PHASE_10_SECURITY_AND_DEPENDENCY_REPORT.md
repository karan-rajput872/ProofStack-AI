# Phase 10C/10D — Security, API Contract & Dependency Governance Report

**Date:** 2026-12-22

---

## 1. Frontend Dependency & Vulnerability Audit

- `npm audit --omit=dev`: **0 vulnerabilities** (exit code `0`) — production runtime bundle has zero known high/critical advisories.
- `npm audit` (all dependencies, including dev/test): **5 vulnerabilities** (`1` moderate, `2` high, `2` critical) in dev/test-only packages (`@vitest/mocker`, `tinypool`, `parse5`, `jsdom`, `vitest`). Remediation requires breaking major upgrades (`vitest@5.1.2`, `jsdom@31.3.0`) and is deferred out of Phase 10 to preserve Vitest compatibility.

---

## 2. Security & API Contract Verification (`tests/test_phase10_qualification.py`)

- **API Payload Contracts:** Verified `/health` (`200`), `/api/v1/health/ready` (`200` in dev, `503` in production without Postgres/S3), `/api/v1/system/status`, `/api/v1/auth/guest`, `/api/v1/research-sessions`, `/sources`, `/runs`.
- **Report SHA-256 Integrity:** Verified Markdown, PDF (`%PDF-`), and DOCX (`PK`) report generation and downloads match `content_hash` and `X-Content-SHA256` headers.
- **Cross-Workspace Isolation:** Verified Guest B receives `404` when requesting Guest A's runs or report downloads.
- **Deprecation Warning Fix:** Updated `backend/app/services/ingestion_service.py` line 143 from `status.HTTP_422_UNPROCESSABLE_ENTITY` to `status.HTTP_422_UNPROCESSABLE_CONTENT`.
- **Security Headers (`frontend/next.config.ts`):** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Permissions-Policy` remain active.
