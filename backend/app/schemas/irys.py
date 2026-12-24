"""Pydantic schemas for Irys Datachain status, manifest preview, upload approval, and verification."""

from __future__ import annotations

from datetime import datetime
import re
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

_SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")


class IrysStatusResponse(BaseModel):
    enabled: bool
    configured: bool
    sdk_available: bool
    wallet_configured: bool
    rpc_configured: bool = False
    wallet_status: str = "BLOCKED_WALLET_NOT_CONFIGURED"
    funding_status: str = "BLOCKED_WALLET_NOT_CONFIGURED"
    network: str
    token: str
    gateway_url: str
    mainnet_allowed: bool
    is_mock: bool
    status: str
    detail: str


class IrysFundingAssessmentView(BaseModel):
    network: str
    token: str
    bundler_url: str
    payload_bytes: int
    price_atomic: str | None
    balance_atomic: str | None
    sufficient: bool
    funding_required_atomic: str | None
    funding_status: str
    wallet_configured: bool
    address: str | None
    detail: str
    transaction_submitted: bool = False


class IrysEligibilityPreviewResponse(BaseModel):
    research_run_id: str
    artifact_type: str
    schema_version: str
    mime_type: str
    content_size: int
    content_hash: str
    sanitization_status: str
    public_disclosure_warning: str
    network: str
    irys_status: str
    manifest_preview: dict[str, Any]


class IrysUploadRequest(BaseModel):
    approved: bool = Field(..., description="Explicit user approval confirming public Datachain disclosure.")
    approved_content_hash: str | None = Field(
        default=None,
        description="Mandatory 64-hex SHA-256 hash of the exact manifest preview approved by the user.",
    )
    allow_mock: bool = Field(default=False, description="Allow deterministic mock upload in non-live environments.")

    @field_validator("approved_content_hash")
    @classmethod
    def validate_approved_hash(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if not _SHA256_HEX_RE.match(cleaned):
            raise ValueError("approved_content_hash must be a valid 64-character hexadecimal SHA-256 digest.")
        return cleaned

    @model_validator(mode="after")
    def require_hash_for_real_upload(self) -> "IrysUploadRequest":
        if not self.allow_mock and not self.approved_content_hash:
            raise ValueError("approved_content_hash is required for real Irys Datachain uploads.")
        return self


class IrysTransactionView(BaseModel):
    id: str
    artifact_id: str
    network: str
    token: str
    transaction_id: str | None
    uploader_address: str | None
    gateway_url: str | None
    is_mock: bool
    readback_at: datetime | None
    verified_hash: str | None
    verification_result: str
    failure_code: str | None
    failure_message: str | None
    created_at: datetime


class IrysArtifactView(BaseModel):
    id: str
    research_run_id: str
    artifact_type: str
    schema_version: str
    content_hash: str
    content_size: int
    mime_type: str
    sanitization_status: str
    upload_status: str
    verification_status: str
    approved_by: str | None
    approved_at: datetime | None
    created_at: datetime
    transactions: list[IrysTransactionView] = Field(default_factory=list)
