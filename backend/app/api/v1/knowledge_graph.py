"""REST API routes for Phase 3A/3B Knowledge Graph and Relationship Discovery."""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import Principal, get_current_principal
from app.schemas.knowledge_graph import (
    KnowledgeGraphEdgeView,
    KnowledgeGraphNodeView,
    KnowledgeGraphResponse,
    KnowledgeGraphSyncSummary,
    NodeType,
    RelationshipCandidateView,
    RelationshipDiscoveryRequest,
    RelationshipDiscoveryResult,
    RelationshipReviewRequest,
    RelationshipType,
    ReviewStatus,
)
from app.services.knowledge_graph_sync_service import KnowledgeGraphSyncService
from app.services.relationship_discovery_service import RelationshipDiscoveryService

router = APIRouter(
    prefix="/research-sessions/{session_id}",
    tags=["knowledge-graph"],
)


class RelationshipReviewResponse(BaseModel):
    candidate: RelationshipCandidateView
    edge: KnowledgeGraphEdgeView | None = None


@router.get("/knowledge-graph", response_model=KnowledgeGraphResponse)
def get_knowledge_graph(
    session_id: str,
    node_type: NodeType | None = Query(default=None),
    relationship_type: RelationshipType | None = Query(default=None),
    review_status: ReviewStatus | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> KnowledgeGraphResponse:
    return KnowledgeGraphSyncService(db).get_session_graph(
        principal.workspace_id,
        session_id,
        node_type=node_type,
        relationship_type=relationship_type,
        review_status=review_status,
        query=q,
        limit=limit,
        offset=offset,
    )


@router.post("/knowledge-graph/sync", response_model=KnowledgeGraphSyncSummary)
def sync_knowledge_graph(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> KnowledgeGraphSyncSummary:
    return KnowledgeGraphSyncService(db).sync_session(
        principal.workspace_id, session_id
    )


@router.get("/knowledge-graph/nodes/{node_id}", response_model=KnowledgeGraphNodeView)
def get_knowledge_graph_node(
    session_id: str,
    node_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> KnowledgeGraphNodeView:
    return KnowledgeGraphSyncService(db).get_node_detail(
        principal.workspace_id, session_id, node_id
    )


@router.get(
    "/knowledge-graph/nodes/{node_id}/neighbours",
    response_model=KnowledgeGraphResponse,
)
def get_knowledge_graph_node_neighbours(
    session_id: str,
    node_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> KnowledgeGraphResponse:
    return KnowledgeGraphSyncService(db).get_node_neighbours(
        principal.workspace_id, session_id, node_id, limit=limit
    )


@router.get("/knowledge-graph/edges/{edge_id}", response_model=KnowledgeGraphEdgeView)
def get_knowledge_graph_edge(
    session_id: str,
    edge_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> KnowledgeGraphEdgeView:
    return KnowledgeGraphSyncService(db).get_edge_detail(
        principal.workspace_id, session_id, edge_id
    )


@router.post(
    "/knowledge-graph/discover-relationships",
    response_model=RelationshipDiscoveryResult,
)
def discover_relationships(
    session_id: str,
    payload: RelationshipDiscoveryRequest,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RelationshipDiscoveryResult:
    return RelationshipDiscoveryService(db, settings).discover_relationships(
        principal.workspace_id,
        session_id,
        include_ai=payload.include_ai,
    )


@router.get("/relationships", response_model=list[RelationshipCandidateView])
def list_relationship_candidates(
    session_id: str,
    review_status: ReviewStatus | None = Query(default=None),
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[RelationshipCandidateView]:
    return RelationshipDiscoveryService(db, settings).list_candidates(
        principal.workspace_id, session_id, review_status=review_status
    )


@router.get(
    "/relationships/{candidate_id}",
    response_model=RelationshipCandidateView,
)
def get_relationship_candidate(
    session_id: str,
    candidate_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RelationshipCandidateView:
    return RelationshipDiscoveryService(db, settings).get_candidate(
        principal.workspace_id, session_id, candidate_id
    )


@router.post(
    "/relationships/{candidate_id}/review",
    response_model=RelationshipReviewResponse,
)
def review_relationship_candidate(
    session_id: str,
    candidate_id: str,
    payload: RelationshipReviewRequest,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RelationshipReviewResponse:
    cand, edge = RelationshipDiscoveryService(db, settings).review_candidate(
        principal.workspace_id,
        session_id,
        candidate_id,
        principal.workspace_id,
        payload,
    )
    return RelationshipReviewResponse(candidate=cand, edge=edge)
