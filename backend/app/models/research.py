"""SQLAlchemy ORM models for persistent research sessions, executions, sources, and evidence."""

from __future__ import annotations

from datetime import datetime, timezone
import uuid

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid_str() -> str:
    return str(uuid.uuid4())


class ResearchSession(Base):
    """Persistent research session owned by a workspace principal."""

    __tablename__ = "research_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    original_task: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_task: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft", index=True)
    execution_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="demo")
    irys_blackboard_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    sources: Mapped[list[ResearchSource]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )
    executions: Mapped[list[ResearchExecution]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )
    snapshots: Mapped[list[BlackboardSnapshotMetadata]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_research_sessions_workspace_status", "workspace_id", "status"),
    )


class ResearchSource(Base):
    """Metadata for an uploaded document or external reference attached to a session."""

    __tablename__ = "research_sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("research_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False, default="uploaded_document")
    storage_backend: Mapped[str] = mapped_column(String(32), nullable=False, default="local")
    storage_reference: Mapped[str] = mapped_column(String(512), nullable=False)
    ingestion_status: Mapped[str] = mapped_column(String(32), nullable=False, default="uploaded")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    session: Mapped[ResearchSession] = relationship(back_populates="sources")
    evidence_records: Mapped[list[EvidenceRecord]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )


class BlackboardSnapshotMetadata(Base):
    """Tracks Irys Blackboard association and snapshot metadata for a session."""

    __tablename__ = "blackboard_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("research_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    blackboard_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    snapshot_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    state_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    state_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    entry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    session: Mapped[ResearchSession] = relationship(back_populates="snapshots")


class ResearchExecution(Base):
    """Individual research execution attempt within a session."""

    __tablename__ = "research_executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("research_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    execution_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    execution_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="demo")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    config_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    session: Mapped[ResearchSession] = relationship(back_populates="executions")
    agent_executions: Mapped[list[AgentExecution]] = relationship(
        back_populates="execution", cascade="all, delete-orphan"
    )
    events: Mapped[list[ExecutionEvent]] = relationship(
        back_populates="execution", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("session_id", "execution_number", name="uq_execution_session_number"),
    )


class AgentExecution(Base):
    """Tracks an individual specialized agent run within a ResearchExecution."""

    __tablename__ = "agent_executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    execution_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("research_executions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    task_description: Mapped[str] = mapped_column(Text, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    result_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    execution: Mapped[ResearchExecution] = relationship(back_populates="agent_executions")


class ExecutionEvent(Base):
    """Persisted progress event emitted during a research execution."""

    __tablename__ = "execution_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("research_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    execution_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("research_executions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    agent_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    execution: Mapped[ResearchExecution] = relationship(back_populates="events")


class EvidenceRecord(Base):
    """Extracted source-grounded evidence unit with provenance metadata."""

    __tablename__ = "evidence_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("research_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("research_sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    execution_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("research_executions.id", ondelete="SET NULL"), nullable=True
    )
    evidence_type: Mapped[str] = mapped_column(String(48), nullable=False, default="extracted_passage")
    text: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_text: Mapped[str] = mapped_column(Text, nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    section_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    char_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    char_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    extraction_method: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.85)
    provenance_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    source: Mapped[ResearchSource] = relationship(back_populates="evidence_records")
    claim_links: Mapped[list[ClaimEvidenceLink]] = relationship(
        back_populates="evidence", cascade="all, delete-orphan"
    )


class ResearchClaim(Base):
    """Structured claim evaluated against extracted evidence."""

    __tablename__ = "research_claims"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("research_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    execution_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("research_executions.id", ondelete="SET NULL"), nullable=True
    )
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)
    claim_type: Mapped[str] = mapped_column(String(48), nullable=False, default="empirical")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_verification")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    evidence_links: Mapped[list[ClaimEvidenceLink]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )


class ClaimEvidenceLink(Base):
    """Explicit many-to-many association between claims and supporting/contradicting evidence."""

    __tablename__ = "claim_evidence_links"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    claim_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("research_claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evidence_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("evidence_records.id", ondelete="CASCADE"), nullable=False, index=True
    )
    relationship_type: Mapped[str] = mapped_column(String(32), nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    claim: Mapped[ResearchClaim] = relationship(back_populates="evidence_links")
    evidence: Mapped[EvidenceRecord] = relationship(back_populates="claim_links")


class ContradictionRecord(Base):
    """Recorded conflict between two claims or evidence items with contextual notes."""

    __tablename__ = "contradiction_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("research_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    execution_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("research_executions.id", ondelete="SET NULL"), nullable=True
    )
    claim_a_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("research_claims.id", ondelete="SET NULL"), nullable=True
    )
    claim_b_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("research_claims.id", ondelete="SET NULL"), nullable=True
    )
    evidence_a_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("evidence_records.id", ondelete="SET NULL"), nullable=True
    )
    evidence_b_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("evidence_records.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    temporal_or_scope_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="unresolved")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class ResearchGap(Base):
    """Explicitly surfaced research limitation, missing provenance, or unanswered objective."""

    __tablename__ = "research_gaps"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("research_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    execution_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("research_executions.id", ondelete="SET NULL"), nullable=True
    )
    gap_type: Mapped[str] = mapped_column(String(48), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False, default="medium")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
