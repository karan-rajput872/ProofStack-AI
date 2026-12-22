"""Pydantic schemas for Phase 3C Claim Intelligence, Assessments, and Contradictions."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

ClaimIntelligenceStatus = Literal[
    "unassessed",
    "supported",
    "partially_supported",
    "contested",
    "contradicted",
    "insufficient_evidence",
    "inconclusive",
    "superseded",
    "requires_review",
]


class ClaimAssessmentView(BaseModel):
    id: str
    workspace_id: str
    research_session_id: str
    claim_id: str
    assessment_version: int
    status: str
    score: float | None = None
    score_definition: str | None = None
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    challenging_evidence_ids: list[str] = Field(default_factory=list)
    evidence_summary: dict[str, Any] = Field(default_factory=dict)
    reasoning_summary: str
    uncertainty_notes: str | None = None
    missing_information: str | None = None
    assessment_method: str
    created_at: datetime
    created_by: str | None = None
    review_status: str
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    review_note: str | None = None


class ClaimIntelligenceResponse(BaseModel):
    claim_id: str
    session_id: str
    claim_text: str
    claim_type: str
    current_status: str
    latest_assessment: ClaimAssessmentView | None = None
    assessment_count: int = 0


class ClaimReviewRequest(BaseModel):
    decision: Literal["accept", "reject", "requires_review"]
    review_note: str | None = Field(default=None, max_length=1000)


class ContradictionIntelligenceView(BaseModel):
    id: str
    session_id: str
    reason: str
    temporal_or_scope_note: str | None = None
    status: str
    claim_a_text: str | None = None
    claim_b_text: str | None = None
    evidence_a_excerpt: str | None = None
    evidence_b_excerpt: str | None = None
    source_a_filename: str | None = None
    source_b_filename: str | None = None
    created_at: datetime
