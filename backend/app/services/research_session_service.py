"""Application service for ResearchSession lifecycle, validation, and mapping."""

from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.research import ResearchSession
from app.repositories.research_session_repo import ResearchSessionRepository
from app.schemas.research_session import (
    ResearchSessionCreate,
    ResearchSessionListResponse,
    ResearchSessionResponse,
    ResearchSessionUpdate,
)

ALLOWED_SESSION_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"queued", "initializing", "archived"},
    "queued": {"initializing", "running", "cancelled", "failed", "archived"},
    "initializing": {"running", "failed", "cancelled", "archived"},
    "running": {"awaiting_input", "completed", "partially_completed", "failed", "cancelled"},
    "awaiting_input": {"running", "cancelled", "archived"},
    "completed": {"queued", "running", "archived"},
    "partially_completed": {"queued", "running", "archived"},
    "failed": {"queued", "running", "archived"},
    "cancelled": {"queued", "archived"},
    "archived": set(),
}


def validate_status_transition(current: str, target: str) -> None:
    """Enforce explicit session state machine transitions."""
    if current == target:
        return
    allowed = ALLOWED_SESSION_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invalid session status transition from '{current}' to '{target}'.",
        )


def _normalize_task(task: str) -> str:
    return " ".join(task.strip().split())


class ResearchSessionService:
    """Business logic for creating, updating, listing, and archiving research sessions."""

    def __init__(self, db: Session) -> None:
        self._repo = ResearchSessionRepository(db)

    def _to_response(self, obj: ResearchSession) -> ResearchSessionResponse:
        return ResearchSessionResponse(
            id=obj.id,
            workspace_id=obj.workspace_id,
            title=obj.title,
            original_task=obj.original_task,
            normalized_task=obj.normalized_task,
            description=obj.description,
            status=obj.status,  # type: ignore[arg-type]
            execution_mode=obj.execution_mode,  # type: ignore[arg-type]
            irys_blackboard_id=obj.irys_blackboard_id,
            created_at=obj.created_at,
            updated_at=obj.updated_at,
            started_at=obj.started_at,
            completed_at=obj.completed_at,
            archived_at=obj.archived_at,
            error_code=obj.error_code,
            error_message=obj.error_message,
            source_count=self._repo.count_sources(obj.id),
            execution_count=self._repo.count_executions(obj.id),
        )

    def create_session(
        self, workspace_id: str, payload: ResearchSessionCreate
    ) -> ResearchSessionResponse:
        session_obj = ResearchSession(
            workspace_id=workspace_id,
            title=payload.title.strip(),
            original_task=payload.original_task.strip(),
            normalized_task=_normalize_task(payload.original_task),
            description=payload.description.strip() if payload.description else None,
            status="draft",
            execution_mode=payload.execution_mode,
        )
        created = self._repo.create(session_obj)
        return self._to_response(created)

    def get_session(
        self, workspace_id: str, session_id: str
    ) -> ResearchSessionResponse:
        session_obj = self._repo.get_for_workspace(session_id, workspace_id)
        if session_obj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Research session not found.",
            )
        return self._to_response(session_obj)

    def list_sessions(
        self,
        workspace_id: str,
        *,
        status_filter: str | None = None,
        include_archived: bool = False,
        limit: int = 20,
        offset: int = 0,
    ) -> ResearchSessionListResponse:
        items, total = self._repo.list_for_workspace(
            workspace_id,
            status=status_filter,
            include_archived=include_archived,
            limit=limit,
            offset=offset,
        )
        return ResearchSessionListResponse(
            items=[self._to_response(item) for item in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    def update_session(
        self,
        workspace_id: str,
        session_id: str,
        payload: ResearchSessionUpdate,
    ) -> ResearchSessionResponse:
        session_obj = self._repo.get_for_workspace(session_id, workspace_id)
        if session_obj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Research session not found.",
            )

        if payload.status is not None:
            validate_status_transition(session_obj.status, payload.status)
            session_obj.status = payload.status
            if payload.status == "archived" and session_obj.archived_at is None:
                session_obj.archived_at = datetime.now(timezone.utc)

        if payload.title is not None:
            session_obj.title = payload.title.strip()
        if payload.description is not None:
            session_obj.description = payload.description.strip()

        updated = self._repo.save(session_obj)
        return self._to_response(updated)

    def archive_session(
        self, workspace_id: str, session_id: str
    ) -> ResearchSessionResponse:
        session_obj = self._repo.get_for_workspace(session_id, workspace_id)
        if session_obj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Research session not found.",
            )

        validate_status_transition(session_obj.status, "archived")
        session_obj.status = "archived"
        session_obj.archived_at = datetime.now(timezone.utc)
        updated = self._repo.save(session_obj)
        return self._to_response(updated)
