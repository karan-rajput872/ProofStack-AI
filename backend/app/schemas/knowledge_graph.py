"""Pydantic schemas for Phase 3A Knowledge Graph nodes, edges, and sync summaries."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

NodeType = Literal[
    "research_session",
    "source",
    "evidence",
    "claim",
    "contradiction",
    "topic",
    "research_gap",
]

RelationshipType = Literal[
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
]

DiscoveryMethod = Literal[
    "deterministic",
    "AI-assisted",
    "manual",
    "system-derived",
]

ReviewStatus = Literal[
    "pending",
    "accepted",
    "rejected",
    "not_required",
]


class KnowledgeGraphNodeView(BaseModel):
    id: str
    workspace_id: str
    research_session_id: str | None
    node_type: str
    entity_key: str
    label: str
    description: str | None = None
    properties: dict[str, Any] | None = None
    source_entity_id: str | None = None
    content_hash: str | None = None
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None = None


class KnowledgeGraphEdgeView(BaseModel):
    id: str
    workspace_id: str
    research_session_id: str | None
    source_node_id: str
    target_node_id: str
    relationship_type: str
    description: str | None = None
    properties: dict[str, Any] | None = None
    confidence: float | None = None
    provenance: dict[str, Any] | None = None
    discovery_method: str
    review_status: str
    created_at: datetime
    updated_at: datetime
    reviewed_at: datetime | None = None
    reviewed_by: str | None = None
    archived_at: datetime | None = None


class KnowledgeGraphSyncSummary(BaseModel):
    session_id: str
    nodes_created: int = 0
    nodes_updated: int = 0
    nodes_unchanged: int = 0
    edges_created: int = 0
    edges_updated: int = 0
    edges_unchanged: int = 0
    records_skipped: int = 0
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class KnowledgeGraphResponse(BaseModel):
    session_id: str
    workspace_id: str
    nodes: list[KnowledgeGraphNodeView]
    edges: list[KnowledgeGraphEdgeView]
    node_count: int
    edge_count: int
    limit: int
    offset: int


class RelationshipCandidateView(BaseModel):
    id: str
    workspace_id: str
    research_session_id: str
    source_node_id: str
    target_node_id: str
    proposed_relationship_type: str
    explanation: str
    confidence: float | None = None
    discovery_method: str
    supporting_references: dict[str, Any] | list[Any] | None = None
    provider_metadata: dict[str, Any] | None = None
    review_status: str
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    rejection_reason: str | None = None
    created_at: datetime
    updated_at: datetime


class RelationshipDiscoveryRequest(BaseModel):
    include_ai: bool = False


class RelationshipDiscoveryResult(BaseModel):
    session_id: str
    deterministic_edges_created: int = 0
    candidates_created: int = 0
    candidates_deduped: int = 0
    ai_status: Literal["not_requested", "completed", "provider_unavailable", "failed"] = "not_requested"
    warnings: list[str] = Field(default_factory=list)


class RelationshipReviewRequest(BaseModel):
    decision: Literal["accept", "reject"]
    rejection_reason: str | None = Field(default=None, max_length=1000)


class AICandidateProposal(BaseModel):
    source_node_id: str
    target_node_id: str
    proposed_relationship_type: RelationshipType
    explanation: str = Field(..., min_length=5, max_length=1000)
    confidence: float = Field(..., ge=0.0, le=1.0)
    supporting_references: list[str] = Field(default_factory=list)
