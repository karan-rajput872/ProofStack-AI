"""Pydantic schemas for ResearchExecution, AgentExecution, ExecutionEvent, and Results."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

ExecutionMode = Literal["demo", "live"]


class ExecutionCreateRequest(BaseModel):
    execution_mode: ExecutionMode | None = None
    run_async: bool = True


class AgentExecutionView(BaseModel):
    id: str
    agent_type: str
    status: str
    task_description: str
    started_at: datetime | None
    completed_at: datetime | None
    retry_count: int
    output_reference: str | None
    error_message: str | None


class ExecutionEventView(BaseModel):
    id: str
    session_id: str
    execution_id: str
    event_type: str
    agent_id: str | None
    message: str
    metadata_json: dict[str, Any] | None = None
    created_at: datetime


class ExecutionResponse(BaseModel):
    id: str
    session_id: str
    execution_number: int
    status: str
    execution_mode: ExecutionMode
    started_at: datetime | None
    completed_at: datetime | None
    duration_ms: int | None
    error_code: str | None
    error_message: str | None
    summary_text: str | None
    created_at: datetime
    agent_executions: list[AgentExecutionView] = Field(default_factory=list)


class ExecutionResultsResponse(BaseModel):
    execution: ExecutionResponse
    blackboard_id: str | None
    claims: list[dict[str, Any]] = Field(default_factory=list)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    contradictions: list[dict[str, Any]] = Field(default_factory=list)
    gaps: list[dict[str, Any]] = Field(default_factory=list)
