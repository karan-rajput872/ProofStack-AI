"""REST API routes for Phase 3D Topics, Gaps, Recommendations, Timeline, Coverage, and Dashboard."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import Principal, get_current_principal
from app.schemas.research_intelligence import (
    GapUpdateRequest,
    RecommendationUpdateRequest,
    ResearchCoverageView,
    ResearchRecommendationView,
    TimelineEventView,
    TopicDiscoveryResult,
    TopicView,
    WorkspaceIntelligenceDashboardView,
)
from app.schemas.source_evidence import ResearchGapResponse
from app.services.research_discovery_service import ResearchDiscoveryService

router = APIRouter(tags=["research-intelligence"])


@router.get(
    "/research-sessions/{session_id}/topics",
    response_model=list[TopicView],
)
def list_session_topics(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> list[TopicView]:
    return ResearchDiscoveryService(db).list_topics(principal.workspace_id, session_id)


@router.get(
    "/research-sessions/{session_id}/topics/{topic_id}",
    response_model=TopicView,
)
def get_session_topic(
    session_id: str,
    topic_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> TopicView:
    return ResearchDiscoveryService(db).get_topic(
        principal.workspace_id, session_id, topic_id
    )


@router.get(
    "/research-sessions/{session_id}/research-gaps",
    response_model=list[ResearchGapResponse],
)
def list_research_gaps(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> list[ResearchGapResponse]:
    return ResearchDiscoveryService(db).list_gaps(principal.workspace_id, session_id)


@router.post(
    "/research-sessions/{session_id}/topics/discover",
    response_model=TopicDiscoveryResult,
)
def discover_session_topics(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> TopicDiscoveryResult:
    return ResearchDiscoveryService(db).discover_topics(
        principal.workspace_id, session_id
    )


@router.patch(
    "/research-sessions/{session_id}/research-gaps/{gap_id}",
    response_model=ResearchGapResponse,
)
def update_research_gap(
    session_id: str,
    gap_id: str,
    payload: GapUpdateRequest,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> ResearchGapResponse:
    return ResearchDiscoveryService(db).update_gap_status(
        principal.workspace_id, session_id, gap_id, payload.status
    )


@router.get(
    "/research-sessions/{session_id}/recommendations",
    response_model=list[ResearchRecommendationView],
)
def list_recommendations(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> list[ResearchRecommendationView]:
    return ResearchDiscoveryService(db).list_recommendations(
        principal.workspace_id, session_id
    )


@router.post(
    "/research-sessions/{session_id}/recommendations/generate",
    response_model=list[ResearchRecommendationView],
)
def generate_recommendations(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> list[ResearchRecommendationView]:
    return ResearchDiscoveryService(db).generate_recommendations(
        principal.workspace_id, session_id
    )


@router.patch(
    "/research-sessions/{session_id}/recommendations/{recommendation_id}",
    response_model=ResearchRecommendationView,
)
def update_recommendation(
    session_id: str,
    recommendation_id: str,
    payload: RecommendationUpdateRequest,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> ResearchRecommendationView:
    return ResearchDiscoveryService(db).update_recommendation_status(
        principal.workspace_id, session_id, recommendation_id, payload.status
    )


@router.get(
    "/research-sessions/{session_id}/timeline",
    response_model=list[TimelineEventView],
)
def get_session_timeline(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> list[TimelineEventView]:
    return ResearchDiscoveryService(db).get_timeline(
        principal.workspace_id, session_id
    )


@router.get(
    "/research-sessions/{session_id}/coverage",
    response_model=ResearchCoverageView,
)
def get_session_coverage(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> ResearchCoverageView:
    return ResearchDiscoveryService(db).get_coverage(
        principal.workspace_id, session_id
    )


@router.get(
    "/research-intelligence/dashboard",
    response_model=WorkspaceIntelligenceDashboardView,
)
def get_workspace_intelligence_dashboard(
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> WorkspaceIntelligenceDashboardView:
    return ResearchDiscoveryService(db).get_workspace_dashboard(
        principal.workspace_id
    )
