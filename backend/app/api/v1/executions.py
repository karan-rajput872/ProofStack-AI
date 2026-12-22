"""REST API routes for multi-agent research executions."""

from fastapi import APIRouter, BackgroundTasks, Depends, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import Principal, get_current_principal
from app.schemas.execution import (
    ExecutionCreateRequest,
    ExecutionEventView,
    ExecutionResponse,
    ExecutionResultsResponse,
)
from app.services.execution_service import (
    ResearchExecutionService,
    run_execution_in_background,
)

router = APIRouter(tags=["executions"])


@router.post(
    "/research-sessions/{session_id}/executions",
    response_model=ExecutionResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_execution(
    session_id: str,
    payload: ExecutionCreateRequest,
    background_tasks: BackgroundTasks,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExecutionResponse:
    service = ResearchExecutionService(db, settings)
    exe = service.create_execution(
        principal.workspace_id,
        session_id,
        requested_mode=payload.execution_mode,
    )
    if payload.run_async:
        background_tasks.add_task(run_execution_in_background, exe.id, settings)
        return service.get_execution(principal.workspace_id, exe.id)
    return service.run_execution(exe.id)


@router.get(
    "/research-sessions/{session_id}/executions",
    response_model=list[ExecutionResponse],
)
def list_session_executions(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[ExecutionResponse]:
    return ResearchExecutionService(db, settings).list_executions(
        principal.workspace_id, session_id
    )


@router.get("/executions/{execution_id}", response_model=ExecutionResponse)
def get_execution(
    execution_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExecutionResponse:
    return ResearchExecutionService(db, settings).get_execution(
        principal.workspace_id, execution_id
    )


@router.get(
    "/executions/{execution_id}/events",
    response_model=list[ExecutionEventView],
)
def get_execution_events(
    execution_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[ExecutionEventView]:
    return ResearchExecutionService(db, settings).get_events(
        principal.workspace_id, execution_id
    )


@router.get(
    "/executions/{execution_id}/results",
    response_model=ExecutionResultsResponse,
)
def get_execution_results(
    execution_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExecutionResultsResponse:
    return ResearchExecutionService(db, settings).get_results(
        principal.workspace_id, execution_id
    )


@router.post("/executions/{execution_id}/cancel", response_model=ExecutionResponse)
def cancel_execution(
    execution_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExecutionResponse:
    return ResearchExecutionService(db, settings).cancel_execution(
        principal.workspace_id, execution_id
    )
