"""Repository for ResearchSession persistence scoped by workspace_id."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.research import ResearchExecution, ResearchSession, ResearchSource


class ResearchSessionRepository:
    """Data-access layer for ResearchSession records."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def create(self, session_obj: ResearchSession) -> ResearchSession:
        self._db.add(session_obj)
        self._db.commit()
        self._db.refresh(session_obj)
        return session_obj

    def get_for_workspace(
        self, session_id: str, workspace_id: str
    ) -> ResearchSession | None:
        stmt = select(ResearchSession).where(
            ResearchSession.id == session_id,
            ResearchSession.workspace_id == workspace_id,
        )
        return self._db.scalar(stmt)

    def list_for_workspace(
        self,
        workspace_id: str,
        *,
        status: str | None = None,
        include_archived: bool = False,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[ResearchSession], int]:
        filters = [ResearchSession.workspace_id == workspace_id]
        if status:
            filters.append(ResearchSession.status == status)
        elif not include_archived:
            filters.append(ResearchSession.status != "archived")

        count_stmt = select(func.count()).select_from(ResearchSession).where(*filters)
        total = int(self._db.scalar(count_stmt) or 0)

        stmt = (
            select(ResearchSession)
            .where(*filters)
            .order_by(ResearchSession.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
        items = list(self._db.scalars(stmt).all())
        return items, total

    def save(self, session_obj: ResearchSession) -> ResearchSession:
        self._db.add(session_obj)
        self._db.commit()
        self._db.refresh(session_obj)
        return session_obj

    def count_sources(self, session_id: str) -> int:
        stmt = (
            select(func.count())
            .select_from(ResearchSource)
            .where(ResearchSource.session_id == session_id)
        )
        return int(self._db.scalar(stmt) or 0)

    def count_executions(self, session_id: str) -> int:
        stmt = (
            select(func.count())
            .select_from(ResearchExecution)
            .where(ResearchExecution.session_id == session_id)
        )
        return int(self._db.scalar(stmt) or 0)
