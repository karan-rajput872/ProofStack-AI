"""Phase 4 Pydantic schemas for research runs, source verification, comparisons, and reports."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


RunStatus = Literal["queued", "running", "completed", "failed", "cancelled"]
ReproducibilityStatus = Literal[
    "exact_replay",
    "configuration_replay",
    "partial_reproduction",
    "reproduction_blocked",
]
VerificationStatus = Literal[
    "verified",
    "partially_verified",
    "unverified",
    "unreachable",
    "blocked",
    "invalid",
    "pending",
]
ReportType = Literal[
    "executive_research_summary",
    "full_evidence_backed_report",
    "claim_verification_audit",
    "contradiction_and_uncertainty_report",
    "source_provenance_and_verification_report",
    "research_run_comparison_report",
    "knowledge_graph_and_discovery_report",
]
ReportFormat = Literal["markdown", "pdf", "docx"]


class ResearchRunCreateRequest(BaseModel):
    execution_mode: Literal["demo", "live"] | None = None
    notes: str | None = Field(default=None, max_length=1000)


class ResearchRunReproduceRequest(BaseModel):
    execution_mode: Literal["demo", "live"] | None = None
    notes: str | None = Field(default=None, max_length=1000)


class ResearchRunResponse(BaseModel):
    id: str
    workspace_id: str
    research_session_id: str
    execution_id: str | None = None
    run_number: int
    status: str
    execution_mode: str
    initiated_by: str
    configuration_snapshot: dict[str, Any] = Field(default_factory=dict)
    agent_configuration_snapshot: dict[str, Any] = Field(default_factory=dict)
    provider_configuration_snapshot: dict[str, Any] = Field(default_factory=dict)
    source_manifest: list[dict[str, Any]] = Field(default_factory=list)
    execution_summary: str | None = None
    result_manifest: dict[str, Any] | None = None
    error_summary: str | None = None
    duration_ms: int | None = None
    schema_version: str
    reproducibility_status: str
    reproduced_from_run_id: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    failed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ResearchRunManifestResponse(BaseModel):
    run: ResearchRunResponse
    reproducibility_notes: list[str] = Field(default_factory=list)
    exact_reproduction_possible: bool
    caveats: list[str] = Field(default_factory=list)


class ResearchRunCompareRequest(BaseModel):
    run_a_id: str = Field(min_length=1, max_length=64)
    run_b_id: str = Field(min_length=1, max_length=64)


class ResearchRunComparisonResponse(BaseModel):
    id: str
    workspace_id: str
    research_session_id: str
    run_a_id: str
    run_b_id: str
    algorithm_version: str
    diff_payload: dict[str, Any]
    created_at: datetime


class SourceUrlRegisterRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    title: str | None = Field(default=None, max_length=240)
    author_or_publisher: str | None = Field(default=None, max_length=255)
    publication_date: str | None = Field(default=None, max_length=64)
    research_run_id: str | None = None
    fetch_remote: bool = False


class SourceVerificationRequest(BaseModel):
    research_run_id: str | None = None
    author_or_publisher: str | None = Field(default=None, max_length=255)
    publication_date: str | None = Field(default=None, max_length=64)
    fetch_remote: bool = False


class SourceVerificationResponse(BaseModel):
    id: str
    workspace_id: str
    research_session_id: str
    source_id: str
    research_run_id: str | None = None
    verification_version: int
    verification_status: str
    verification_method: str
    original_url: str | None = None
    canonical_url: str | None = None
    content_hash: str | None = None
    domain: str | None = None
    author_or_publisher: str | None = None
    publication_date: str | None = None
    mime_type: str | None = None
    http_status: int | None = None
    redirect_count: int | None = None
    source_family_key: str | None = None
    metadata_validation_result: dict[str, Any] | None = None
    verification_error: str | None = None
    retrieved_at: datetime | None = None
    verified_at: datetime | None = None
    created_at: datetime


class SourceFamilySummary(BaseModel):
    source_family_key: str
    source_count: int
    source_ids: list[str]
    representative_domain_or_hash: str | None = None


class SessionSourceVerificationSummaryResponse(BaseModel):
    session_id: str
    total_sources: int
    verified_count: int
    partially_verified_count: int
    unverified_count: int
    blocked_or_invalid_count: int
    source_families: list[SourceFamilySummary] = Field(default_factory=list)
    latest_verifications: list[SourceVerificationResponse] = Field(default_factory=list)


class ReportGenerateRequest(BaseModel):
    report_type: ReportType
    report_format: ReportFormat = "markdown"
    title: str | None = Field(default=None, max_length=240)
    compare_run_id: str | None = None


class ResearchReportResponse(BaseModel):
    id: str
    workspace_id: str
    research_session_id: str
    research_run_id: str
    report_type: str
    report_format: str
    report_version: int
    template_version: str
    title: str
    filename: str
    storage_reference: str | None = None
    content_hash: str | None = None
    file_size_bytes: int | None = None
    status: str
    failure_summary: str | None = None
    created_at: datetime
