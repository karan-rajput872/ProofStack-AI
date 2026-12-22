"""Phase 4A & 4D REST API routes for ResearchRun lifecycle, manifests, replay, and comparison."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import Principal, get_current_principal
from app.schemas.reproducibility import (
    ResearchRunCompareRequest,
    ResearchRunComparisonResponse,
    ResearchRunCreateRequest,
    ResearchRunManifestResponse,
    ResearchRunReproduceRequest,
    ResearchRunResponse,
)
from app.services.research_run_service import ResearchRunService

router = APIRouter(tags=["research-runs"])


@router.post(
    "/research-sessions/{session_id}/runs",
    response_model=ResearchRunResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_and_run_session(
    session_id: str,
    payload: ResearchRunCreateRequest | None = None,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ResearchRunResponse:
    req = payload or ResearchRunCreateRequest()
    return ResearchRunService(db, settings).create_and_execute_run(
        principal.workspace_id,
        session_id,
        execution_mode=req.execution_mode,
        notes=req.notes,
    )


@router.get(
    "/research-sessions/{session_id}/runs",
    response_model=list[ResearchRunResponse],
)
def list_session_runs(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[ResearchRunResponse]:
    return ResearchRunService(db, settings).list_runs(principal.workspace_id, session_id)


@router.get("/research-runs", response_model=list[ResearchRunResponse])
def list_workspace_runs(
    limit: int = 20,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[ResearchRunResponse]:
    return ResearchRunService(db, settings).list_workspace_runs(
        principal.workspace_id, limit=min(max(limit, 1), 100)
    )


@router.post(
    "/research-runs/compare",
    response_model=ResearchRunComparisonResponse,
)
def compare_research_runs(
    payload: ResearchRunCompareRequest,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ResearchRunComparisonResponse:
    return ResearchRunService(db, settings).compare_runs(
        principal.workspace_id, payload.run_a_id, payload.run_b_id
    )


@router.get("/research-runs/{run_id}", response_model=ResearchRunResponse)
def get_research_run(
    run_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ResearchRunResponse:
    return ResearchRunService(db, settings).get_run(principal.workspace_id, run_id)


@router.get("/research-runs/{run_id}/manifest", response_model=ResearchRunManifestResponse)
def get_research_run_manifest(
    run_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ResearchRunManifestResponse:
    return ResearchRunService(db, settings).get_run_manifest(principal.workspace_id, run_id)


@router.post("/research-runs/{run_id}/cancel", response_model=ResearchRunResponse)
def cancel_research_run(
    run_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ResearchRunResponse:
    return ResearchRunService(db, settings).cancel_run(principal.workspace_id, run_id)


@router.post(
    "/research-runs/{run_id}/reproduce",
    response_model=ResearchRunResponse,
    status_code=status.HTTP_201_CREATED,
)
def reproduce_research_run(
    run_id: str,
    payload: ResearchRunReproduceRequest | None = None,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ResearchRunResponse:
    req = payload or ResearchRunReproduceRequest()
    return ResearchRunService(db, settings).reproduce_run(
        principal.workspace_id,
        run_id,
        execution_mode=req.execution_mode,
        notes=req.notes,
    )
