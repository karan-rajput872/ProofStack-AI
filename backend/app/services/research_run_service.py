"""Phase 4A & 4D ResearchRun lifecycle, reproducibility manifest, replay, and comparison service."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.registry import get_default_agents
from app.core.config import Settings
from app.models.knowledge_graph import ClaimAssessment, KnowledgeGraphEdge, KnowledgeGraphNode
from app.models.reproducibility import ResearchRun, ResearchRunComparison
from app.models.research import (
    AgentExecution,
    ContradictionRecord,
    EvidenceRecord,
    ResearchClaim,
    ResearchExecution,
    ResearchGap,
    ResearchSession,
    ResearchSource,
)
from app.repositories.research_session_repo import ResearchSessionRepository
from app.schemas.reproducibility import (
    ResearchRunComparisonResponse,
    ResearchRunManifestResponse,
    ResearchRunResponse,
)

_SENSITIVE_KEY_TOKENS = (
    "key",
    "secret",
    "token",
    "password",
    "credential",
    "authorization",
    "bearer",
    "database_url",
    "connection_string",
    "dsn",
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _redact_string_value(val: str) -> str:
    lowered = val.strip().lower()
    if lowered.startswith("bearer "):
        return "[REDACTED]"
    if "://" in val and "@" in val.split("://", 1)[1].split("/", 1)[0]:
        return "[REDACTED]"
    return val


def redact_secrets(payload: Any) -> Any:
    """Recursively redact sensitive keys and credential-bearing values from configuration snapshots."""
    if isinstance(payload, dict):
        cleaned: dict[str, Any] = {}
        for k, v in payload.items():
            lowered = str(k).lower()
            if any(tok in lowered for tok in _SENSITIVE_KEY_TOKENS):
                cleaned[k] = "[REDACTED]" if v else None
            else:
                cleaned[k] = redact_secrets(v)
        return cleaned
    if isinstance(payload, list):
        return [redact_secrets(item) for item in payload]
    if isinstance(payload, str):
        return _redact_string_value(payload)
    return payload


def _to_run_response(run: ResearchRun) -> ResearchRunResponse:
    return ResearchRunResponse(
        id=run.id,
        workspace_id=run.workspace_id,
        research_session_id=run.research_session_id,
        execution_id=run.execution_id,
        run_number=run.run_number,
        status=run.status,
        execution_mode=run.execution_mode,
        initiated_by=run.initiated_by,
        configuration_snapshot=run.configuration_snapshot or {},
        agent_configuration_snapshot=run.agent_configuration_snapshot or {},
        provider_configuration_snapshot=run.provider_configuration_snapshot or {},
        source_manifest=run.source_manifest or [],
        execution_summary=run.execution_summary,
        result_manifest=run.result_manifest,
        error_summary=run.error_summary,
        duration_ms=run.duration_ms,
        schema_version=run.schema_version,
        reproducibility_status=run.reproducibility_status,
        reproduced_from_run_id=run.reproduced_from_run_id,
        started_at=run.started_at,
        completed_at=run.completed_at,
        failed_at=run.failed_at,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


class ResearchRunService:
    """Manages ResearchRun lifecycle, reproducibility manifests, replay, and run comparisons."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self._db = db
        self._settings = settings
        self._session_repo = ResearchSessionRepository(db)

    def _require_session(self, workspace_id: str, session_id: str) -> ResearchSession:
        session_obj = self._session_repo.get_for_workspace(session_id, workspace_id)
        if session_obj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Research session not found.",
            )
        return session_obj

    def _require_run(self, workspace_id: str, run_id: str) -> ResearchRun:
        run = self._db.scalar(
            select(ResearchRun).where(
                ResearchRun.id == run_id,
                ResearchRun.workspace_id == workspace_id,
            )
        )
        if run is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Research run not found.",
            )
        return run

    def build_snapshots(
        self,
        session_obj: ResearchSession,
        execution_mode: str,
        notes: str | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
        config_snapshot = redact_secrets(
            {
                "app_version": self._settings.app_version,
                "execution_mode": execution_mode,
                "irys_integration_mode": self._settings.irys_integration_mode,
                "irys_blackboard_id": session_obj.irys_blackboard_id,
                "task_sha256": hashlib.sha256(session_obj.original_task.encode("utf-8")).hexdigest(),
                "notes": notes,
            }
        )
        agents = get_default_agents()
        agent_snapshot = {
            "agent_count": len(agents),
            "agents": [
                {
                    "agent_type": getattr(a, "agent_type", type(a).__name__),
                    "class_name": type(a).__name__,
                }
                for a in agents
            ],
        }
        provider_snapshot = redact_secrets(
            {
                "llm_provider": self._settings.llm_provider if execution_mode == "live" else "deterministic_demo",
                "live_key_configured": self._settings.active_llm_key_configured(),
                "api_key": None,
                "irys_integration_mode": self._settings.irys_integration_mode,
            }
        )
        sources = list(
            self._db.scalars(
                select(ResearchSource)
                .where(ResearchSource.session_id == session_obj.id)
                .order_by(ResearchSource.created_at.asc())
            ).all()
        )
        source_manifest = [
            {
                "source_id": s.id,
                "filename": s.original_filename,
                "source_type": s.source_type,
                "sha256_checksum": s.sha256_checksum,
                "mime_type": s.mime_type,
                "file_size_bytes": s.file_size_bytes,
                "ingestion_status": s.ingestion_status,
            }
            for s in sources
        ]
        return config_snapshot, agent_snapshot, provider_snapshot, source_manifest

    def create_run_record(
        self,
        workspace_id: str,
        session_id: str,
        *,
        execution_mode: str,
        initiated_by: str,
        execution_id: str | None = None,
        notes: str | None = None,
        reproduced_from_run_id: str | None = None,
        reproducibility_status: str = "configuration_replay",
    ) -> ResearchRun:
        session_obj = self._require_session(workspace_id, session_id)
        max_num = self._db.scalar(
            select(func.max(ResearchRun.run_number)).where(
                ResearchRun.research_session_id == session_id
            )
        )
        next_num = int(max_num or 0) + 1
        cfg, agents_snap, prov_snap, src_manifest = self.build_snapshots(
            session_obj, execution_mode, notes=notes
        )
        run = ResearchRun(
            workspace_id=workspace_id,
            research_session_id=session_id,
            execution_id=execution_id,
            run_number=next_num,
            status="queued",
            execution_mode=execution_mode,
            initiated_by=initiated_by,
            configuration_snapshot=cfg,
            agent_configuration_snapshot=agents_snap,
            provider_configuration_snapshot=prov_snap,
            source_manifest=src_manifest,
            schema_version="1.0",
            reproducibility_status=reproducibility_status,
            reproduced_from_run_id=reproduced_from_run_id,
        )
        self._db.add(run)
        self._db.commit()
        self._db.refresh(run)
        return run

    def sync_from_execution(self, exe: ResearchExecution, workspace_id: str) -> ResearchRun:
        """Create or update the ResearchRun linked to a ResearchExecution."""
        run = self._db.scalar(
            select(ResearchRun).where(ResearchRun.execution_id == exe.id)
        )
        session_obj = self._db.get(ResearchSession, exe.session_id)
        if run is None:
            if session_obj is None:
                raise HTTPException(status_code=404, detail="Research session not found.")
            run = self.create_run_record(
                workspace_id,
                exe.session_id,
                execution_mode=exe.execution_mode,
                initiated_by=workspace_id,
                execution_id=exe.id,
                reproducibility_status=(
                    "exact_replay" if exe.execution_mode == "demo" else "configuration_replay"
                ),
            )

        mapped_status = exe.status
        if mapped_status == "partially_completed":
            mapped_status = "completed"
        run.status = mapped_status
        run.started_at = exe.started_at
        if mapped_status in ("completed", "cancelled"):
            run.completed_at = exe.completed_at or _utcnow()
        elif mapped_status == "failed":
            run.failed_at = exe.completed_at or _utcnow()
            run.error_summary = exe.error_message
        run.duration_ms = exe.duration_ms
        run.execution_summary = exe.summary_text
        if session_obj is not None:
            run.result_manifest = self._build_result_manifest(session_obj.id, exe.id)
        self._db.commit()
        self._db.refresh(run)
        return run

    def _build_result_manifest(self, session_id: str, execution_id: str) -> dict[str, Any]:
        claims = list(
            self._db.scalars(
                select(ResearchClaim).where(ResearchClaim.execution_id == execution_id)
            ).all()
        )
        if not claims:
            claims = list(
                self._db.scalars(
                    select(ResearchClaim).where(ResearchClaim.session_id == session_id)
                ).all()
            )
        evidence = list(
            self._db.scalars(
                select(EvidenceRecord).where(EvidenceRecord.session_id == session_id)
            ).all()
        )
        contradictions = list(
            self._db.scalars(
                select(ContradictionRecord).where(ContradictionRecord.session_id == session_id)
            ).all()
        )
        gaps = list(
            self._db.scalars(
                select(ResearchGap).where(ResearchGap.session_id == session_id)
            ).all()
        )
        assessments = list(
            self._db.scalars(
                select(ClaimAssessment).where(ClaimAssessment.research_session_id == session_id)
            ).all()
        )
        node_count = int(
            self._db.scalar(
                select(func.count(KnowledgeGraphNode.id)).where(
                    KnowledgeGraphNode.research_session_id == session_id
                )
            )
            or 0
        )
        edge_count = int(
            self._db.scalar(
                select(func.count(KnowledgeGraphEdge.id)).where(
                    KnowledgeGraphEdge.research_session_id == session_id
                )
            )
            or 0
        )
        agent_rows = list(
            self._db.scalars(
                select(AgentExecution).where(AgentExecution.execution_id == execution_id)
            ).all()
        )
        return {
            "execution_id": execution_id,
            "claim_ids": [c.id for c in claims],
            "claims": [
                {
                    "id": c.id,
                    "claim_text": c.claim_text,
                    "status": c.verification_status,
                    "confidence_score": c.confidence,
                }
                for c in claims
            ],
            "evidence_count": len(evidence),
            "contradiction_count": len(contradictions),
            "gap_count": len(gaps),
            "assessment_count": len(assessments),
            "graph_node_count": node_count,
            "graph_edge_count": edge_count,
            "agent_statuses": {a.agent_type: a.status for a in agent_rows},
        }

    def list_runs(self, workspace_id: str, session_id: str) -> list[ResearchRunResponse]:
        self._require_session(workspace_id, session_id)
        rows = list(
            self._db.scalars(
                select(ResearchRun)
                .where(
                    ResearchRun.workspace_id == workspace_id,
                    ResearchRun.research_session_id == session_id,
                )
                .order_by(ResearchRun.run_number.desc())
            ).all()
        )
        return [_to_run_response(r) for r in rows]

    def list_workspace_runs(self, workspace_id: str, limit: int = 20) -> list[ResearchRunResponse]:
        rows = list(
            self._db.scalars(
                select(ResearchRun)
                .where(ResearchRun.workspace_id == workspace_id)
                .order_by(ResearchRun.created_at.desc())
                .limit(limit)
            ).all()
        )
        return [_to_run_response(r) for r in rows]

    def get_run(self, workspace_id: str, run_id: str) -> ResearchRunResponse:
        return _to_run_response(self._require_run(workspace_id, run_id))

    def get_run_manifest(self, workspace_id: str, run_id: str) -> ResearchRunManifestResponse:
        run = self._require_run(workspace_id, run_id)
        current_sources = {
            s.id: s.sha256_checksum
            for s in self._db.scalars(
                select(ResearchSource).where(ResearchSource.session_id == run.research_session_id)
            ).all()
        }
        recorded_sources = {
            item["source_id"]: item.get("sha256_checksum")
            for item in (run.source_manifest or [])
            if "source_id" in item
        }
        sources_match = current_sources == recorded_sources
        caveats: list[str] = []
        notes: list[str] = [
            f"Run #{run.run_number} recorded under schema v{run.schema_version}.",
            f"Execution mode: {run.execution_mode}.",
        ]
        if not sources_match:
            caveats.append(
                "Current session sources differ from the recorded source manifest (added, removed, or modified)."
            )
        if run.execution_mode == "live":
            caveats.append(
                "Live LLM outputs are inherently non-deterministic; only configuration replay is guaranteed."
            )
            exact = False
        else:
            exact = sources_match
            if exact:
                notes.append("Deterministic demo mode with identical source checksums supports exact replay.")
        return ResearchRunManifestResponse(
            run=_to_run_response(run),
            reproducibility_notes=notes,
            exact_reproduction_possible=exact,
            caveats=caveats,
        )

    def cancel_run(self, workspace_id: str, run_id: str) -> ResearchRunResponse:
        run = self._require_run(workspace_id, run_id)
        if run.status in ("completed", "failed", "cancelled"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot cancel run in '{run.status}' state.",
            )
        run.status = "cancelled"
        run.completed_at = _utcnow()
        self._db.commit()
        self._db.refresh(run)
        return _to_run_response(run)

    def create_and_execute_run(
        self,
        workspace_id: str,
        session_id: str,
        *,
        execution_mode: str | None = None,
        notes: str | None = None,
        reproduced_from_run_id: str | None = None,
        reproducibility_status: str | None = None,
    ) -> ResearchRunResponse:
        from app.services.execution_service import ResearchExecutionService

        exec_svc = ResearchExecutionService(self._db, self._settings)
        exe = exec_svc.create_execution(
            workspace_id, session_id, requested_mode=execution_mode
        )
        repro_status = reproducibility_status or (
            "exact_replay" if exe.execution_mode == "demo" else "configuration_replay"
        )
        run = self._db.scalar(
            select(ResearchRun).where(ResearchRun.execution_id == exe.id)
        )
        if run is not None:
            run.reproducibility_status = repro_status
            run.reproduced_from_run_id = reproduced_from_run_id
            if notes is not None:
                cfg = dict(run.configuration_snapshot or {})
                cfg["notes"] = notes
                run.configuration_snapshot = cfg
            self._db.commit()
        else:
            self.create_run_record(
                workspace_id,
                session_id,
                execution_mode=exe.execution_mode,
                initiated_by=workspace_id,
                execution_id=exe.id,
                notes=notes,
                reproduced_from_run_id=reproduced_from_run_id,
                reproducibility_status=repro_status,
            )
        exec_svc.run_execution(exe.id)
        self._db.refresh(exe)
        run = self.sync_from_execution(exe, workspace_id)
        return _to_run_response(run)

    def reproduce_run(
        self,
        workspace_id: str,
        run_id: str,
        *,
        execution_mode: str | None = None,
        notes: str | None = None,
    ) -> ResearchRunResponse:
        source_run = self._require_run(workspace_id, run_id)
        target_mode = execution_mode or source_run.execution_mode
        if target_mode == "live" and not self._settings.active_llm_key_configured():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Reproduction in live mode is blocked: no configured LLM API key.",
            )

        current_sources = {
            s.id: s.sha256_checksum
            for s in self._db.scalars(
                select(ResearchSource).where(
                    ResearchSource.session_id == source_run.research_session_id
                )
            ).all()
        }
        recorded_sources = {
            item["source_id"]: item.get("sha256_checksum")
            for item in (source_run.source_manifest or [])
            if "source_id" in item
        }
        if current_sources != recorded_sources:
            repro_status = "partial_reproduction"
        elif target_mode == "demo":
            repro_status = "exact_replay"
        else:
            repro_status = "configuration_replay"

        combined_notes = notes or f"Reproduced from run #{source_run.run_number} ({source_run.id})."
        return self.create_and_execute_run(
            workspace_id,
            source_run.research_session_id,
            execution_mode=target_mode,
            notes=combined_notes,
            reproduced_from_run_id=source_run.id,
            reproducibility_status=repro_status,
        )

    def compare_runs(
        self, workspace_id: str, run_a_id: str, run_b_id: str
    ) -> ResearchRunComparisonResponse:
        run_a = self._require_run(workspace_id, run_a_id)
        run_b = self._require_run(workspace_id, run_b_id)
        if run_a.research_session_id != run_b.research_session_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot compare runs from different research sessions.",
            )

        src_a = {s["source_id"]: s for s in (run_a.source_manifest or []) if "source_id" in s}
        src_b = {s["source_id"]: s for s in (run_b.source_manifest or []) if "source_id" in s}
        added_sources = [src_b[sid] for sid in sorted(set(src_b) - set(src_a))]
        removed_sources = [src_a[sid] for sid in sorted(set(src_a) - set(src_b))]
        changed_sources = [
            {"source_id": sid, "before": src_a[sid], "after": src_b[sid]}
            for sid in sorted(set(src_a) & set(src_b))
            if src_a[sid].get("sha256_checksum") != src_b[sid].get("sha256_checksum")
        ]

        res_a = run_a.result_manifest or {}
        res_b = run_b.result_manifest or {}
        claims_a = {c["claim_text"]: c for c in res_a.get("claims", []) if "claim_text" in c}
        claims_b = {c["claim_text"]: c for c in res_b.get("claims", []) if "claim_text" in c}
        added_claims = [claims_b[t] for t in sorted(set(claims_b) - set(claims_a))]
        removed_claims = [claims_a[t] for t in sorted(set(claims_a) - set(claims_b))]
        changed_claims = [
            {
                "claim_text": t,
                "status_before": claims_a[t].get("status"),
                "status_after": claims_b[t].get("status"),
                "confidence_before": claims_a[t].get("confidence_score"),
                "confidence_after": claims_b[t].get("confidence_score"),
            }
            for t in sorted(set(claims_a) & set(claims_b))
            if (
                claims_a[t].get("status") != claims_b[t].get("status")
                or claims_a[t].get("confidence_score") != claims_b[t].get("confidence_score")
            )
        ]

        config_changes: dict[str, Any] = {}
        cfg_a = run_a.configuration_snapshot or {}
        cfg_b = run_b.configuration_snapshot or {}
        for k in sorted(set(cfg_a) | set(cfg_b)):
            if cfg_a.get(k) != cfg_b.get(k):
                config_changes[k] = {"before": cfg_a.get(k), "after": cfg_b.get(k)}

        diff_payload = {
            "run_a_number": run_a.run_number,
            "run_b_number": run_b.run_number,
            "configuration_changes": config_changes,
            "sources_added": added_sources,
            "sources_removed": removed_sources,
            "sources_changed": changed_sources,
            "claims_added": added_claims,
            "claims_removed": removed_claims,
            "claims_changed": changed_claims,
            "metric_deltas": {
                "evidence_count_delta": int(res_b.get("evidence_count", 0))
                - int(res_a.get("evidence_count", 0)),
                "contradiction_count_delta": int(res_b.get("contradiction_count", 0))
                - int(res_a.get("contradiction_count", 0)),
                "gap_count_delta": int(res_b.get("gap_count", 0))
                - int(res_a.get("gap_count", 0)),
                "graph_node_count_delta": int(res_b.get("graph_node_count", 0))
                - int(res_a.get("graph_node_count", 0)),
                "graph_edge_count_delta": int(res_b.get("graph_edge_count", 0))
                - int(res_a.get("graph_edge_count", 0)),
            },
            "summary": (
                f"Compared Run #{run_a.run_number} vs Run #{run_b.run_number}: "
                f"+{len(added_sources)}/-{len(removed_sources)} sources, "
                f"+{len(added_claims)}/-{len(removed_claims)}/{len(changed_claims)} claims."
            ),
        }

        comp = ResearchRunComparison(
            workspace_id=workspace_id,
            research_session_id=run_a.research_session_id,
            run_a_id=run_a.id,
            run_b_id=run_b.id,
            algorithm_version="v1_deterministic_diff",
            diff_payload=diff_payload,
        )
        self._db.add(comp)
        self._db.commit()
        self._db.refresh(comp)
        return ResearchRunComparisonResponse(
            id=comp.id,
            workspace_id=comp.workspace_id,
            research_session_id=comp.research_session_id,
            run_a_id=comp.run_a_id,
            run_b_id=comp.run_b_id,
            algorithm_version=comp.algorithm_version,
            diff_payload=comp.diff_payload,
            created_at=comp.created_at,
        )
