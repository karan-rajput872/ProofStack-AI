"""Phase 4B Source verification, provenance validation, and source-family clustering service."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import re

from fastapi import HTTPException, status
import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.reproducibility import SourceVerification
from app.models.research import ResearchSession, ResearchSource
from app.repositories.research_session_repo import ResearchSessionRepository
from app.schemas.reproducibility import (
    SessionSourceVerificationSummaryResponse,
    SourceFamilySummary,
    SourceUrlRegisterRequest,
    SourceVerificationRequest,
    SourceVerificationResponse,
)
from app.services.storage_service import build_storage_backend
from app.services.url_verification_service import validate_public_url, verify_url_target


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _compute_family_key(
    *,
    content_hash: str | None,
    domain: str | None,
    canonical_url: str | None,
    filename: str | None,
) -> str:
    if content_hash:
        return f"sha256:{content_hash[:16]}"
    if domain:
        return f"domain:{domain.lower()}"
    if canonical_url:
        return f"url:{hashlib.sha256(canonical_url.encode('utf-8')).hexdigest()[:16]}"
    norm = re.sub(r"[^a-z0-9]+", "_", (filename or "unknown").lower()).strip("_")
    return f"name:{norm[:32]}"


def _to_verification_response(v: SourceVerification) -> SourceVerificationResponse:
    return SourceVerificationResponse(
        id=v.id,
        workspace_id=v.workspace_id,
        research_session_id=v.research_session_id,
        source_id=v.source_id,
        research_run_id=v.research_run_id,
        verification_version=v.verification_version,
        verification_status=v.verification_status,
        verification_method=v.verification_method,
        original_url=v.original_url,
        canonical_url=v.canonical_url,
        content_hash=v.content_hash,
        domain=v.domain,
        author_or_publisher=v.author_or_publisher,
        publication_date=v.publication_date,
        mime_type=v.mime_type,
        http_status=v.http_status,
        redirect_count=v.redirect_count,
        source_family_key=v.source_family_key,
        metadata_validation_result=v.metadata_validation_result,
        verification_error=v.verification_error,
        retrieved_at=v.retrieved_at,
        verified_at=v.verified_at,
        created_at=v.created_at,
    )


class SourceVerificationService:
    """Verifies local and external URL sources with versioned audit records and family clustering."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self._db = db
        self._settings = settings
        self._session_repo = ResearchSessionRepository(db)
        self._storage = build_storage_backend(settings)

    def _require_session(self, workspace_id: str, session_id: str) -> ResearchSession:
        session_obj = self._session_repo.get_for_workspace(session_id, workspace_id)
        if session_obj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Research session not found.",
            )
        return session_obj

    def _require_source(self, workspace_id: str, source_id: str) -> ResearchSource:
        src = self._db.get(ResearchSource, source_id)
        if src is None:
            raise HTTPException(status_code=404, detail="Research source not found.")
        self._require_session(workspace_id, src.session_id)
        return src

    def register_url_source(
        self,
        workspace_id: str,
        session_id: str,
        payload: SourceUrlRegisterRequest,
        *,
        http_client: httpx.Client | None = None,
    ) -> SourceVerificationResponse:
        self._require_session(workspace_id, session_id)
        ok, canonical, domain, err = validate_public_url(payload.url)
        if not ok:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=err or "URL failed SSRF validation.",
            )

        url_hash = hashlib.sha256((canonical or payload.url).encode("utf-8")).hexdigest()
        title = (payload.title or domain or "external_url")[:240]
        src = ResearchSource(
            session_id=session_id,
            original_filename=title,
            normalized_filename=re.sub(r"[^a-zA-Z0-9._-]+", "_", title),
            mime_type="text/html",
            file_size_bytes=0,
            sha256_checksum=url_hash,
            source_type="external_url",
            storage_backend="external_url",
            storage_reference=canonical or payload.url,
            ingestion_status="registered",
        )
        self._db.add(src)
        self._db.commit()
        self._db.refresh(src)

        return self.verify_source(
            workspace_id,
            src.id,
            SourceVerificationRequest(
                research_run_id=payload.research_run_id,
                author_or_publisher=payload.author_or_publisher,
                publication_date=payload.publication_date,
                fetch_remote=payload.fetch_remote,
            ),
            http_client=http_client,
        )

    def verify_source(
        self,
        workspace_id: str,
        source_id: str,
        payload: SourceVerificationRequest | None = None,
        *,
        http_client: httpx.Client | None = None,
    ) -> SourceVerificationResponse:
        req = payload or SourceVerificationRequest()
        src = self._require_source(workspace_id, source_id)
        max_ver = self._db.scalar(
            select(func.max(SourceVerification.verification_version)).where(
                SourceVerification.source_id == src.id
            )
        )
        next_ver = int(max_ver or 0) + 1
        now = _utcnow()

        if src.source_type == "external_url" or src.storage_backend == "external_url":
            check = verify_url_target(
                src.storage_reference,
                fetch_remote=req.fetch_remote,
                client=http_client,
            )
            meta_check = {
                "has_author_or_publisher": bool(req.author_or_publisher),
                "has_publication_date": bool(req.publication_date),
                "ssrf_validated": check.status != "blocked",
            }
            v_status = check.status
            if v_status == "verified" and not (req.author_or_publisher or req.publication_date):
                v_status = "partially_verified"
            family_key = _compute_family_key(
                content_hash=check.content_hash,
                domain=check.domain,
                canonical_url=check.normalized_url,
                filename=src.original_filename,
            )
            ver = SourceVerification(
                workspace_id=workspace_id,
                research_session_id=src.session_id,
                source_id=src.id,
                research_run_id=req.research_run_id,
                verification_version=next_ver,
                verification_status=v_status,
                verification_method="url_ssrf_and_http" if req.fetch_remote else "url_ssrf_syntax",
                original_url=src.storage_reference,
                canonical_url=check.normalized_url,
                content_hash=check.content_hash or src.sha256_checksum,
                domain=check.domain,
                author_or_publisher=req.author_or_publisher,
                publication_date=req.publication_date,
                mime_type=check.mime_type or src.mime_type,
                http_status=check.http_status,
                redirect_count=check.redirect_count,
                source_family_key=family_key,
                metadata_validation_result=meta_check,
                verification_error=check.error,
                retrieved_at=check.retrieved_at,
                verified_at=now if check.valid else None,
            )
        else:
            # Local uploaded document provenance check: verify stored file exists and SHA-256 matches
            hash_matches = False
            actual_hash = None
            err: str | None = None
            try:
                raw = self._storage.retrieve(src.storage_reference)
                actual_hash = hashlib.sha256(raw).hexdigest()
                hash_matches = actual_hash == src.sha256_checksum
                if not hash_matches:
                    err = "Stored file SHA-256 does not match recorded source checksum."
            except Exception as exc:
                err = f"Stored document unavailable: {type(exc).__name__}"

            has_meta = bool(req.author_or_publisher or req.publication_date)
            if hash_matches and has_meta:
                v_status = "verified"
            elif hash_matches:
                v_status = "partially_verified"
            else:
                v_status = "invalid"

            family_key = _compute_family_key(
                content_hash=src.sha256_checksum,
                domain=None,
                canonical_url=None,
                filename=src.original_filename,
            )
            ver = SourceVerification(
                workspace_id=workspace_id,
                research_session_id=src.session_id,
                source_id=src.id,
                research_run_id=req.research_run_id,
                verification_version=next_ver,
                verification_status=v_status,
                verification_method="local_sha256_provenance",
                content_hash=actual_hash or src.sha256_checksum,
                author_or_publisher=req.author_or_publisher,
                publication_date=req.publication_date,
                mime_type=src.mime_type,
                source_family_key=family_key,
                metadata_validation_result={
                    "stored_file_present": actual_hash is not None,
                    "sha256_matches_recorded": hash_matches,
                    "has_author_or_publisher": bool(req.author_or_publisher),
                    "has_publication_date": bool(req.publication_date),
                },
                verification_error=err,
                retrieved_at=now if actual_hash is not None else None,
                verified_at=now if hash_matches else None,
            )

        self._db.add(ver)
        self._db.commit()
        self._db.refresh(ver)
        return _to_verification_response(ver)

    def get_source_verification_history(
        self, workspace_id: str, source_id: str
    ) -> list[SourceVerificationResponse]:
        self._require_source(workspace_id, source_id)
        rows = list(
            self._db.scalars(
                select(SourceVerification)
                .where(
                    SourceVerification.workspace_id == workspace_id,
                    SourceVerification.source_id == source_id,
                )
                .order_by(SourceVerification.verification_version.desc())
            ).all()
        )
        return [_to_verification_response(r) for r in rows]

    def get_session_verification_summary(
        self, workspace_id: str, session_id: str
    ) -> SessionSourceVerificationSummaryResponse:
        self._require_session(workspace_id, session_id)
        sources = list(
            self._db.scalars(
                select(ResearchSource).where(ResearchSource.session_id == session_id)
            ).all()
        )
        all_vers = list(
            self._db.scalars(
                select(SourceVerification)
                .where(
                    SourceVerification.workspace_id == workspace_id,
                    SourceVerification.research_session_id == session_id,
                )
                .order_by(SourceVerification.verification_version.desc())
            ).all()
        )
        latest_by_source: dict[str, SourceVerification] = {}
        for v in all_vers:
            if v.source_id not in latest_by_source:
                latest_by_source[v.source_id] = v

        verified = 0
        partial = 0
        unverified = 0
        blocked_or_invalid = 0
        families: dict[str, list[str]] = defaultdict(list)

        for src in sources:
            latest = latest_by_source.get(src.id)
            if latest is None:
                unverified += 1
                fam = _compute_family_key(
                    content_hash=src.sha256_checksum,
                    domain=None,
                    canonical_url=None,
                    filename=src.original_filename,
                )
                families[fam].append(src.id)
            else:
                if latest.verification_status == "verified":
                    verified += 1
                elif latest.verification_status == "partially_verified":
                    partial += 1
                elif latest.verification_status in ("blocked", "invalid", "unreachable"):
                    blocked_or_invalid += 1
                else:
                    unverified += 1
                fam = latest.source_family_key or f"source:{src.id}"
                families[fam].append(src.id)

        family_summaries = [
            SourceFamilySummary(
                source_family_key=fk,
                source_count=len(sids),
                source_ids=sids,
                representative_domain_or_hash=fk,
            )
            for fk, sids in sorted(families.items())
        ]
        return SessionSourceVerificationSummaryResponse(
            session_id=session_id,
            total_sources=len(sources),
            verified_count=verified,
            partially_verified_count=partial,
            unverified_count=unverified,
            blocked_or_invalid_count=blocked_or_invalid,
            source_families=family_summaries,
            latest_verifications=[
                _to_verification_response(v) for v in latest_by_source.values()
            ],
        )
