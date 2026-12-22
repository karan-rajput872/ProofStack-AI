"""REST API routes for ResearchSession management."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import Principal, get_current_principal
from app.integrations.irys_adapter import IrysAdapter
from app.repositories.research_session_repo import ResearchSessionRepository
from app.schemas.blackboard import BlackboardStateView
from app.schemas.research_session import (
    ResearchSessionCreate,
    ResearchSessionListResponse,
    ResearchSessionResponse,
    ResearchSessionUpdate,
    SessionStatus,
)
from app.services.research_session_service import ResearchSessionService

router = APIRouter(prefix="/research-sessions", tags=["research-sessions"])


@router.post(
    "",
    response_model=ResearchSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_research_session(
    payload: ResearchSessionCreate,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> ResearchSessionResponse:
    return ResearchSessionService(db).create_session(principal.workspace_id, payload)


@router.get("", response_model=ResearchSessionListResponse)
def list_research_sessions(
    status_filter: SessionStatus | None = Query(default=None, alias="status"),
    include_archived: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> ResearchSessionListResponse:
    return ResearchSessionService(db).list_sessions(
        principal.workspace_id,
        status_filter=status_filter,
        include_archived=include_archived,
        limit=limit,
        offset=offset,
    )


@router.get("/{session_id}", response_model=ResearchSessionResponse)
def get_research_session(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> ResearchSessionResponse:
    return ResearchSessionService(db).get_session(principal.workspace_id, session_id)


@router.patch("/{session_id}", response_model=ResearchSessionResponse)
def update_research_session(
    session_id: str,
    payload: ResearchSessionUpdate,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> ResearchSessionResponse:
    return ResearchSessionService(db).update_session(
        principal.workspace_id, session_id, payload
    )


@router.post("/{session_id}/archive", response_model=ResearchSessionResponse)
def archive_research_session(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> ResearchSessionResponse:
    return ResearchSessionService(db).archive_session(
        principal.workspace_id, session_id
    )


@router.get("/{session_id}/blackboard", response_model=BlackboardStateView)
def get_session_blackboard(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BlackboardStateView:
    repo = ResearchSessionRepository(db)
    session_obj = repo.get_for_workspace(session_id, principal.workspace_id)
    if session_obj is None:
        from fastapi import HTTPException

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research session not found.",
        )

    adapter = IrysAdapter(settings)
    if not session_obj.irys_blackboard_id:
        bb_id = adapter.initialize_blackboard(
            session_obj.original_task, mode=session_obj.execution_mode
        )
        session_obj.irys_blackboard_id = bb_id
        repo.save(session_obj)

    return adapter.retrieve_state(
        session_obj.irys_blackboard_id, mode=session_obj.execution_mode
    )
