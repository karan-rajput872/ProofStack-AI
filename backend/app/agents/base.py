"""Shared base class and typed contracts for ProofStack AI research agents."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.integrations.irys_adapter import IrysAdapter
from app.schemas.blackboard import BlackboardEntryCreate
from app.services.llm_provider import LLMProvider


@dataclass
class AgentContext:
    session_id: str
    execution_id: str
    blackboard_id: str
    task: str
    execution_mode: str
    adapter: IrysAdapter
    llm: LLMProvider
    evidence_items: list[dict[str, Any]] = field(default_factory=list)
    findings: list[dict[str, Any]] = field(default_factory=list)
    claims: list[dict[str, Any]] = field(default_factory=list)
    contradictions: list[dict[str, Any]] = field(default_factory=list)
    gaps: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class AgentResult:
    agent_id: str
    agent_type: str
    status: str
    summary: str
    entries_written: list[str] = field(default_factory=list)
    structured_output: dict[str, Any] = field(default_factory=dict)


class BaseResearchAgent:
    """Common interface for all specialized research agents."""

    agent_type: str = "base"
    responsibility: str = "Base research agent"
    timeout_seconds: float = 30.0
    max_retries: int = 1

    def __init__(self, agent_id: str | None = None) -> None:
        self.agent_id = agent_id or f"{self.agent_type}_agent"

    def write_to_blackboard(
        self, context: AgentContext, entry: BlackboardEntryCreate
    ) -> str:
        view = context.adapter.write_entry(
            context.blackboard_id,
            entry,
            mode=context.execution_mode,
        )
        return view.id

    def run(self, context: AgentContext) -> AgentResult:
        raise NotImplementedError
