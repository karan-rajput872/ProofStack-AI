"""Document ingestion and evidence provenance service."""

from __future__ import annotations

import hashlib

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.integrations.irys_adapter import IrysAdapter
from app.models.research import (
    ClaimEvidenceLink,
    ContradictionRecord,
    EvidenceRecord,
    ResearchClaim,
    ResearchGap,
    ResearchSession,
    ResearchSource,
)
from app.repositories.research_session_repo import ResearchSessionRepository
from app.schemas.source_evidence import (
    ContradictionResponse,
    EvidenceRecordResponse,
    ResearchClaimResponse,
    ResearchGapResponse,
    ResearchSourceResponse,
)
from app.services.extraction_service import extract_document_segments, validate_upload
from app.services.storage_service import build_storage_backend


class IngestionService:
    """Handles upload validation, storage, text extraction, and evidence provenance."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self._db = db
        self._settings = settings
        self._session_repo = ResearchSessionRepository(db)
        self._storage = build_storage_backend(settings)

    def _get_owned_session(self, workspace_id: str, session_id: str) -> ResearchSession:
        session_obj = self._session_repo.get_for_workspace(session_id, workspace_id)
        if session_obj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Research session not found.",
            )
        return session_obj

    def ingest_upload(
        self,
        workspace_id: str,
        session_id: str,
        filename: str,
        content_type: str | None,
        data: bytes,
    ) -> ResearchSourceResponse:
        session_obj = self._get_owned_session(workspace_id, session_id)

        try:
            cleaned_name, ext, mime = validate_upload(
                filename, content_type, data, self._settings.max_upload_size_bytes
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        checksum = hashlib.sha256(data).hexdigest()
        stored = self._storage.save(session_id, ext, data)

        source = ResearchSource(
            session_id=session_id,
            original_filename=cleaned_name,
            normalized_filename=cleaned_name.lower(),
            mime_type=mime,
            file_size_bytes=stored.size_bytes,
            sha256_checksum=checksum,
            source_type="uploaded_document",
            storage_backend=stored.storage_backend,
            storage_reference=stored.storage_reference,
            ingestion_status="processing",
        )
        self._db.add(source)
        self._db.commit()
        self._db.refresh(source)

        warnings: list[str] = []
        try:
            outcome = extract_document_segments(ext, data)
            warnings = outcome.warnings
            for seg in outcome.segments:
                content_hash = hashlib.sha256(seg.normalized_text.encode("utf-8")).hexdigest()
                ev = EvidenceRecord(
                    session_id=session_id,
                    source_id=source.id,
                    evidence_type="extracted_passage",
                    text=seg.text,
                    normalized_text=seg.normalized_text,
                    page_number=seg.page_number,
                    section_reference=seg.section_reference,
                    char_start=seg.char_start,
                    char_end=seg.char_end,
                    content_hash=content_hash,
                    extraction_method=seg.extraction_method,
                    confidence=0.9,
                    provenance_metadata={
                        "original_filename": cleaned_name,
                        "sha256_checksum": checksum,
                    },
                )
                self._db.add(ev)

            source.ingestion_status = outcome.status
            if warnings:
                source.error_message = "; ".join(warnings)
            self._db.commit()

            # Register document on Blackboard if one is already attached
            if session_obj.irys_blackboard_id and outcome.segments:
                try:
                    full_text = "\n\n".join(s.text for s in outcome.segments)
                    IrysAdapter(self._settings).register_document(
                        session_obj.irys_blackboard_id,
                        cleaned_name,
                        full_text,
                        mode=session_obj.execution_mode,
                    )
                except Exception:
                    pass
        except ValueError as exc:
            source.ingestion_status = "failed"
            source.error_message = str(exc)
            self._db.commit()
            try:
                self._storage.delete(stored.storage_reference)
            except Exception:
                pass
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc

        ev_count = int(
            self._db.scalar(
                select(func.count())
                .select_from(EvidenceRecord)
                .where(EvidenceRecord.source_id == source.id)
            )
            or 0
        )

        return ResearchSourceResponse(
            id=source.id,
            session_id=source.session_id,
            original_filename=source.original_filename,
            normalized_filename=source.normalized_filename,
            mime_type=source.mime_type,
            file_size_bytes=source.file_size_bytes,
            sha256_checksum=source.sha256_checksum,
            source_type=source.source_type,
            storage_backend=source.storage_backend,
            ingestion_status=source.ingestion_status,
            error_message=source.error_message,
            evidence_count=ev_count,
            warnings=warnings,
            created_at=source.created_at,
        )

    def list_sources(
        self, workspace_id: str, session_id: str
    ) -> list[ResearchSourceResponse]:
        self._get_owned_session(workspace_id, session_id)
        sources = list(
            self._db.scalars(
                select(ResearchSource)
                .where(ResearchSource.session_id == session_id)
                .order_by(ResearchSource.created_at.desc())
            ).all()
        )
        results: list[ResearchSourceResponse] = []
        for s in sources:
            ev_count = int(
                self._db.scalar(
                    select(func.count())
                    .select_from(EvidenceRecord)
                    .where(EvidenceRecord.source_id == s.id)
                )
                or 0
            )
            results.append(
                ResearchSourceResponse(
                    id=s.id,
                    session_id=s.session_id,
                    original_filename=s.original_filename,
                    normalized_filename=s.normalized_filename,
                    mime_type=s.mime_type,
                    file_size_bytes=s.file_size_bytes,
                    sha256_checksum=s.sha256_checksum,
                    source_type=s.source_type,
                    storage_backend=s.storage_backend,
                    ingestion_status=s.ingestion_status,
                    error_message=s.error_message,
                    evidence_count=ev_count,
                    created_at=s.created_at,
                )
            )
        return results

    def list_evidence(
        self, workspace_id: str, session_id: str
    ) -> list[EvidenceRecordResponse]:
        self._get_owned_session(workspace_id, session_id)
        sources = {
            s.id: s.original_filename
            for s in self._db.scalars(
                select(ResearchSource).where(ResearchSource.session_id == session_id)
            ).all()
        }
        rows = list(
            self._db.scalars(
                select(EvidenceRecord)
                .where(EvidenceRecord.session_id == session_id)
                .order_by(EvidenceRecord.created_at.asc())
            ).all()
        )
        return [
            EvidenceRecordResponse(
                id=r.id,
                session_id=r.session_id,
                source_id=r.source_id,
                source_filename=sources.get(r.source_id),
                evidence_type=r.evidence_type,
                text=r.text,
                page_number=r.page_number,
                section_reference=r.section_reference,
                char_start=r.char_start,
                char_end=r.char_end,
                content_hash=r.content_hash,
                extraction_method=r.extraction_method,
                confidence=r.confidence,
                provenance_metadata=r.provenance_metadata,
                created_at=r.created_at,
            )
            for r in rows
        ]

    def list_claims(
        self, workspace_id: str, session_id: str
    ) -> list[ResearchClaimResponse]:
        self._get_owned_session(workspace_id, session_id)
        claims = list(
            self._db.scalars(
                select(ResearchClaim)
                .where(ResearchClaim.session_id == session_id)
                .order_by(ResearchClaim.created_at.asc())
            ).all()
        )
        out: list[ResearchClaimResponse] = []
        for c in claims:
            ev_ids = list(
                self._db.scalars(
                    select(ClaimEvidenceLink.evidence_id).where(
                        ClaimEvidenceLink.claim_id == c.id
                    )
                ).all()
            )
            out.append(
                ResearchClaimResponse(
                    id=c.id,
                    session_id=c.session_id,
                    execution_id=c.execution_id,
                    claim_text=c.claim_text,
                    claim_type=c.claim_type,
                    verification_status=c.verification_status,
                    confidence=c.confidence,
                    evidence_ids=ev_ids,
                    created_at=c.created_at,
                )
            )
        return out

    def list_contradictions(
        self, workspace_id: str, session_id: str
    ) -> list[ContradictionResponse]:
        self._get_owned_session(workspace_id, session_id)
        rows = list(
            self._db.scalars(
                select(ContradictionRecord)
                .where(ContradictionRecord.session_id == session_id)
                .order_by(ContradictionRecord.created_at.asc())
            ).all()
        )
        return [
            ContradictionResponse(
                id=r.id,
                session_id=r.session_id,
                execution_id=r.execution_id,
                evidence_a_id=r.evidence_a_id,
                evidence_b_id=r.evidence_b_id,
                reason=r.reason,
                temporal_or_scope_note=r.temporal_or_scope_note,
                status=r.status,
                created_at=r.created_at,
            )
            for r in rows
        ]

    def list_gaps(
        self, workspace_id: str, session_id: str
    ) -> list[ResearchGapResponse]:
        self._get_owned_session(workspace_id, session_id)
        rows = list(
            self._db.scalars(
                select(ResearchGap)
                .where(ResearchGap.session_id == session_id)
                .order_by(ResearchGap.created_at.asc())
            ).all()
        )
        return [
            ResearchGapResponse(
                id=r.id,
                session_id=r.session_id,
                execution_id=r.execution_id,
                gap_type=r.gap_type,
                description=r.description,
                severity=r.severity,
                status=r.status,
                created_at=r.created_at,
            )
            for r in rows
        ]
