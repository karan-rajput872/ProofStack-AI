"""Orchestration service for multi-agent research executions."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import time
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.base import AgentContext, BaseResearchAgent
from app.agents.registry import get_default_agents
from app.core.config import Settings
from app.core.database import get_session_factory
from app.integrations.irys_adapter import IrysAdapter
from app.models.research import (
    AgentExecution,
    BlackboardSnapshotMetadata,
    ClaimEvidenceLink,
    ContradictionRecord,
    EvidenceRecord,
    ExecutionEvent,
    ResearchClaim,
    ResearchExecution,
    ResearchGap,
    ResearchSession,
    ResearchSource,
)
from app.repositories.research_session_repo import ResearchSessionRepository
from app.schemas.execution import (
    AgentExecutionView,
    ExecutionEventView,
    ExecutionResponse,
    ExecutionResultsResponse,
)
from app.services.llm_provider import build_llm_provider


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _to_execution_response(
    exe: ResearchExecution, agents: list[AgentExecution]
) -> ExecutionResponse:
    return ExecutionResponse(
        id=exe.id,
        session_id=exe.session_id,
        execution_number=exe.execution_number,
        status=exe.status,
        execution_mode=exe.execution_mode,  # type: ignore[arg-type]
        started_at=exe.started_at,
        completed_at=exe.completed_at,
        duration_ms=exe.duration_ms,
        error_code=exe.error_code,
        error_message=exe.error_message,
        summary_text=exe.summary_text,
        created_at=exe.created_at,
        agent_executions=[
            AgentExecutionView(
                id=a.id,
                agent_type=a.agent_type,
                status=a.status,
                task_description=a.task_description,
                started_at=a.started_at,
                completed_at=a.completed_at,
                retry_count=a.retry_count,
                output_reference=a.output_reference,
                error_message=a.error_message,
            )
            for a in agents
        ],
    )


class ResearchExecutionService:
    """Coordinates research execution lifecycle, agent runs, and result persistence."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self._db = db
        self._settings = settings
        self._session_repo = ResearchSessionRepository(db)

    def _get_owned_session(
        self, workspace_id: str, session_id: str
    ) -> ResearchSession:
        session_obj = self._session_repo.get_for_workspace(session_id, workspace_id)
        if session_obj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Research session not found.",
            )
        return session_obj

    def _emit_event(
        self,
        session_id: str,
        execution_id: str,
        event_type: str,
        message: str,
        *,
        agent_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        ev = ExecutionEvent(
            session_id=session_id,
            execution_id=execution_id,
            event_type=event_type,
            agent_id=agent_id,
            message=message,
            metadata_json=metadata,
        )
        self._db.add(ev)
        self._db.commit()

    def create_execution(
        self,
        workspace_id: str,
        session_id: str,
        *,
        requested_mode: str | None = None,
    ) -> ResearchExecution:
        session_obj = self._get_owned_session(workspace_id, session_id)
        if session_obj.status == "archived":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot start execution on an archived session.",
            )

        active_exe = self._db.scalar(
            select(ResearchExecution).where(
                ResearchExecution.session_id == session_id,
                ResearchExecution.status.in_(["queued", "running"]),
            )
        )
        if active_exe is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An execution is already queued or running for this session.",
            )

        mode = requested_mode or session_obj.execution_mode
        if mode == "live":
            if not self._settings.active_llm_key_configured():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Live execution mode requires a configured LLM provider API key.",
                )
            irys_status = IrysAdapter(self._settings).get_status()
            if not irys_status.operational:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Live Irys integration is not operational: {irys_status.detail}",
                )

        max_num = self._db.scalar(
            select(func.max(ResearchExecution.execution_number)).where(
                ResearchExecution.session_id == session_id
            )
        )
        next_num = int(max_num or 0) + 1

        exe = ResearchExecution(
            session_id=session_id,
            execution_number=next_num,
            status="queued",
            execution_mode=mode,
            config_metadata={"irys_mode": self._settings.irys_integration_mode},
        )
        self._db.add(exe)
        session_obj.status = "queued"
        self._db.add(session_obj)
        self._db.commit()
        self._db.refresh(exe)

        self._emit_event(
            session_id,
            exe.id,
            "execution_created",
            f"Execution #{next_num} queued in {mode} mode.",
        )
        from app.services.research_run_service import ResearchRunService

        ResearchRunService(self._db, self._settings).sync_from_execution(exe, workspace_id)
        return exe

    def run_execution(
        self,
        execution_id: str,
        *,
        agents: list[BaseResearchAgent] | None = None,
    ) -> ExecutionResponse:
        exe = self._db.get(ResearchExecution, execution_id)
        if exe is None:
            raise HTTPException(status_code=404, detail="Execution not found.")
        session_obj = self._db.get(ResearchSession, exe.session_id)
        if session_obj is None:
            raise HTTPException(status_code=404, detail="Session not found.")

        t0 = time.monotonic()
        exe.status = "running"
        exe.started_at = _utcnow()
        session_obj.status = "running"
        session_obj.started_at = session_obj.started_at or _utcnow()
        self._db.commit()

        adapter = IrysAdapter(self._settings)
        if not session_obj.irys_blackboard_id:
            session_obj.irys_blackboard_id = adapter.initialize_blackboard(
                session_obj.original_task, mode=exe.execution_mode
            )
            self._db.commit()

        # Load extracted evidence records for this session
        sources_by_id = {
            s.id: s
            for s in self._db.scalars(
                select(ResearchSource).where(ResearchSource.session_id == session_obj.id)
            ).all()
        }
        ev_rows = list(
            self._db.scalars(
                select(EvidenceRecord).where(EvidenceRecord.session_id == session_obj.id)
            ).all()
        )
        evidence_items = [
            {
                "id": ev.id,
                "source_id": ev.source_id,
                "filename": sources_by_id[ev.source_id].original_filename
                if ev.source_id in sources_by_id
                else "unknown",
                "text": ev.text,
                "page_number": ev.page_number,
                "section_reference": ev.section_reference,
                "confidence": ev.confidence,
            }
            for ev in ev_rows
        ]

        llm = build_llm_provider(self._settings, exe.execution_mode)
        context = AgentContext(
            session_id=session_obj.id,
            execution_id=exe.id,
            blackboard_id=session_obj.irys_blackboard_id,
            task=session_obj.original_task,
            execution_mode=exe.execution_mode,
            adapter=adapter,
            llm=llm,
            evidence_items=evidence_items,
        )

        agent_list = agents or get_default_agents()
        any_failed = False
        summary_text: str | None = None

        for agent in agent_list:
            # Check cancellation before starting next agent
            self._db.refresh(exe)
            if exe.status == "cancelled":
                self._emit_event(
                    session_obj.id,
                    exe.id,
                    "execution_cancelled",
                    "Execution cancelled by user.",
                )
                break

            agent_row = AgentExecution(
                execution_id=exe.id,
                agent_type=agent.agent_type,
                status="running",
                task_description=agent.responsibility,
                started_at=_utcnow(),
            )
            self._db.add(agent_row)
            self._db.commit()
            self._db.refresh(agent_row)

            self._emit_event(
                session_obj.id,
                exe.id,
                "agent_started",
                f"Started {agent.agent_type} agent.",
                agent_id=agent.agent_id,
            )

            last_err: Exception | None = None
            result = None
            for attempt in range(agent.max_retries + 1):
                try:
                    result = agent.run(context)
                    agent_row.retry_count = attempt
                    break
                except Exception as exc:
                    last_err = exc
                    agent_row.retry_count = attempt

            if result is not None:
                agent_row.status = "completed"
                agent_row.completed_at = _utcnow()
                agent_row.output_reference = (
                    result.entries_written[0] if result.entries_written else None
                )
                agent_row.result_metadata = {"summary": result.summary}
                if agent.agent_type == "synthesis":
                    summary_text = result.structured_output.get("summary_text")
                self._db.commit()
                self._emit_event(
                    session_obj.id,
                    exe.id,
                    "agent_progress",
                    result.summary,
                    agent_id=agent.agent_id,
                )
            else:
                any_failed = True
                agent_row.status = "failed"
                agent_row.completed_at = _utcnow()
                agent_row.error_message = f"{type(last_err).__name__}: {str(last_err)[:200]}"
                self._db.commit()
                self._emit_event(
                    session_obj.id,
                    exe.id,
                    "agent_failed",
                    f"{agent.agent_type} agent failed: {type(last_err).__name__}",
                    agent_id=agent.agent_id,
                )

        # Persist claims, contradictions, and gaps produced during execution
        self._persist_findings(session_obj.id, exe.id, context)

        # Save Blackboard snapshot metadata
        try:
            bb_state = adapter.retrieve_state(
                session_obj.irys_blackboard_id, mode=exe.execution_mode
            )
            state_hash = hashlib.sha256(
                json.dumps(
                    [e.model_dump() for e in bb_state.entries], sort_keys=True
                ).encode("utf-8")
            ).hexdigest()
            self._db.add(
                BlackboardSnapshotMetadata(
                    session_id=session_obj.id,
                    blackboard_id=session_obj.irys_blackboard_id,
                    state_hash=state_hash,
                    entry_count=bb_state.entry_count,
                    metadata_json={"mode": bb_state.mode},
                )
            )
        except Exception:
            pass

        self._db.refresh(exe)
        if exe.status != "cancelled":
            exe.status = "partially_completed" if any_failed else "completed"
            session_obj.status = exe.status
            exe.completed_at = _utcnow()
            session_obj.completed_at = exe.completed_at
            exe.duration_ms = int((time.monotonic() - t0) * 1000)
            exe.summary_text = summary_text or (
                "Execution partially completed; inspect agent errors and research gaps."
                if any_failed
                else "Execution completed."
            )
            self._db.commit()
            self._emit_event(
                session_obj.id,
                exe.id,
                "execution_completed" if not any_failed else "execution_partially_completed",
                exe.summary_text[:240],
            )
            self._sync_intelligence_non_blocking(session_obj, exe, adapter)
            from app.services.research_run_service import ResearchRunService

            ResearchRunService(self._db, self._settings).sync_from_execution(
                exe, session_obj.workspace_id
            )

        return self.get_execution(session_obj.workspace_id, exe.id)

    def _sync_intelligence_non_blocking(
        self,
        session_obj: ResearchSession,
        exe: ResearchExecution,
        adapter: IrysAdapter,
    ) -> None:
        """Phase 3F: Synchronize knowledge graph, discovery, topics, and Blackboard without failing execution."""
        from app.schemas.blackboard import BlackboardEntryCreate
        from app.services.claim_intelligence_service import ClaimEvidenceService
        from app.services.knowledge_graph_sync_service import KnowledgeGraphSyncService
        from app.services.relationship_discovery_service import RelationshipDiscoveryService
        from app.services.research_discovery_service import ResearchDiscoveryService

        sync_summary = None
        try:
            claim_svc = ClaimEvidenceService(self._db)
            exe_claims = list(
                self._db.scalars(
                    select(ResearchClaim).where(ResearchClaim.execution_id == exe.id)
                ).all()
            )
            for cl in exe_claims:
                claim_svc.assess_claim(
                    session_obj.workspace_id,
                    session_obj.id,
                    cl.id,
                    actor_id="phase3_sync",
                )

            sync_summary = KnowledgeGraphSyncService(self._db).sync_session(
                session_obj.workspace_id, session_obj.id
            )
            RelationshipDiscoveryService(self._db, self._settings).discover_relationships(
                session_obj.workspace_id, session_obj.id, include_ai=False
            )
            discovery = ResearchDiscoveryService(self._db)
            discovery.discover_topics(session_obj.workspace_id, session_obj.id)
            discovery.generate_recommendations(session_obj.workspace_id, session_obj.id)
            self._emit_event(
                session_obj.id,
                exe.id,
                "intelligence_synced",
                f"Knowledge graph synced ({sync_summary.nodes_created} created, {sync_summary.edges_created} edges).",
            )
        except Exception as exc:
            self._emit_event(
                session_obj.id,
                exe.id,
                "intelligence_sync_warning",
                f"Non-blocking intelligence sync warning: {type(exc).__name__}",
            )

        if session_obj.irys_blackboard_id and sync_summary is not None:
            try:
                adapter.write_entry(
                    session_obj.irys_blackboard_id,
                    BlackboardEntryCreate(
                        entry_type="decision",
                        label="Knowledge Graph Sync",
                        content=(
                            f"Execution {exe.id} synced to Knowledge Graph: "
                            f"{sync_summary.nodes_created} new nodes, {sync_summary.edges_created} new edges."
                        ),
                        agent_id="phase3_sync",
                        confidence=0.9,
                    ),
                    mode=exe.execution_mode,
                )
            except Exception:
                pass

    def _persist_findings(
        self, session_id: str, execution_id: str, context: AgentContext
    ) -> None:
        for claim_data in context.claims:
            claim = ResearchClaim(
                session_id=session_id,
                execution_id=execution_id,
                claim_text=claim_data["claim_text"],
                claim_type=claim_data.get("claim_type", "empirical"),
                verification_status=claim_data.get("verification_status", "pending_verification"),
                confidence=float(claim_data.get("confidence", 0.5)),
            )
            self._db.add(claim)
            self._db.flush()
            for ev_id in claim_data.get("supporting_evidence_ids", []):
                self._db.add(
                    ClaimEvidenceLink(
                        claim_id=claim.id,
                        evidence_id=ev_id,
                        relationship_type="supports",
                    )
                )

        for con in context.contradictions:
            self._db.add(
                ContradictionRecord(
                    session_id=session_id,
                    execution_id=execution_id,
                    evidence_a_id=con.get("evidence_a_id"),
                    evidence_b_id=con.get("evidence_b_id"),
                    reason=con["reason"],
                    temporal_or_scope_note=con.get("temporal_or_scope_note"),
                    status="unresolved",
                )
            )

        for gap in context.gaps:
            self._db.add(
                ResearchGap(
                    session_id=session_id,
                    execution_id=execution_id,
                    gap_type=gap["gap_type"],
                    description=gap["description"],
                    severity=gap.get("severity", "medium"),
                    status="open",
                )
            )
        self._db.commit()

    def list_executions(
        self, workspace_id: str, session_id: str
    ) -> list[ExecutionResponse]:
        self._get_owned_session(workspace_id, session_id)
        exes = list(
            self._db.scalars(
                select(ResearchExecution)
                .where(ResearchExecution.session_id == session_id)
                .order_by(ResearchExecution.execution_number.desc())
            ).all()
        )
        return [self._hydrate_execution(exe) for exe in exes]

    def _hydrate_execution(self, exe: ResearchExecution) -> ExecutionResponse:
        agents = list(
            self._db.scalars(
                select(AgentExecution).where(AgentExecution.execution_id == exe.id)
            ).all()
        )
        return _to_execution_response(exe, agents)

    def get_execution(self, workspace_id: str, execution_id: str) -> ExecutionResponse:
        exe = self._db.get(ResearchExecution, execution_id)
        if exe is None:
            raise HTTPException(status_code=404, detail="Execution not found.")
        self._get_owned_session(workspace_id, exe.session_id)
        return self._hydrate_execution(exe)

    def get_events(
        self, workspace_id: str, execution_id: str
    ) -> list[ExecutionEventView]:
        exe = self._db.get(ResearchExecution, execution_id)
        if exe is None:
            raise HTTPException(status_code=404, detail="Execution not found.")
        self._get_owned_session(workspace_id, exe.session_id)
        rows = list(
            self._db.scalars(
                select(ExecutionEvent)
                .where(ExecutionEvent.execution_id == execution_id)
                .order_by(ExecutionEvent.created_at.asc())
            ).all()
        )
        return [
            ExecutionEventView(
                id=r.id,
                session_id=r.session_id,
                execution_id=r.execution_id,
                event_type=r.event_type,
                agent_id=r.agent_id,
                message=r.message,
                metadata_json=r.metadata_json,
                created_at=r.created_at,
            )
            for r in rows
        ]

    def get_results(
        self, workspace_id: str, execution_id: str
    ) -> ExecutionResultsResponse:
        exe = self._db.get(ResearchExecution, execution_id)
        if exe is None:
            raise HTTPException(status_code=404, detail="Execution not found.")
        session_obj = self._get_owned_session(workspace_id, exe.session_id)

        claims = [
            {
                "id": c.id,
                "claim_text": c.claim_text,
                "claim_type": c.claim_type,
                "verification_status": c.verification_status,
                "confidence": c.confidence,
            }
            for c in self._db.scalars(
                select(ResearchClaim).where(ResearchClaim.execution_id == execution_id)
            ).all()
        ]
        evidence = [
            {
                "id": ev.id,
                "source_id": ev.source_id,
                "text": ev.text,
                "page_number": ev.page_number,
                "section_reference": ev.section_reference,
                "extraction_method": ev.extraction_method,
                "confidence": ev.confidence,
            }
            for ev in self._db.scalars(
                select(EvidenceRecord).where(EvidenceRecord.session_id == session_obj.id)
            ).all()
        ]
        contradictions = [
            {
                "id": con.id,
                "evidence_a_id": con.evidence_a_id,
                "evidence_b_id": con.evidence_b_id,
                "reason": con.reason,
                "temporal_or_scope_note": con.temporal_or_scope_note,
                "status": con.status,
            }
            for con in self._db.scalars(
                select(ContradictionRecord).where(
                    ContradictionRecord.execution_id == execution_id
                )
            ).all()
        ]
        gaps = [
            {
                "id": g.id,
                "gap_type": g.gap_type,
                "description": g.description,
                "severity": g.severity,
                "status": g.status,
            }
            for g in self._db.scalars(
                select(ResearchGap).where(ResearchGap.execution_id == execution_id)
            ).all()
        ]

        return ExecutionResultsResponse(
            execution=self._hydrate_execution(exe),
            blackboard_id=session_obj.irys_blackboard_id,
            claims=claims,
            evidence=evidence,
            contradictions=contradictions,
            gaps=gaps,
        )

    def cancel_execution(
        self, workspace_id: str, execution_id: str
    ) -> ExecutionResponse:
        exe = self._db.get(ResearchExecution, execution_id)
        if exe is None:
            raise HTTPException(status_code=404, detail="Execution not found.")
        session_obj = self._get_owned_session(workspace_id, exe.session_id)
        if exe.status in ("completed", "failed", "cancelled"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot cancel execution in '{exe.status}' state.",
            )
        exe.status = "cancelled"
        exe.completed_at = _utcnow()
        session_obj.status = "cancelled"
        self._db.commit()
        self._emit_event(
            session_obj.id,
            exe.id,
            "execution_cancelled",
            "Execution cancelled.",
        )
        return self._hydrate_execution(exe)


def run_execution_in_background(execution_id: str, settings: Settings) -> None:
    """Background worker entrypoint using an independent database session."""
    factory = get_session_factory(settings)
    db = factory()
    try:
        ResearchExecutionService(db, settings).run_execution(execution_id)
    finally:
        db.close()
