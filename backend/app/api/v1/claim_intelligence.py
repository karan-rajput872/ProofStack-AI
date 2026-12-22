"""REST API routes for Phase 3C Claim & Contradiction Intelligence."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import Principal, get_current_principal
from app.schemas.claim_intelligence import (
    ClaimAssessmentView,
    ClaimIntelligenceResponse,
    ClaimReviewRequest,
    ContradictionIntelligenceView,
)
from app.services.claim_intelligence_service import ClaimEvidenceService

router = APIRouter(
    prefix="/research-sessions/{session_id}",
    tags=["claim-intelligence"],
)


@router.get(
    "/claims/{claim_id}/intelligence",
    response_model=ClaimIntelligenceResponse,
)
def get_claim_intelligence(
    session_id: str,
    claim_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> ClaimIntelligenceResponse:
    return ClaimEvidenceService(db).get_claim_intelligence(
        principal.workspace_id, session_id, claim_id
    )


@router.get(
    "/claims/{claim_id}/assessments",
    response_model=list[ClaimAssessmentView],
)
def list_claim_assessments(
    session_id: str,
    claim_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> list[ClaimAssessmentView]:
    return ClaimEvidenceService(db).list_assessments(
        principal.workspace_id, session_id, claim_id
    )


@router.post(
    "/claims/{claim_id}/assessments",
    response_model=ClaimAssessmentView,
)
def assess_claim(
    session_id: str,
    claim_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> ClaimAssessmentView:
    return ClaimEvidenceService(db).assess_claim(
        principal.workspace_id, session_id, claim_id, actor_id=principal.workspace_id
    )


@router.post(
    "/claims/{claim_id}/review",
    response_model=ClaimAssessmentView,
)
def review_claim(
    session_id: str,
    claim_id: str,
    payload: ClaimReviewRequest,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> ClaimAssessmentView:
    return ClaimEvidenceService(db).review_claim_assessment(
        principal.workspace_id, session_id, claim_id, principal.workspace_id, payload
    )


@router.get(
    "/contradictions/intelligence",
    response_model=list[ContradictionIntelligenceView],
)
def get_contradictions_intelligence(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> list[ContradictionIntelligenceView]:
    return ClaimEvidenceService(db).get_contradiction_intelligence(
        principal.workspace_id, session_id
    )
