"""REST API routes for source upload, evidence, claims, contradictions, and gaps."""

from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import Principal, get_current_principal
from app.schemas.reproducibility import (
    SessionSourceVerificationSummaryResponse,
    SourceUrlRegisterRequest,
    SourceVerificationRequest,
    SourceVerificationResponse,
)
from app.schemas.source_evidence import (
    ContradictionResponse,
    EvidenceRecordResponse,
    ResearchClaimResponse,
    ResearchGapResponse,
    ResearchSourceResponse,
)
from app.services.ingestion_service import IngestionService
from app.services.source_verification_service import SourceVerificationService

router = APIRouter(prefix="/research-sessions/{session_id}", tags=["evidence"])


@router.post(
    "/sources",
    response_model=ResearchSourceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_source(
    session_id: str,
    file: UploadFile = File(...),
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ResearchSourceResponse:
    data = await file.read(settings.max_upload_size_bytes + 1)
    return IngestionService(db, settings).ingest_upload(
        principal.workspace_id,
        session_id,
        file.filename or "",
        file.content_type,
        data,
    )


@router.get("/sources", response_model=list[ResearchSourceResponse])
def list_sources(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[ResearchSourceResponse]:
    return IngestionService(db, settings).list_sources(
        principal.workspace_id, session_id
    )


@router.get("/evidence", response_model=list[EvidenceRecordResponse])
def list_evidence(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[EvidenceRecordResponse]:
    return IngestionService(db, settings).list_evidence(
        principal.workspace_id, session_id
    )


@router.get("/claims", response_model=list[ResearchClaimResponse])
def list_claims(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[ResearchClaimResponse]:
    return IngestionService(db, settings).list_claims(
        principal.workspace_id, session_id
    )


@router.get("/contradictions", response_model=list[ContradictionResponse])
def list_contradictions(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[ContradictionResponse]:
    return IngestionService(db, settings).list_contradictions(
        principal.workspace_id, session_id
    )


@router.get("/gaps", response_model=list[ResearchGapResponse])
def list_gaps(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[ResearchGapResponse]:
    return IngestionService(db, settings).list_gaps(
        principal.workspace_id, session_id
    )


@router.post(
    "/sources/url",
    response_model=SourceVerificationResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_url_source(
    session_id: str,
    payload: SourceUrlRegisterRequest,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SourceVerificationResponse:
    return SourceVerificationService(db, settings).register_url_source(
        principal.workspace_id, session_id, payload
    )


@router.get(
    "/sources/verification-summary",
    response_model=SessionSourceVerificationSummaryResponse,
)
def get_source_verification_summary(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SessionSourceVerificationSummaryResponse:
    return SourceVerificationService(db, settings).get_session_verification_summary(
        principal.workspace_id, session_id
    )


@router.post(
    "/sources/{source_id}/verify",
    response_model=SourceVerificationResponse,
)
def verify_source(
    session_id: str,
    source_id: str,
    payload: SourceVerificationRequest | None = None,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SourceVerificationResponse:
    return SourceVerificationService(db, settings).verify_source(
        principal.workspace_id, source_id, payload
    )


@router.get(
    "/sources/{source_id}/verifications",
    response_model=list[SourceVerificationResponse],
)
def get_source_verifications(
    session_id: str,
    source_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[SourceVerificationResponse]:
    return SourceVerificationService(db, settings).get_source_verification_history(
        principal.workspace_id, source_id
    )
