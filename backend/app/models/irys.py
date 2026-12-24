"""ORM models for Irys Datachain artifact manifests and verified transactions."""

from __future__ import annotations

from datetime import datetime, timezone
import uuid

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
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


class IrysArtifact(Base):
    """Sanitized, approved research artifact manifest eligible for Irys upload."""

    __tablename__ = "irys_artifacts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    research_run_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("research_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    artifact_type: Mapped[str] = mapped_column(String(64), nullable=False, default="research_execution_manifest")
    schema_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    content_size: Mapped[int] = mapped_column(Integer, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False, default="application/json")
    sanitization_status: Mapped[str] = mapped_column(String(32), nullable=False, default="sanitized")
    upload_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING_UPLOAD", index=True)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="NOT_VERIFIED", index=True)
    approved_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    disclosure_network: Mapped[str | None] = mapped_column(String(32), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "artifact_id"],
            ["irys_artifacts.workspace_id", "irys_artifacts.id"],
            ondelete="CASCADE",
            name="fk_irys_tx_ws_artifact",
        ),
        Index("ix_irys_tx_ws_artifact", "workspace_id", "artifact_id"),
    )

    __table_args__ = (
        UniqueConstraint("research_run_id", "content_hash", name="uq_irys_artifact_run_hash"),
        UniqueConstraint("workspace_id", "id", name="uq_irys_artifacts_ws_id"),
        Index("ix_irys_artifacts_ws_run", "workspace_id", "research_run_id"),
    )


class IrysTransaction(Base):
    """Persisted Irys transaction receipt and gateway read-back verification metadata."""

    __tablename__ = "irys_transactions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    artifact_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    network: Mapped[str] = mapped_column(String(32), nullable=False, default="devnet")
    token: Mapped[str] = mapped_column(String(32), nullable=False, default="ethereum")
    transaction_id: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True, index=True)
    uploader_address: Mapped[str | None] = mapped_column(String(128), nullable=True)
    gateway_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    receipt_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    readback_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_result: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    failure_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    failure_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "artifact_id"],
            ["irys_artifacts.workspace_id", "irys_artifacts.id"],
            ondelete="CASCADE",
            name="fk_irys_tx_ws_artifact",
        ),
        Index("ix_irys_tx_ws_artifact", "workspace_id", "artifact_id"),
    )
