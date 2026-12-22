"""Phase 4E Report generation and multi-format export service (Markdown, PDF, DOCX)."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from io import BytesIO
import re
from typing import Any

from docx import Document as DocxDocument
from fastapi import HTTPException, status
from fpdf import FPDF
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.knowledge_graph import (
    ClaimAssessment,
    KnowledgeGraphEdge,
    KnowledgeGraphNode,
    ResearchRecommendation,
    Topic,
    TopicEntityLink,
)
from app.models.reproducibility import (
    ResearchReport,
    ResearchRun,
    ResearchRunComparison,
    SourceVerification,
)
from app.models.research import (
    ContradictionRecord,
    EvidenceRecord,
    ResearchClaim,
    ResearchGap,
    ResearchSession,
    ResearchSource,
)
from app.schemas.reproducibility import ReportGenerateRequest, ResearchReportResponse
from app.services.storage_service import LocalStorageBackend, build_storage_backend

_REPORT_TITLES = {
    "executive_research_summary": "Executive Research Summary",
    "full_evidence_backed_report": "Full Evidence-Backed Research Report",
    "claim_verification_audit": "Claim Verification Audit",
    "contradiction_and_uncertainty_report": "Contradiction and Uncertainty Report",
    "source_provenance_and_verification_report": "Source Provenance and Verification Report",
    "research_run_comparison_report": "Research Run Comparison Report",
    "knowledge_graph_and_discovery_report": "Knowledge Graph and Discovery Report",
}

_FORMAT_EXT = {
    "markdown": ("md", "text/markdown; charset=utf-8"),
    "pdf": ("pdf", "application/pdf"),
    "docx": (
        "docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
}


def _safe_latin1(text: str) -> str:
    return text.encode("latin-1", errors="replace").decode("latin-1")


def _to_report_response(r: ResearchReport) -> ResearchReportResponse:
    return ResearchReportResponse(
        id=r.id,
        workspace_id=r.workspace_id,
        research_session_id=r.research_session_id,
        research_run_id=r.research_run_id,
        report_type=r.report_type,
        report_format=r.report_format,
        report_version=r.report_version,
        template_version=r.template_version,
        title=r.title,
        filename=r.filename,
        storage_reference=r.storage_reference,
        content_hash=r.content_hash,
        file_size_bytes=r.file_size_bytes,
        status=r.status,
        failure_summary=r.failure_summary,
        created_at=r.created_at,
    )


class ReportGenerationService:
    """Generates reproducible, evidence-backed reports in Markdown, PDF, and DOCX."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self._db = db
        self._settings = settings
        self._storage = build_storage_backend(settings)

    def _require_run(self, workspace_id: str, run_id: str) -> tuple[ResearchRun, ResearchSession]:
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
        session_obj = self._db.get(ResearchSession, run.research_session_id)
        if session_obj is None:
            raise HTTPException(status_code=404, detail="Research session not found.")
        return run, session_obj

    def _collect_sections(
        self,
        workspace_id: str,
        run: ResearchRun,
        session_obj: ResearchSession,
        report_type: str,
        compare_run_id: str | None = None,
    ) -> list[tuple[str, list[str]]]:
        sources = list(
            self._db.scalars(
                select(ResearchSource).where(ResearchSource.session_id == session_obj.id)
            ).all()
        )
        verifications = list(
            self._db.scalars(
                select(SourceVerification)
                .where(
                    SourceVerification.workspace_id == workspace_id,
                    SourceVerification.research_session_id == session_obj.id,
                )
                .order_by(SourceVerification.verification_version.desc())
            ).all()
        )
        latest_ver: dict[str, SourceVerification] = {}
        for v in verifications:
            if v.source_id not in latest_ver:
                latest_ver[v.source_id] = v

        claims = list(
            self._db.scalars(
                select(ResearchClaim).where(ResearchClaim.session_id == session_obj.id)
            ).all()
        )
        assessments = list(
            self._db.scalars(
                select(ClaimAssessment)
                .where(
                    ClaimAssessment.workspace_id == workspace_id,
                    ClaimAssessment.research_session_id == session_obj.id,
                )
                .order_by(ClaimAssessment.assessment_version.desc())
            ).all()
        )
        latest_assess: dict[str, ClaimAssessment] = {}
        for a in assessments:
            if a.claim_id not in latest_assess:
                latest_assess[a.claim_id] = a

        evidence = list(
            self._db.scalars(
                select(EvidenceRecord).where(EvidenceRecord.session_id == session_obj.id)
            ).all()
        )
        contradictions = list(
            self._db.scalars(
                select(ContradictionRecord).where(ContradictionRecord.session_id == session_obj.id)
            ).all()
        )
        gaps = list(
            self._db.scalars(
                select(ResearchGap).where(ResearchGap.session_id == session_obj.id)
            ).all()
        )
        topic_ids = list(
            self._db.scalars(
                select(TopicEntityLink.topic_id).where(
                    TopicEntityLink.research_session_id == session_obj.id
                )
            ).all()
        )
        topics = (
            list(self._db.scalars(select(Topic).where(Topic.id.in_(set(topic_ids)))).all())
            if topic_ids
            else []
        )
        recs = list(
            self._db.scalars(
                select(ResearchRecommendation).where(
                    ResearchRecommendation.research_session_id == session_obj.id
                )
            ).all()
        )
        node_count = int(
            self._db.scalar(
                select(func.count(KnowledgeGraphNode.id)).where(
                    KnowledgeGraphNode.research_session_id == session_obj.id
                )
            )
            or 0
        )
        edge_count = int(
            self._db.scalar(
                select(func.count(KnowledgeGraphEdge.id)).where(
                    KnowledgeGraphEdge.research_session_id == session_obj.id
                )
            )
            or 0
        )

        sections: list[tuple[str, list[str]]] = [
            (
                "Run Metadata & Provenance",
                [
                    f"Session: {session_obj.title} ({session_obj.id})",
                    f"Research Task: {session_obj.original_task}",
                    f"Run #{run.run_number} ({run.id}) | Status: {run.status} | Mode: {run.execution_mode}",
                    f"Reproducibility Status: {run.reproducibility_status} | Schema: v{run.schema_version}",
                    f"Generated At (UTC): {datetime.now(timezone.utc).isoformat()}",
                ],
            )
        ]

        if report_type in ("executive_research_summary", "full_evidence_backed_report"):
            sections.append(
                (
                    "Executive Summary",
                    [
                        run.execution_summary or "No execution summary recorded.",
                        f"Total Sources: {len(sources)} | Evidence Items: {len(evidence)} | Claims: {len(claims)}",
                        f"Contradictions: {len(contradictions)} | Research Gaps: {len(gaps)}",
                    ],
                )
            )

        if report_type in (
            "full_evidence_backed_report",
            "claim_verification_audit",
            "executive_research_summary",
        ):
            claim_lines: list[str] = []
            for c in claims:
                a = latest_assess.get(c.id)
                tier = (
                    (a.evidence_summary or {}).get("quality_dimensions", {}).get("overall_quality_tier", "unassessed")
                    if a
                    else "unassessed"
                )
                status_str = a.status if a else c.verification_status
                score_str = f"{a.score:.3f}" if a else f"{c.confidence:.3f}"
                claim_lines.append(
                    f"[{status_str} | score={score_str} | quality={tier}] {c.claim_text}"
                )
                if a and a.reasoning_summary:
                    claim_lines.append(f"  Reasoning: {a.reasoning_summary}")
                if a and a.uncertainty_notes:
                    claim_lines.append(f"  Uncertainty: {a.uncertainty_notes}")
            sections.append(
                ("Claims & Evidence Quality Assessments", claim_lines or ["No claims recorded for this session."])
            )

        if report_type in (
            "full_evidence_backed_report",
            "contradiction_and_uncertainty_report",
        ):
            con_lines = [
                f"[{con.status}] {con.reason}"
                + (f" (Scope: {con.temporal_or_scope_note})" if con.temporal_or_scope_note else "")
                for con in contradictions
            ]
            gap_lines = [f"[{g.severity} | {g.status}] {g.description}" for g in gaps]
            sections.append(("Contradictions", con_lines or ["No contradictions recorded."]))
            sections.append(("Research Gaps & Uncertainty", gap_lines or ["No research gaps recorded."]))

        if report_type in (
            "full_evidence_backed_report",
            "source_provenance_and_verification_report",
        ):
            src_lines: list[str] = []
            for s in sources:
                v = latest_ver.get(s.id)
                v_status = v.verification_status if v else "unverified"
                fam = v.source_family_key if v else f"sha256:{s.sha256_checksum[:16]}"
                src_lines.append(
                    f"{s.original_filename} ({s.source_type}) | SHA-256: {s.sha256_checksum[:16]}... | Verification: {v_status} | Family: {fam}"
                )
            sections.append(
                ("Source Provenance & Verification", src_lines or ["No sources attached to this session."])
            )

        if report_type in ("full_evidence_backed_report", "knowledge_graph_and_discovery_report"):
            kg_lines = [
                f"Knowledge Graph: {node_count} nodes, {edge_count} edges.",
                f"Normalized Topics ({len(topics)}): "
                + (", ".join(t.canonical_name for t in topics) if topics else "none"),
            ]
            for rec in recs:
                kg_lines.append(f"Recommendation [{rec.priority} | {rec.status}]: {rec.title} - {rec.rationale}")
            sections.append(("Knowledge Graph & Discovery", kg_lines))

        if report_type == "research_run_comparison_report":
            comp_lines: list[str] = []
            stmt = select(ResearchRunComparison).where(
                ResearchRunComparison.workspace_id == workspace_id,
                ResearchRunComparison.research_session_id == session_obj.id,
            )
            if compare_run_id:
                stmt = stmt.where(
                    or_(
                        (ResearchRunComparison.run_a_id == run.id)
                        & (ResearchRunComparison.run_b_id == compare_run_id),
                        (ResearchRunComparison.run_a_id == compare_run_id)
                        & (ResearchRunComparison.run_b_id == run.id),
                    )
                )
            comp_row = self._db.scalar(
                stmt.order_by(ResearchRunComparison.created_at.desc())
            )
            if comp_row:
                comp_lines.append(f"Comparison ID: {comp_row.id} ({comp_row.algorithm_version})")
                comp_lines.append(f"Summary: {comp_row.diff_payload.get('summary', '')}")
                comp_lines.append(f"Metric Deltas: {comp_row.diff_payload.get('metric_deltas', {})}")
            elif compare_run_id:
                comp_lines.append(f"Comparison requested against run {compare_run_id}, but no persisted diff was found.")
            else:
                comp_lines.append("No run comparison has been recorded for this session yet.")
            sections.append(("Run Comparison", comp_lines))

        return sections

    def _render_markdown(self, title: str, sections: list[tuple[str, list[str]]]) -> bytes:
        lines = [f"# {title}", ""]
        for heading, items in sections:
            lines.append(f"## {heading}")
            lines.append("")
            for item in items:
                lines.append(f"- {item}")
            lines.append("")
        return "\n".join(lines).encode("utf-8")

    def _render_pdf(self, title: str, sections: list[tuple[str, list[str]]]) -> bytes:
        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()
        pdf.set_font("Helvetica", style="B", size=15)
        pdf.multi_cell(pdf.epw, 8, _safe_latin1(title), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)
        for heading, items in sections:
            pdf.set_font("Helvetica", style="B", size=12)
            pdf.multi_cell(pdf.epw, 7, _safe_latin1(heading), new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", size=10)
            for item in items:
                pdf.multi_cell(pdf.epw, 5.5, _safe_latin1(f"* {item}"), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(2)
        output = pdf.output()
        return bytes(output)

    def _render_docx(self, title: str, sections: list[tuple[str, list[str]]]) -> bytes:
        doc = DocxDocument()
        doc.add_heading(title, level=0)
        for heading, items in sections:
            doc.add_heading(heading, level=1)
            for item in items:
                doc.add_paragraph(item, style="List Bullet")
        buf = BytesIO()
        doc.save(buf)
        return buf.getvalue()

    def generate_report(
        self,
        workspace_id: str,
        run_id: str,
        payload: ReportGenerateRequest,
    ) -> ResearchReportResponse:
        run, session_obj = self._require_run(workspace_id, run_id)
        max_ver = self._db.scalar(
            select(func.max(ResearchReport.report_version)).where(
                ResearchReport.research_run_id == run.id,
                ResearchReport.report_type == payload.report_type,
                ResearchReport.report_format == payload.report_format,
            )
        )
        next_ver = int(max_ver or 0) + 1
        title = payload.title or f"{_REPORT_TITLES[payload.report_type]} (Run #{run.run_number})"
        ext, _ = _FORMAT_EXT[payload.report_format]
        raw_filename = f"{payload.report_type}_run{run.run_number}_v{next_ver}.{ext}"
        filename = re.sub(r"[^A-Za-z0-9._-]+", "_", raw_filename)

        sections = self._collect_sections(
            workspace_id,
            run,
            session_obj,
            payload.report_type,
            compare_run_id=payload.compare_run_id,
        )

        storage_ref: str | None = None
        try:
            if payload.report_format == "markdown":
                raw_bytes = self._render_markdown(title, sections)
            elif payload.report_format == "pdf":
                raw_bytes = self._render_pdf(title, sections)
            else:
                raw_bytes = self._render_docx(title, sections)

            stored = self._storage.save(session_obj.id, f".{ext}", raw_bytes)
            storage_ref = stored.storage_reference
            content_hash = hashlib.sha256(raw_bytes).hexdigest()
            report = ResearchReport(
                workspace_id=workspace_id,
                research_session_id=session_obj.id,
                research_run_id=run.id,
                report_type=payload.report_type,
                report_format=payload.report_format,
                report_version=next_ver,
                template_version="1.0",
                title=title,
                filename=filename,
                storage_reference=stored.storage_reference,
                content_hash=content_hash,
                file_size_bytes=stored.size_bytes,
                status="completed",
            )
            self._db.add(report)
            self._db.commit()
            self._db.refresh(report)
            return _to_report_response(report)
        except Exception as exc:
            if storage_ref:
                self._storage.delete(storage_ref)
            report = ResearchReport(
                workspace_id=workspace_id,
                research_session_id=session_obj.id,
                research_run_id=run.id,
                report_type=payload.report_type,
                report_format=payload.report_format,
                report_version=next_ver,
                template_version="1.0",
                title=title,
                filename=filename,
                status="failed",
                failure_summary=f"Report generation failed: {type(exc).__name__}",
            )
            self._db.add(report)
            self._db.commit()
            self._db.refresh(report)
            return _to_report_response(report)

    def list_reports_for_run(
        self, workspace_id: str, run_id: str
    ) -> list[ResearchReportResponse]:
        self._require_run(workspace_id, run_id)
        rows = list(
            self._db.scalars(
                select(ResearchReport)
                .where(
                    ResearchReport.workspace_id == workspace_id,
                    ResearchReport.research_run_id == run_id,
                )
                .order_by(ResearchReport.created_at.desc())
            ).all()
        )
        return [_to_report_response(r) for r in rows]

    def list_reports_for_session(
        self, workspace_id: str, session_id: str
    ) -> list[ResearchReportResponse]:
        rows = list(
            self._db.scalars(
                select(ResearchReport)
                .where(
                    ResearchReport.workspace_id == workspace_id,
                    ResearchReport.research_session_id == session_id,
                )
                .order_by(ResearchReport.created_at.desc())
            ).all()
        )
        return [_to_report_response(r) for r in rows]

    def get_report(self, workspace_id: str, report_id: str) -> ResearchReportResponse:
        report = self._db.scalar(
            select(ResearchReport).where(
                ResearchReport.id == report_id,
                ResearchReport.workspace_id == workspace_id,
            )
        )
        if report is None:
            raise HTTPException(status_code=404, detail="Report not found.")
        return _to_report_response(report)

    def get_report_download(
        self, workspace_id: str, report_id: str
    ) -> tuple[ResearchReportResponse, bytes, str]:
        report = self._db.scalar(
            select(ResearchReport).where(
                ResearchReport.id == report_id,
                ResearchReport.workspace_id == workspace_id,
            )
        )
        if report is None:
            raise HTTPException(status_code=404, detail="Report not found.")
        if report.status != "completed" or not report.storage_reference:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Report artifact is not available for download.",
            )
        data = self._storage.retrieve(report.storage_reference)
        _, media_type = _FORMAT_EXT[report.report_format]
        return _to_report_response(report), data, media_type
