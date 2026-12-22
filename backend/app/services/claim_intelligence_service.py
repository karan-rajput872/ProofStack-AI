"""Phase 3C Claim Evidence & Contradiction Intelligence Service."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.knowledge_graph import ClaimAssessment
from app.models.reproducibility import SourceVerification
from app.models.research import (
    ClaimEvidenceLink,
    ContradictionRecord,
    EvidenceRecord,
    ResearchClaim,
    ResearchSource,
)
from app.repositories.research_session_repo import ResearchSessionRepository
from app.schemas.claim_intelligence import (
    ClaimAssessmentView,
    ClaimIntelligenceResponse,
    ClaimReviewRequest,
    ContradictionIntelligenceView,
)


def _to_assessment_view(a: ClaimAssessment) -> ClaimAssessmentView:
    return ClaimAssessmentView(
        id=a.id,
        workspace_id=a.workspace_id,
        research_session_id=a.research_session_id,
        claim_id=a.claim_id,
        assessment_version=a.assessment_version,
        status=a.status,
        score=a.score,
        score_definition=a.score_definition,
        supporting_evidence_ids=a.supporting_evidence_ids or [],
        challenging_evidence_ids=a.challenging_evidence_ids or [],
        evidence_summary=a.evidence_summary or {},
        reasoning_summary=a.reasoning_summary,
        uncertainty_notes=a.uncertainty_notes,
        missing_information=a.missing_information,
        assessment_method=a.assessment_method,
        created_at=a.created_at,
        created_by=a.created_by,
        review_status=a.review_status,
        reviewed_by=a.reviewed_by,
        reviewed_at=a.reviewed_at,
        review_note=a.review_note,
    )


class ClaimEvidenceService:
    """Evaluates claims against linked evidence with deduplication and versioned history."""

    def __init__(self, db: Session) -> None:
        self._db = db
        self._session_repo = ResearchSessionRepository(db)

    def _require_claim(
        self, workspace_id: str, session_id: str, claim_id: str
    ) -> ResearchClaim:
        if self._session_repo.get_for_workspace(session_id, workspace_id) is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Research session not found.",
            )
        claim = self._db.scalar(
            select(ResearchClaim).where(
                ResearchClaim.id == claim_id,
                ResearchClaim.session_id == session_id,
            )
        )
        if claim is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Research claim not found.",
            )
        return claim

    def assess_claim(
        self,
        workspace_id: str,
        session_id: str,
        claim_id: str,
        *,
        actor_id: str | None = None,
    ) -> ClaimAssessmentView:
        claim = self._require_claim(workspace_id, session_id, claim_id)

        links = list(
            self._db.scalars(
                select(ClaimEvidenceLink).where(ClaimEvidenceLink.claim_id == claim_id)
            ).all()
        )
        ev_ids = [l.evidence_id for l in links]
        ev_by_id: dict[str, EvidenceRecord] = {}
        if ev_ids:
            ev_by_id = {
                e.id: e
                for e in self._db.scalars(
                    select(EvidenceRecord).where(EvidenceRecord.id.in_(ev_ids))
                ).all()
            }

        # Also check ContradictionRecord references to linked evidence
        contradiction_ev_ids: set[str] = set()
        if ev_ids:
            cons = list(
                self._db.scalars(
                    select(ContradictionRecord).where(
                        ContradictionRecord.session_id == session_id
                    )
                ).all()
            )
            for con in cons:
                if con.evidence_a_id in ev_ids or con.evidence_b_id in ev_ids:
                    if con.evidence_a_id:
                        contradiction_ev_ids.add(con.evidence_a_id)
                    if con.evidence_b_id:
                        contradiction_ev_ids.add(con.evidence_b_id)

        supporting_ids: list[str] = []
        challenging_ids: list[str] = []
        seen_support_hashes: set[str] = set()
        independent_support_sources: set[str] = set()
        duplicate_support_count = 0
        missing_provenance_count = 0

        for link in links:
            ev = ev_by_id.get(link.evidence_id)
            if ev is None:
                continue
            if not ev.section_reference and ev.page_number is None:
                missing_provenance_count += 1

            is_challenging = (
                link.relationship_type == "contradicts"
                or ev.id in contradiction_ev_ids
            )
            if is_challenging:
                challenging_ids.append(ev.id)
            elif link.relationship_type == "supports":
                supporting_ids.append(ev.id)
                if ev.content_hash in seen_support_hashes:
                    duplicate_support_count += 1
                else:
                    seen_support_hashes.add(ev.content_hash)
                    independent_support_sources.add(ev.source_id)

        ind_count = len(independent_support_sources)
        chal_count = len(challenging_ids)

        if ind_count == 0 and chal_count == 0:
            assessed_status = "insufficient_evidence"
            reasoning = "No supporting or challenging evidence is currently linked to this claim."
            uncertainty = "Claim cannot be verified without source-grounded evidence."
            missing = "Attach at least two independent primary sources."
        elif ind_count > 0 and chal_count > 0:
            assessed_status = "contested"
            reasoning = (
                f"{ind_count} independent source(s) support this claim, but {chal_count} "
                "evidence item(s) are involved in recorded contradictions."
            )
            uncertainty = "Conflicting evidence remains unresolved; review contradiction scope."
            missing = "Resolve scope or timeframe differences between conflicting sources."
        elif chal_count > 0:
            assessed_status = "contradicted"
            reasoning = f"{chal_count} challenging evidence item(s) contradict this claim."
            uncertainty = "Challenging evidence outweighs supporting evidence."
            missing = None
        elif ind_count == 1:
            assessed_status = "partially_supported"
            reasoning = (
                "Supported by 1 independent source"
                + (
                    f" ({duplicate_support_count} duplicate content match(es) excluded from independent corroboration)."
                    if duplicate_support_count
                    else "."
                )
            )
            uncertainty = "Single-source support does not establish independent corroboration."
            missing = "Seek a second independent source to corroborate this finding."
        else:
            assessed_status = "supported"
            reasoning = f"Corroborated by {ind_count} independent sources with no unresolved contradictions."
            uncertainty = (
                f"{missing_provenance_count} evidence item(s) lack page/section locators."
                if missing_provenance_count
                else None
            )
            missing = None

        # Explicit, documented non-probabilistic ratio
        score = round(ind_count / (ind_count + chal_count + 1), 3)

        max_ver = self._db.scalar(
            select(func.max(ClaimAssessment.assessment_version)).where(
                ClaimAssessment.claim_id == claim_id
            )
        )
        next_ver = int(max_ver or 0) + 1

        total_linked = len(supporting_ids) + len(challenging_ids)
        linked_source_ids = {
            ev_by_id[eid].source_id
            for eid in (supporting_ids + challenging_ids)
            if eid in ev_by_id and ev_by_id[eid].source_id
        }
        src_rows = (
            list(
                self._db.scalars(
                    select(ResearchSource).where(ResearchSource.id.in_(linked_source_ids))
                ).all()
            )
            if linked_source_ids
            else []
        )
        ver_rows = (
            list(
                self._db.scalars(
                    select(SourceVerification)
                    .where(
                        SourceVerification.workspace_id == workspace_id,
                        SourceVerification.source_id.in_(linked_source_ids),
                    )
                    .order_by(SourceVerification.verification_version.desc())
                ).all()
            )
            if linked_source_ids
            else []
        )
        latest_ver_by_src: dict[str, SourceVerification] = {}
        for v in ver_rows:
            if v.source_id not in latest_ver_by_src:
                latest_ver_by_src[v.source_id] = v

        family_keys = {
            (
                latest_ver_by_src[s.id].source_family_key
                if s.id in latest_ver_by_src and latest_ver_by_src[s.id].source_family_key
                else f"sha256:{s.sha256_checksum[:16]}"
            )
            for s in src_rows
        }
        verified_src_count = sum(
            1
            for s in src_rows
            if s.id in latest_ver_by_src
            and latest_ver_by_src[s.id].verification_status == "verified"
        )
        dated_src_count = sum(
            1
            for s in src_rows
            if s.id in latest_ver_by_src and latest_ver_by_src[s.id].publication_date
        )
        provenance_completeness = (
            round(max(0.0, 1.0 - (missing_provenance_count / total_linked)), 3)
            if total_linked > 0
            else 0.0
        )
        direct_evidence_ratio = (
            round(
                sum(
                    1
                    for eid in (supporting_ids + challenging_ids)
                    if eid in ev_by_id
                    and bool(ev_by_id[eid].text)
                    and (ev_by_id[eid].page_number is not None or bool(ev_by_id[eid].section_reference))
                )
                / total_linked,
                3,
            )
            if total_linked > 0
            else 0.0
        )
        citation_traceability = (
            round(len(src_rows) / len(linked_source_ids), 3)
            if linked_source_ids
            else 0.0
        )

        if assessed_status == "insufficient_evidence":
            quality_tier = "insufficient"
        elif assessed_status in ("contested", "contradicted"):
            quality_tier = "contested"
        elif len(family_keys) >= 2 and provenance_completeness >= 0.75 and chal_count == 0:
            quality_tier = "strong"
        elif ind_count >= 1:
            quality_tier = "moderate"
        else:
            quality_tier = "weak"

        quality_dimensions: dict[str, Any] = {
            "source_count": len(linked_source_ids),
            "independent_source_family_count": len(family_keys),
            "verified_source_count": verified_src_count,
            "direct_evidence_ratio": direct_evidence_ratio,
            "provenance_completeness": provenance_completeness,
            "contradiction_exposure": chal_count,
            "duplicate_suppression_count": duplicate_support_count,
            "temporal_recency_coverage": dated_src_count,
            "citation_traceability": citation_traceability,
            "overall_quality_tier": quality_tier,
        }
        quality_explanation = [
            f"Quality tier '{quality_tier}' derived from {len(family_keys)} independent source family(ies) and {total_linked} linked evidence item(s).",
            f"Provenance completeness is {provenance_completeness:.0%}; {verified_src_count}/{len(src_rows)} linked source(s) are fully verified.",
        ]
        if duplicate_support_count > 0:
            quality_explanation.append(
                f"{duplicate_support_count} duplicate evidence item(s) were excluded from independent corroboration."
            )
        if chal_count > 0:
            quality_explanation.append(
                f"{chal_count} challenging/contradicting evidence item(s) reduce certainty."
            )

        evidence_summary: dict[str, Any] = {
            "independent_source_count": ind_count,
            "duplicate_content_count": duplicate_support_count,
            "supporting_evidence_count": len(supporting_ids),
            "challenging_evidence_count": chal_count,
            "missing_provenance_count": missing_provenance_count,
            "source_reliability": (
                "verified"
                if src_rows and verified_src_count == len(src_rows)
                else ("partially_verified" if verified_src_count > 0 else "unknown")
            ),
            "quality_dimensions": quality_dimensions,
            "quality_explanation": quality_explanation,
        }

        assessment = ClaimAssessment(
            workspace_id=workspace_id,
            research_session_id=session_id,
            claim_id=claim_id,
            assessment_version=next_ver,
            status=assessed_status,
            score=score,
            score_definition="v1_independent_source_ratio: ind_sources / (ind_sources + challenging + 1)",
            supporting_evidence_ids=supporting_ids,
            challenging_evidence_ids=challenging_ids,
            evidence_summary=evidence_summary,
            reasoning_summary=reasoning,
            uncertainty_notes=uncertainty,
            missing_information=missing,
            assessment_method="deterministic",
            created_by=actor_id,
            review_status="pending",
        )
        self._db.add(assessment)

        claim.verification_status = assessed_status
        claim.confidence = score
        self._db.commit()
        self._db.refresh(assessment)
        return _to_assessment_view(assessment)

    def get_claim_intelligence(
        self, workspace_id: str, session_id: str, claim_id: str
    ) -> ClaimIntelligenceResponse:
        claim = self._require_claim(workspace_id, session_id, claim_id)
        assessments = list(
            self._db.scalars(
                select(ClaimAssessment)
                .where(
                    ClaimAssessment.workspace_id == workspace_id,
                    ClaimAssessment.claim_id == claim_id,
                )
                .order_by(ClaimAssessment.assessment_version.desc())
            ).all()
        )
        return ClaimIntelligenceResponse(
            claim_id=claim.id,
            session_id=session_id,
            claim_text=claim.claim_text,
            claim_type=claim.claim_type,
            current_status=claim.verification_status,
            latest_assessment=_to_assessment_view(assessments[0]) if assessments else None,
            assessment_count=len(assessments),
        )

    def list_assessments(
        self, workspace_id: str, session_id: str, claim_id: str
    ) -> list[ClaimAssessmentView]:
        self._require_claim(workspace_id, session_id, claim_id)
        rows = list(
            self._db.scalars(
                select(ClaimAssessment)
                .where(
                    ClaimAssessment.workspace_id == workspace_id,
                    ClaimAssessment.claim_id == claim_id,
                )
                .order_by(ClaimAssessment.assessment_version.desc())
            ).all()
        )
        return [_to_assessment_view(r) for r in rows]

    def review_claim_assessment(
        self,
        workspace_id: str,
        session_id: str,
        claim_id: str,
        reviewer_id: str,
        payload: ClaimReviewRequest,
    ) -> ClaimAssessmentView:
        claim = self._require_claim(workspace_id, session_id, claim_id)
        latest = self._db.scalar(
            select(ClaimAssessment)
            .where(
                ClaimAssessment.workspace_id == workspace_id,
                ClaimAssessment.claim_id == claim_id,
            )
            .order_by(ClaimAssessment.assessment_version.desc())
        )
        if latest is None:
            self.assess_claim(workspace_id, session_id, claim_id, actor_id=reviewer_id)
            latest = self._db.scalar(
                select(ClaimAssessment)
                .where(
                    ClaimAssessment.workspace_id == workspace_id,
                    ClaimAssessment.claim_id == claim_id,
                )
                .order_by(ClaimAssessment.assessment_version.desc())
            )
        assert latest is not None

        latest.review_status = (
            "accepted"
            if payload.decision == "accept"
            else "rejected"
            if payload.decision == "reject"
            else "requires_review"
        )
        latest.reviewed_by = reviewer_id
        latest.reviewed_at = datetime.now(timezone.utc)
        latest.review_note = payload.review_note
        if payload.decision in ("reject", "requires_review"):
            claim.verification_status = "requires_review"
        self._db.commit()
        self._db.refresh(latest)
        return _to_assessment_view(latest)

    def get_contradiction_intelligence(
        self, workspace_id: str, session_id: str
    ) -> list[ContradictionIntelligenceView]:
        if self._session_repo.get_for_workspace(session_id, workspace_id) is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Research session not found.",
            )
        cons = list(
            self._db.scalars(
                select(ContradictionRecord)
                .where(ContradictionRecord.session_id == session_id)
                .order_by(ContradictionRecord.created_at.desc())
            ).all()
        )
        sources_by_id = {
            s.id: s.original_filename
            for s in self._db.scalars(
                select(ResearchSource).where(ResearchSource.session_id == session_id)
            ).all()
        }
        ev_by_id = {
            e.id: e
            for e in self._db.scalars(
                select(EvidenceRecord).where(EvidenceRecord.session_id == session_id)
            ).all()
        }
        claims_by_id = {
            c.id: c.claim_text
            for c in self._db.scalars(
                select(ResearchClaim).where(ResearchClaim.session_id == session_id)
            ).all()
        }

        out: list[ContradictionIntelligenceView] = []
        for con in cons:
            ev_a = ev_by_id.get(con.evidence_a_id or "")
            ev_b = ev_by_id.get(con.evidence_b_id or "")
            out.append(
                ContradictionIntelligenceView(
                    id=con.id,
                    session_id=session_id,
                    reason=con.reason,
                    temporal_or_scope_note=con.temporal_or_scope_note,
                    status=con.status,
                    claim_a_text=claims_by_id.get(con.claim_a_id or ""),
                    claim_b_text=claims_by_id.get(con.claim_b_id or ""),
                    evidence_a_excerpt=ev_a.text[:220] if ev_a else None,
                    evidence_b_excerpt=ev_b.text[:220] if ev_b else None,
                    source_a_filename=sources_by_id.get(ev_a.source_id) if ev_a else None,
                    source_b_filename=sources_by_id.get(ev_b.source_id) if ev_b else None,
                    created_at=con.created_at,
                )
            )
        return out
