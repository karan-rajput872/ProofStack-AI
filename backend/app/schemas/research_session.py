"""Pydantic schemas for ResearchSession CRUD and lifecycle transitions."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

SessionStatus = Literal[
    "draft",
    "queued",
    "initializing",
    "running",
    "awaiting_input",
    "completed",
    "partially_completed",
    "failed",
    "cancelled",
    "archived",
]

ExecutionMode = Literal["demo", "live"]


class ResearchSessionCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=240)
    original_task: str = Field(..., min_length=10, max_length=8000)
    description: str | None = Field(default=None, max_length=4000)
    execution_mode: ExecutionMode = "demo"


class ResearchSessionUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=240)
    description: str | None = Field(default=None, max_length=4000)
    status: SessionStatus | None = None


class ResearchSessionResponse(BaseModel):
    id: str
    workspace_id: str
    title: str
    original_task: str
    normalized_task: str | None
    description: str | None
    status: SessionStatus
    execution_mode: ExecutionMode
    irys_blackboard_id: str | None
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    archived_at: datetime | None
    error_code: str | None
    error_message: str | None
    source_count: int = 0
    execution_count: int = 0


class ResearchSessionListResponse(BaseModel):
    items: list[ResearchSessionResponse]
    total: int
    limit: int
    offset: int
