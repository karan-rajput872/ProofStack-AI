"""Pydantic schemas for Phase 3D Topics, Gaps, Recommendations, Timeline, Coverage, and Dashboard."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

GapStatus = Literal["open", "acknowledged", "in_progress", "resolved", "dismissed"]
RecommendationStatus = Literal["pending", "accepted", "dismissed", "in_progress", "completed"]


class TopicView(BaseModel):
    id: str
    workspace_id: str
    canonical_name: str
    normalized_key: str
    description: str | None = None
    linked_entity_count: int = 0
    created_at: datetime


class TopicDiscoveryResult(BaseModel):
    session_id: str
    topics_created: int = 0
    links_created: int = 0
    topics: list[TopicView] = Field(default_factory=list)


class GapUpdateRequest(BaseModel):
    status: GapStatus


class ResearchRecommendationView(BaseModel):
    id: str
    session_id: str
    recommendation_type: str
    title: str
    description: str
    priority: str
    rationale: str
    related_gap_id: str | None = None
    related_topic_id: str | None = None
    related_entity_ids: list[str] = Field(default_factory=list)
    status: str
    generated_by: str
    created_at: datetime
    updated_at: datetime


class RecommendationUpdateRequest(BaseModel):
    status: RecommendationStatus


class TimelineEventView(BaseModel):
    event_type: str
    entity_type: str
    entity_id: str
    title: str
    description: str
    timestamp: datetime | None = None


class ResearchCoverageView(BaseModel):
    session_id: str
    total_sources: int
    total_evidence: int
    total_claims: int
    claims_with_support: int
    claims_contested_or_contradicted: int
    unassessed_claims: int
    unresolved_contradictions: int
    topics_identified: int
    open_research_gaps: int
    pending_relationship_reviews: int
    pending_recommendations: int
    definitions: dict[str, str] = Field(default_factory=dict)


class WorkspaceIntelligenceDashboardView(BaseModel):
    workspace_id: str
    total_sessions: int
    total_sources: int
    total_evidence: int
    total_claims: int
    supported_claims: int
    contested_claims: int
    contradicted_claims: int
    claims_requiring_review: int
    open_research_gaps: int
    detected_contradictions: int
    kg_nodes: int
    kg_edges: int
    pending_relationship_candidates: int
    active_recommendations: int
    identified_topics: int
