"""SQLAlchemy ORM models for the Phase 3A relational knowledge graph."""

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
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

ALLOWED_NODE_TYPES: tuple[str, ...] = (
    "research_session",
    "source",
    "evidence",
    "claim",
    "contradiction",
    "topic",
    "research_gap",
)

ALLOWED_RELATIONSHIP_TYPES: tuple[str, ...] = (
    "SUPPORTS",
    "CONTRADICTS",
    "CITES",
    "DERIVED_FROM",
    "RELATES_TO",
    "BELONGS_TO",
    "MENTIONS",
    "ADDRESSES",
    "SUPERSEDES",
    "SIMILAR_TO",
    "PART_OF",
    "GENERATED_FROM",
)

ALLOWED_DISCOVERY_METHODS: tuple[str, ...] = (
    "deterministic",
    "AI-assisted",
    "manual",
    "system-derived",
)

ALLOWED_REVIEW_STATUSES: tuple[str, ...] = (
    "pending",
    "accepted",
    "rejected",
    "not_required",
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid_str() -> str:
    return str(uuid.uuid4())


class KnowledgeGraphNode(Base):
    """Persistent knowledge graph node referencing an application entity."""

    __tablename__ = "kg_nodes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    research_session_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("research_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    node_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    entity_key: Mapped[str] = mapped_column(String(255), nullable=False)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    properties: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    source_entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("workspace_id", "entity_key", name="uq_kg_node_workspace_entity_key"),
        Index("ix_kg_nodes_ws_session_type", "workspace_id", "research_session_id", "node_type"),
    )


class KnowledgeGraphEdge(Base):
    """Persistent directed relationship between two KnowledgeGraphNode records."""

    __tablename__ = "kg_edges"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    research_session_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("research_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source_node_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("kg_nodes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target_node_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("kg_nodes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    relationship_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    properties: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    provenance: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    discovery_method: Mapped[str] = mapped_column(String(32), nullable=False, default="deterministic")
    review_status: Mapped[str] = mapped_column(String(24), nullable=False, default="not_required", index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "source_node_id",
            "target_node_id",
            "relationship_type",
            name="uq_kg_edge_unique_rel",
        ),
        Index("ix_kg_edges_ws_session_rel", "workspace_id", "research_session_id", "relationship_type"),
    )


class RelationshipCandidate(Base):
    """Proposed relationship candidate awaiting or having completed human review."""

    __tablename__ = "kg_relationship_candidates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    research_session_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("research_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_node_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("kg_nodes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target_node_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("kg_nodes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    proposed_relationship_type: Mapped[str] = mapped_column(String(40), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    discovery_method: Mapped[str] = mapped_column(String(32), nullable=False, default="deterministic")
    supporting_references: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    provider_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    review_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending", index=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "source_node_id",
            "target_node_id",
            "proposed_relationship_type",
            name="uq_kg_candidate_unique_rel",
        ),
        Index("ix_kg_candidates_ws_session_status", "workspace_id", "research_session_id", "review_status"),
    )


class ClaimAssessment(Base):
    """Versioned, explainable claim assessment snapshot."""

    __tablename__ = "claim_assessments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    research_session_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("research_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    claim_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("research_claims.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    assessment_version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    score_definition: Mapped[str | None] = mapped_column(String(128), nullable=True)

    supporting_evidence_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    challenging_evidence_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    evidence_summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    reasoning_summary: Mapped[str] = mapped_column(Text, nullable=False)
    uncertainty_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    missing_information: Mapped[str | None] = mapped_column(Text, nullable=True)

    assessment_method: Mapped[str] = mapped_column(String(32), nullable=False, default="deterministic")
    provider_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    created_by: Mapped[str | None] = mapped_column(String(128), nullable=True)

    review_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    reviewed_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("claim_id", "assessment_version", name="uq_claim_assessment_version"),
        Index("ix_claim_assessments_ws_claim", "workspace_id", "claim_id"),
    )


class Topic(Base):
    """Normalized research topic within a workspace."""

    __tablename__ = "topics"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    canonical_name: Mapped[str] = mapped_column(String(160), nullable=False)
    normalized_key: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("workspace_id", "normalized_key", name="uq_topic_ws_norm_key"),
    )


class TopicEntityLink(Base):
    """Association between a normalized Topic and a research entity."""

    __tablename__ = "topic_entity_links"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    research_session_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("research_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    topic_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("topics.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    relationship_strength: Mapped[float | None] = mapped_column(Float, nullable=True)
    discovery_method: Mapped[str] = mapped_column(String(32), nullable=False, default="deterministic")
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    review_status: Mapped[str] = mapped_column(String(24), nullable=False, default="not_required")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "workspace_id", "topic_id", "entity_type", "entity_id", name="uq_topic_entity_link"
        ),
    )


class ResearchRecommendation(Base):
    """Actionable next-step recommendation derived from persisted gaps and claims."""

    __tablename__ = "research_recommendations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    research_session_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("research_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    recommendation_type: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(String(24), nullable=False, default="medium")
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    related_gap_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    related_topic_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    related_entity_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    expected_research_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending", index=True)
    generated_by: Mapped[str] = mapped_column(String(48), nullable=False, default="deterministic")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)
    dismissed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
