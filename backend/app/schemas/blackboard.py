"""Typed application-level schemas for Irys Blackboard integration."""

from typing import Any, Literal

from pydantic import BaseModel, Field

AppEntryType = Literal[
    "research_objective",
    "task_decomposition",
    "agent_finding",
    "evidence_reference",
    "claim",
    "contradiction",
    "research_gap",
    "signal",
    "decision",
    "execution_summary",
]

NativeBlackboardType = Literal[
    "observation",
    "analysis",
    "calculation",
    "strategy",
    "gap",
]


class BlackboardSourceRef(BaseModel):
    document: str
    section: str | None = None
    evidence: str | None = None


class BlackboardEntryCreate(BaseModel):
    entry_type: AppEntryType
    label: str | None = Field(default=None, max_length=120)
    content: str = Field(..., min_length=1)
    agent_id: str = "proofstack"
    source: BlackboardSourceRef | None = None
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)
    tags: list[str] = Field(default_factory=list)
    opens_questions: list[str] = Field(default_factory=list)
    supports_entries: list[str] = Field(default_factory=list)
    contradicts_entries: list[str] = Field(default_factory=list)
    addresses_signals: list[str] = Field(default_factory=list)


class BlackboardEntryView(BaseModel):
    id: str
    type: str
    app_type: str | None = None
    label: str | None = None
    content: str
    confidence: float = 0.7
    status: str = "active"
    source: dict[str, Any] | None = None
    tags: list[str] = Field(default_factory=list)
    created_by: dict[str, Any] | str | None = None


class BlackboardSignalView(BaseModel):
    id: str
    type: str
    content: str
    priority: str = "medium"
    status: str = "open"
    origin_entry: str = ""


class BlackboardStateView(BaseModel):
    blackboard_id: str
    task: str
    mode: Literal["demo", "mcp_stdio"]
    entry_count: int
    open_signal_count: int
    disputed_count: int
    entries: list[BlackboardEntryView] = Field(default_factory=list)
    signals: list[BlackboardSignalView] = Field(default_factory=list)
    documents: list[dict[str, Any]] = Field(default_factory=list)
    summary: dict[str, Any] = Field(default_factory=dict)
    persistence_note: str = (
        "Local JSON persistence via .blackboard/<id>/state.json (not blockchain storage)."
    )
