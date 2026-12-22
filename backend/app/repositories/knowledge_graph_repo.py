"""Repository for workspace-isolated KnowledgeGraphNode and KnowledgeGraphEdge persistence."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.knowledge_graph import (
    ALLOWED_DISCOVERY_METHODS,
    ALLOWED_NODE_TYPES,
    ALLOWED_RELATIONSHIP_TYPES,
    ALLOWED_REVIEW_STATUSES,
    KnowledgeGraphEdge,
    KnowledgeGraphNode,
)


class KnowledgeGraphRepository:
    """Data-access and integrity layer for kg_nodes and kg_edges."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def upsert_node(
        self,
        *,
        workspace_id: str,
        research_session_id: str | None,
        node_type: str,
        entity_key: str,
        label: str,
        description: str | None = None,
        properties: dict[str, Any] | None = None,
        source_entity_id: str | None = None,
        content_hash: str | None = None,
        archived_at: datetime | None = None,
    ) -> tuple[KnowledgeGraphNode, str]:
        if node_type not in ALLOWED_NODE_TYPES:
            raise ValueError(f"Invalid node_type: {node_type}")

        existing = self._db.scalar(
            select(KnowledgeGraphNode).where(
                KnowledgeGraphNode.workspace_id == workspace_id,
                KnowledgeGraphNode.entity_key == entity_key,
            )
        )
        truncated_label = label[:255]

        if existing is None:
            node = KnowledgeGraphNode(
                workspace_id=workspace_id,
                research_session_id=research_session_id,
                node_type=node_type,
                entity_key=entity_key,
                label=truncated_label,
                description=description,
                properties=properties,
                source_entity_id=source_entity_id,
                content_hash=content_hash,
                archived_at=archived_at,
            )
            self._db.add(node)
            self._db.flush()
            return node, "created"

        changed = (
            existing.label != truncated_label
            or existing.description != description
            or existing.properties != properties
            or existing.content_hash != content_hash
            or existing.archived_at != archived_at
        )
        if not changed:
            return existing, "unchanged"

        existing.label = truncated_label
        existing.description = description
        existing.properties = properties
        existing.content_hash = content_hash
        existing.archived_at = archived_at
        existing.updated_at = datetime.now(timezone.utc)
        self._db.flush()
        return existing, "updated"

    def upsert_edge(
        self,
        *,
        workspace_id: str,
        research_session_id: str | None,
        source_node_id: str,
        target_node_id: str,
        relationship_type: str,
        description: str | None = None,
        properties: dict[str, Any] | None = None,
        confidence: float | None = None,
        provenance: dict[str, Any] | None = None,
        discovery_method: str = "deterministic",
        review_status: str = "not_required",
    ) -> tuple[KnowledgeGraphEdge, str]:
        if relationship_type not in ALLOWED_RELATIONSHIP_TYPES:
            raise ValueError(f"Invalid relationship_type: {relationship_type}")
        if discovery_method not in ALLOWED_DISCOVERY_METHODS:
            raise ValueError(f"Invalid discovery_method: {discovery_method}")
        if review_status not in ALLOWED_REVIEW_STATUSES:
            raise ValueError(f"Invalid review_status: {review_status}")
        if confidence is not None and not (0.0 <= confidence <= 1.0):
            raise ValueError("Confidence must be between 0.0 and 1.0.")
        if source_node_id == target_node_id:
            raise ValueError("Self-referential edges are not permitted.")

        src = self._db.scalar(
            select(KnowledgeGraphNode).where(
                KnowledgeGraphNode.id == source_node_id,
                KnowledgeGraphNode.workspace_id == workspace_id,
            )
        )
        tgt = self._db.scalar(
            select(KnowledgeGraphNode).where(
                KnowledgeGraphNode.id == target_node_id,
                KnowledgeGraphNode.workspace_id == workspace_id,
            )
        )
        if src is None or tgt is None:
            raise ValueError(
                "Both source_node_id and target_node_id must exist within the same workspace."
            )

        existing = self._db.scalar(
            select(KnowledgeGraphEdge).where(
                KnowledgeGraphEdge.workspace_id == workspace_id,
                KnowledgeGraphEdge.source_node_id == source_node_id,
                KnowledgeGraphEdge.target_node_id == target_node_id,
                KnowledgeGraphEdge.relationship_type == relationship_type,
            )
        )

        if existing is None:
            edge = KnowledgeGraphEdge(
                workspace_id=workspace_id,
                research_session_id=research_session_id,
                source_node_id=source_node_id,
                target_node_id=target_node_id,
                relationship_type=relationship_type,
                description=description,
                properties=properties,
                confidence=confidence,
                provenance=provenance,
                discovery_method=discovery_method,
                review_status=review_status,
            )
            self._db.add(edge)
            self._db.flush()
            return edge, "created"

        changed = (
            existing.description != description
            or existing.properties != properties
            or existing.confidence != confidence
            or existing.provenance != provenance
        )
        if not changed:
            return existing, "unchanged"

        existing.description = description
        existing.properties = properties
        existing.confidence = confidence
        existing.provenance = provenance
        existing.updated_at = datetime.now(timezone.utc)
        self._db.flush()
        return existing, "updated"

    def query_session_graph(
        self,
        workspace_id: str,
        session_id: str,
        *,
        node_type: str | None = None,
        relationship_type: str | None = None,
        review_status: str | None = None,
        query: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[KnowledgeGraphNode], list[KnowledgeGraphEdge], int, int]:
        node_filters = [
            KnowledgeGraphNode.workspace_id == workspace_id,
            KnowledgeGraphNode.research_session_id == session_id,
        ]
        if node_type:
            node_filters.append(KnowledgeGraphNode.node_type == node_type)
        if query and query.strip():
            like = f"%{query.strip()}%"
            node_filters.append(
                or_(
                    KnowledgeGraphNode.label.ilike(like),
                    KnowledgeGraphNode.description.ilike(like),
                )
            )

        node_count = int(
            self._db.scalar(
                select(func.count()).select_from(KnowledgeGraphNode).where(*node_filters)
            )
            or 0
        )
        nodes = list(
            self._db.scalars(
                select(KnowledgeGraphNode)
                .where(*node_filters)
                .order_by(KnowledgeGraphNode.created_at.asc())
                .limit(limit)
                .offset(offset)
            ).all()
        )
        node_ids = {n.id for n in nodes}

        edge_filters = [
            KnowledgeGraphEdge.workspace_id == workspace_id,
            KnowledgeGraphEdge.research_session_id == session_id,
        ]
        if relationship_type:
            edge_filters.append(KnowledgeGraphEdge.relationship_type == relationship_type)
        if review_status:
            edge_filters.append(KnowledgeGraphEdge.review_status == review_status)
        if node_ids:
            edge_filters.append(
                KnowledgeGraphEdge.source_node_id.in_(node_ids)
                & KnowledgeGraphEdge.target_node_id.in_(node_ids)
            )
        else:
            return [], [], node_count, 0

        edge_count = int(
            self._db.scalar(
                select(func.count()).select_from(KnowledgeGraphEdge).where(*edge_filters)
            )
            or 0
        )
        edges = list(
            self._db.scalars(
                select(KnowledgeGraphEdge)
                .where(*edge_filters)
                .order_by(KnowledgeGraphEdge.created_at.asc())
                .limit(limit * 2)
            ).all()
        )
        return nodes, edges, node_count, edge_count

    def get_node_for_session(
        self, workspace_id: str, session_id: str, node_id: str
    ) -> KnowledgeGraphNode | None:
        return self._db.scalar(
            select(KnowledgeGraphNode).where(
                KnowledgeGraphNode.id == node_id,
                KnowledgeGraphNode.workspace_id == workspace_id,
                KnowledgeGraphNode.research_session_id == session_id,
            )
        )

    def get_edge_for_session(
        self, workspace_id: str, session_id: str, edge_id: str
    ) -> KnowledgeGraphEdge | None:
        return self._db.scalar(
            select(KnowledgeGraphEdge).where(
                KnowledgeGraphEdge.id == edge_id,
                KnowledgeGraphEdge.workspace_id == workspace_id,
                KnowledgeGraphEdge.research_session_id == session_id,
            )
        )

    def get_node_neighbours(
        self, workspace_id: str, session_id: str, node_id: str, *, limit: int = 50
    ) -> tuple[list[KnowledgeGraphNode], list[KnowledgeGraphEdge]]:
        edges = list(
            self._db.scalars(
                select(KnowledgeGraphEdge)
                .where(
                    KnowledgeGraphEdge.workspace_id == workspace_id,
                    KnowledgeGraphEdge.research_session_id == session_id,
                    or_(
                        KnowledgeGraphEdge.source_node_id == node_id,
                        KnowledgeGraphEdge.target_node_id == node_id,
                    ),
                )
                .limit(limit)
            ).all()
        )
        neighbour_ids = {node_id}
        for e in edges:
            neighbour_ids.add(e.source_node_id)
            neighbour_ids.add(e.target_node_id)
        nodes = list(
            self._db.scalars(
                select(KnowledgeGraphNode).where(
                    KnowledgeGraphNode.workspace_id == workspace_id,
                    KnowledgeGraphNode.research_session_id == session_id,
                    KnowledgeGraphNode.id.in_(neighbour_ids),
                )
            ).all()
        )
        return nodes, edges
