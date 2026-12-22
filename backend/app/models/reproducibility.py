"""Phase 4 ORM models: ResearchRun, SourceVerification, ResearchRunComparison, ResearchReport."""

from __future__ import annotations

from datetime import datetime, timezone
import uuid

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid_str() -> str:
    return str(uuid.uuid4())


class ResearchRun(Base):
    """First-class reproducible research run with immutable configuration snapshot."""

    __tablename__ = "research_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    research_session_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("research_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    execution_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("research_executions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    run_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    execution_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="demo")
    initiated_by: Mapped[str] = mapped_column(String(128), nullable=False)

    configuration_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    agent_configuration_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    provider_configuration_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    source_manifest: Mapped[list] = mapped_column(JSON, nullable=False)

    execution_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_manifest: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    schema_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    reproducibility_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="configuration_replay"
    )
    reproduced_from_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        UniqueConstraint("research_session_id", "run_number", name="uq_research_run_session_number"),
        Index("ix_research_runs_ws_session", "workspace_id", "research_session_id"),
    )


class SourceVerification(Base):
    """Versioned verification record for a local or URL research source."""

    __tablename__ = "source_verifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    research_session_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("research_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("research_sources.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    research_run_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("research_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    verification_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    verification_method: Mapped[str] = mapped_column(String(48), nullable=False)
    original_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    canonical_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    author_or_publisher: Mapped[str | None] = mapped_column(String(255), nullable=True)
    publication_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    redirect_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_family_key: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    metadata_validation_result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    verification_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        UniqueConstraint("source_id", "verification_version", name="uq_source_verification_version"),
    )


class ResearchRunComparison(Base):
    """Persisted deterministic comparison between two runs of a session."""

    __tablename__ = "research_run_comparisons"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    research_session_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("research_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    run_a_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("research_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    run_b_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("research_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    algorithm_version: Mapped[str] = mapped_column(
        String(32), nullable=False, default="v1_deterministic_diff"
    )
    diff_payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class ResearchReport(Base):
    """Generated report artifact tied to a specific ResearchRun."""

    __tablename__ = "research_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    research_session_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("research_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    research_run_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("research_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    report_type: Mapped[str] = mapped_column(String(48), nullable=False)
    report_format: Mapped[str] = mapped_column(String(16), nullable=False)
    report_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    template_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_reference: Mapped[str | None] = mapped_column(String(512), nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="completed")
    failure_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
