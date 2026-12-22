# Workstream 1 — Architecture & Application Integrity

**Status:** `LOCALLY VERIFIED`

- Verified layered architecture: Next.js UI → typed API client → FastAPI v1 routers → domain services (`ingestion_service`, `execution_service`, `claim_intelligence_service`, `research_discovery_service`, `report_service`, `auth_service`) → SQLAlchemy 2 ORM repositories → SQLite / PostgreSQL-compatible schema (`0001`–`0007`).
- External integrations remain strictly isolated behind adapters (`irys_adapter.py`, `llm_provider.py`, `storage_service.py`, `source_verification_service.py`).
- End-to-end 23-step user journey verified across backend integration tests (`test_phase6_e2e_qualification.py`, `test_phase10_qualification.py`, `test_grand_finalization.py`) and Chromium browser E2E (`proofstack.spec.ts`, `workspace-isolation.spec.ts`, `uploads-and-errors.spec.ts`).
