# Phase 2D — Document Ingestion & Evidence Intelligence Pipeline

## 1. Upload Validation & Storage
- **Supported Formats:** `.pdf`, `.docx`, `.txt`, `.csv`.
- **Validation (`backend/app/services/extraction_service.py`):** Checks extension, MIME type, non-empty payload, configurable max upload size (`10 MB` default), filename sanitization, and magic bytes (`%PDF-` for PDF, `PK` for DOCX).
- **Storage (`backend/app/services/storage_service.py`):** `LocalStorageBackend` stores files outside public frontend directories under `data/uploads/<session_id>/<uuid>.<ext>` with SHA-256 checksums recorded in `research_sources`.

## 2. Extraction & Provenance
- **PDF (`pypdf`):** Preserves `page_number` and `Page N` section references; empty/scanned pages trigger explicit OCR limitation warnings without silently discarding pages.
- **DOCX (`python-docx`):** Extracts paragraphs with heading-based `section_reference` and table rows.
- **TXT:** UTF-8/Latin-1 decoding with paragraph offsets (`char_start`, `char_end`).
- **CSV:** Header validation and row-level structured extraction (`CSV Row N`).
- Every extracted segment creates an `EvidenceRecord` with `content_hash`, `extraction_method`, and `provenance_metadata`.

## 3. API Endpoints
- `POST /api/v1/research-sessions/{session_id}/sources`
- `GET /api/v1/research-sessions/{session_id}/sources`
- `GET /api/v1/research-sessions/{session_id}/evidence`
- `GET /api/v1/research-sessions/{session_id}/claims`
- `GET /api/v1/research-sessions/{session_id}/contradictions`
- `GET /api/v1/research-sessions/{session_id}/gaps`
