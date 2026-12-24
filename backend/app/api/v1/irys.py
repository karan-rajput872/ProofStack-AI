"""API v1 endpoints for Irys Datachain status, manifest preview, approved upload, and verification."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import Principal, get_current_principal
from app.schemas.irys import (
    IrysArtifactView,
    IrysEligibilityPreviewResponse,
    IrysFundingAssessmentView,
    IrysStatusResponse,
    IrysUploadRequest,
)
from app.services.irys_storage_service import IrysStorageService
from app.services.rate_limit_service import enforce_rate_limit

router = APIRouter(prefix="/irys", tags=["irys"])


@router.get("/status", response_model=IrysStatusResponse)
def get_irys_status(
    allow_mock: bool = False,
    _principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> IrysStatusResponse:
    return IrysStorageService(db, settings).get_status(allow_mock=allow_mock)


@router.get("/funding", response_model=IrysFundingAssessmentView)
def get_irys_funding_assessment(
    payload_bytes: int = 1024,
    allow_mock: bool = False,
    _principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> IrysFundingAssessmentView:
    return IrysStorageService(db, settings).assess_funding(
        payload_bytes=max(1, min(payload_bytes, 10 * 1024 * 1024)),
        allow_mock=allow_mock,
    )


@router.get("/runs/{run_id}/preview", response_model=IrysEligibilityPreviewResponse)
def preview_run_manifest(
    run_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> IrysEligibilityPreviewResponse:
    return IrysStorageService(db, settings).preview_artifact(principal.workspace_id, run_id)


@router.get("/runs/{run_id}/records", response_model=list[IrysArtifactView])
def list_run_irys_records(
    run_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[IrysArtifactView]:
    return IrysStorageService(db, settings).list_run_records(principal.workspace_id, run_id)


@router.post("/runs/{run_id}/upload", response_model=IrysArtifactView)
def upload_run_manifest_to_irys(
    run_id: str,
    payload: IrysUploadRequest,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> IrysArtifactView:
    enforce_rate_limit(
        db,
        settings,
        rate_key=f"ws:{principal.workspace_id}",
        category="irys_upload",
        max_requests=settings.rate_limit_mutation_per_window,
    )
    return IrysStorageService(db, settings).upload_approved_manifest(
        principal,
        run_id,
        approved=payload.approved,
        approved_content_hash=payload.approved_content_hash,
        allow_mock=payload.allow_mock,
    )


@router.post("/transactions/{tx_record_id}/verify", response_model=IrysArtifactView)
def verify_irys_transaction(
    tx_record_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> IrysArtifactView:
    return IrysStorageService(db, settings).verify_transaction(principal.workspace_id, tx_record_id)
