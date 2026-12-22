"""Pydantic schemas for uploaded sources, evidence records, claims, contradictions, and gaps."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ResearchSourceResponse(BaseModel):
    id: str
    session_id: str
    original_filename: str
    normalized_filename: str
    mime_type: str
    file_size_bytes: int
    sha256_checksum: str
    source_type: str
    storage_backend: str
    ingestion_status: str
    error_message: str | None = None
    evidence_count: int = 0
    warnings: list[str] = Field(default_factory=list)
    created_at: datetime


class EvidenceRecordResponse(BaseModel):
    id: str
    session_id: str
    source_id: str
    source_filename: str | None = None
    evidence_type: str
    text: str
    page_number: int | None = None
    section_reference: str | None = None
    char_start: int | None = None
    char_end: int | None = None
    content_hash: str
    extraction_method: str
    confidence: float
    provenance_metadata: dict[str, Any] | None = None
    created_at: datetime


class ResearchClaimResponse(BaseModel):
    id: str
    session_id: str
    execution_id: str | None
    claim_text: str
    claim_type: str
    verification_status: str
    confidence: float
    evidence_ids: list[str] = Field(default_factory=list)
    created_at: datetime


class ContradictionResponse(BaseModel):
    id: str
    session_id: str
    execution_id: str | None
    evidence_a_id: str | None
    evidence_b_id: str | None
    reason: str
    temporal_or_scope_note: str | None
    status: str
    created_at: datetime


class ResearchGapResponse(BaseModel):
    id: str
    session_id: str
    execution_id: str | None
    gap_type: str
    description: str
    severity: str
    status: str
    created_at: datetime
