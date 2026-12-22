"""Idempotent synchronization service from Phase 2 entities into Phase 3A Knowledge Graph."""

from __future__ import annotations

import hashlib

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.research import (
    ClaimEvidenceLink,
    ContradictionRecord,
    EvidenceRecord,
    ResearchClaim,
    ResearchGap,
    ResearchSession,
    ResearchSource,
)
from app.repositories.knowledge_graph_repo import KnowledgeGraphRepository
from app.repositories.research_session_repo import ResearchSessionRepository
from app.schemas.knowledge_graph import (
    KnowledgeGraphEdgeView,
    KnowledgeGraphNodeView,
    KnowledgeGraphResponse,
    KnowledgeGraphSyncSummary,
)


def _entity_key(workspace_id: str, node_type: str, source_entity_id: str) -> str:
    return f"{workspace_id}:{node_type}:{source_entity_id}"


def _hash_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class KnowledgeGraphSyncService:
    """Synchronizes persisted research sessions, sources, evidence, claims, contradictions, and gaps."""

    def __init__(self, db: Session) -> None:
        self._db = db
        self._session_repo = ResearchSessionRepository(db)
        self._kg_repo = KnowledgeGraphRepository(db)

    def _record_node_outcome(self, summary: KnowledgeGraphSyncSummary, outcome: str) -> None:
        if outcome == "created":
            summary.nodes_created += 1
        elif outcome == "updated":
            summary.nodes_updated += 1
        else:
            summary.nodes_unchanged += 1

    def _record_edge_outcome(self, summary: KnowledgeGraphSyncSummary, outcome: str) -> None:
        if outcome == "created":
            summary.edges_created += 1
        elif outcome == "updated":
            summary.edges_updated += 1
        else:
            summary.edges_unchanged += 1

    def sync_session(
        self, workspace_id: str, session_id: str
    ) -> KnowledgeGraphSyncSummary:
        session_obj = self._session_repo.get_for_workspace(session_id, workspace_id)
        if session_obj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Research session not found.",
            )

        summary = KnowledgeGraphSyncSummary(session_id=session_id)

        # 1. ResearchSession node
        sess_node, sess_outcome = self._kg_repo.upsert_node(
            workspace_id=workspace_id,
            research_session_id=session_obj.id,
            node_type="research_session",
            entity_key=_entity_key(workspace_id, "research_session", session_obj.id),
            label=session_obj.title,
            description=session_obj.original_task,
            properties={
                "status": session_obj.status,
                "execution_mode": session_obj.execution_mode,
                "irys_blackboard_id": session_obj.irys_blackboard_id,
            },
            source_entity_id=session_obj.id,
            content_hash=_hash_text(f"{session_obj.title}|{session_obj.original_task}|{session_obj.status}"),
            archived_at=session_obj.archived_at,
        )
        self._record_node_outcome(summary, sess_outcome)

        # 2. ResearchSource nodes + PART_OF -> session
        source_nodes: dict[str, str] = {}
        sources = list(
            self._db.scalars(
                select(ResearchSource).where(ResearchSource.session_id == session_id)
            ).all()
        )
        for src in sources:
            node, out = self._kg_repo.upsert_node(
                workspace_id=workspace_id,
                research_session_id=session_id,
                node_type="source",
                entity_key=_entity_key(workspace_id, "source", src.id),
                label=src.original_filename,
                description=f"{src.mime_type} ({src.file_size_bytes} bytes)",
                properties={
                    "mime_type": src.mime_type,
                    "ingestion_status": src.ingestion_status,
                    "sha256_checksum": src.sha256_checksum,
                },
                source_entity_id=src.id,
                content_hash=src.sha256_checksum,
            )
            self._record_node_outcome(summary, out)
            source_nodes[src.id] = node.id

            _, edge_out = self._kg_repo.upsert_edge(
                workspace_id=workspace_id,
                research_session_id=session_id,
                source_node_id=node.id,
                target_node_id=sess_node.id,
                relationship_type="PART_OF",
                description="Source belongs to research session.",
                provenance={"source_entity_id": src.id},
                discovery_method="system-derived",
                review_status="not_required",
            )
            self._record_edge_outcome(summary, edge_out)

        # 3. EvidenceRecord nodes + DERIVED_FROM -> source
        evidence_nodes: dict[str, str] = {}
        evidences = list(
            self._db.scalars(
                select(EvidenceRecord).where(EvidenceRecord.session_id == session_id)
            ).all()
        )
        for ev in evidences:
            label = ev.section_reference or (
                f"Page {ev.page_number}" if ev.page_number else f"Evidence {ev.id[:8]}"
            )
            node, out = self._kg_repo.upsert_node(
                workspace_id=workspace_id,
                research_session_id=session_id,
                node_type="evidence",
                entity_key=_entity_key(workspace_id, "evidence", ev.id),
                label=label,
                description=ev.text[:400],
                properties={
                    "evidence_type": ev.evidence_type,
                    "page_number": ev.page_number,
                    "section_reference": ev.section_reference,
                    "extraction_method": ev.extraction_method,
                    "confidence": ev.confidence,
                },
                source_entity_id=ev.id,
                content_hash=ev.content_hash,
            )
            self._record_node_outcome(summary, out)
            evidence_nodes[ev.id] = node.id

            if ev.source_id in source_nodes:
                _, edge_out = self._kg_repo.upsert_edge(
                    workspace_id=workspace_id,
                    research_session_id=session_id,
                    source_node_id=node.id,
                    target_node_id=source_nodes[ev.source_id],
                    relationship_type="DERIVED_FROM",
                    description="Evidence passage extracted from source.",
                    confidence=ev.confidence,
                    provenance={"source_id": ev.source_id, "extraction_method": ev.extraction_method},
                    discovery_method="deterministic",
                    review_status="not_required",
                )
                self._record_edge_outcome(summary, edge_out)
            else:
                summary.records_skipped += 1
                summary.warnings.append(f"Evidence {ev.id} missing source node {ev.source_id}.")

        # 4. ResearchClaim nodes + GENERATED_FROM -> session + ClaimEvidenceLink edges
        claim_nodes: dict[str, str] = {}
        claims = list(
            self._db.scalars(
                select(ResearchClaim).where(ResearchClaim.session_id == session_id)
            ).all()
        )
        for cl in claims:
            node, out = self._kg_repo.upsert_node(
                workspace_id=workspace_id,
                research_session_id=session_id,
                node_type="claim",
                entity_key=_entity_key(workspace_id, "claim", cl.id),
                label=cl.claim_text[:120],
                description=cl.claim_text,
                properties={
                    "claim_type": cl.claim_type,
                    "verification_status": cl.verification_status,
                    "confidence": cl.confidence,
                },
                source_entity_id=cl.id,
                content_hash=_hash_text(f"{cl.claim_text}|{cl.verification_status}"),
            )
            self._record_node_outcome(summary, out)
            claim_nodes[cl.id] = node.id

            _, edge_out = self._kg_repo.upsert_edge(
                workspace_id=workspace_id,
                research_session_id=session_id,
                source_node_id=node.id,
                target_node_id=sess_node.id,
                relationship_type="GENERATED_FROM",
                description="Claim evaluated within research session.",
                confidence=cl.confidence,
                provenance={"claim_id": cl.id},
                discovery_method="system-derived",
                review_status="not_required",
            )
            self._record_edge_outcome(summary, edge_out)

            links = list(
                self._db.scalars(
                    select(ClaimEvidenceLink).where(ClaimEvidenceLink.claim_id == cl.id)
                ).all()
            )
            for link in links:
                if link.evidence_id not in evidence_nodes:
                    summary.records_skipped += 1
                    continue
                rel_type = (
                    "SUPPORTS"
                    if link.relationship_type == "supports"
                    else "CONTRADICTS"
                    if link.relationship_type == "contradicts"
                    else "RELATES_TO"
                )
                _, link_out = self._kg_repo.upsert_edge(
                    workspace_id=workspace_id,
                    research_session_id=session_id,
                    source_node_id=evidence_nodes[link.evidence_id],
                    target_node_id=node.id,
                    relationship_type=rel_type,
                    description=link.rationale or "Evidence-to-claim link.",
                    provenance={"claim_evidence_link_id": link.id},
                    discovery_method="deterministic",
                    review_status="not_required",
                )
                self._record_edge_outcome(summary, link_out)

        # 5. ContradictionRecord nodes + CONTRADICTS edges
        contradictions = list(
            self._db.scalars(
                select(ContradictionRecord).where(
                    ContradictionRecord.session_id == session_id
                )
            ).all()
        )
        for con in contradictions:
            node, out = self._kg_repo.upsert_node(
                workspace_id=workspace_id,
                research_session_id=session_id,
                node_type="contradiction",
                entity_key=_entity_key(workspace_id, "contradiction", con.id),
                label=con.reason[:120],
                description=con.reason,
                properties={
                    "status": con.status,
                    "temporal_or_scope_note": con.temporal_or_scope_note,
                },
                source_entity_id=con.id,
                content_hash=_hash_text(f"{con.reason}|{con.status}"),
            )
            self._record_node_outcome(summary, out)

            for target_ref in (
                evidence_nodes.get(con.evidence_a_id or ""),
                evidence_nodes.get(con.evidence_b_id or ""),
                claim_nodes.get(con.claim_a_id or ""),
                claim_nodes.get(con.claim_b_id or ""),
            ):
                if target_ref:
                    _, edge_out = self._kg_repo.upsert_edge(
                        workspace_id=workspace_id,
                        research_session_id=session_id,
                        source_node_id=node.id,
                        target_node_id=target_ref,
                        relationship_type="CONTRADICTS",
                        description=con.reason,
                        provenance={"contradiction_id": con.id},
                        discovery_method="deterministic",
                        review_status="not_required",
                    )
                    self._record_edge_outcome(summary, edge_out)

        # 6. ResearchGap nodes + ADDRESSES -> session
        gaps = list(
            self._db.scalars(
                select(ResearchGap).where(ResearchGap.session_id == session_id)
            ).all()
        )
        for gap in gaps:
            node, out = self._kg_repo.upsert_node(
                workspace_id=workspace_id,
                research_session_id=session_id,
                node_type="research_gap",
                entity_key=_entity_key(workspace_id, "research_gap", gap.id),
                label=f"{gap.gap_type}: {gap.description[:80]}",
                description=gap.description,
                properties={"gap_type": gap.gap_type, "severity": gap.severity, "status": gap.status},
                source_entity_id=gap.id,
                content_hash=_hash_text(f"{gap.gap_type}|{gap.description}|{gap.status}"),
            )
            self._record_node_outcome(summary, out)

            _, edge_out = self._kg_repo.upsert_edge(
                workspace_id=workspace_id,
                research_session_id=session_id,
                source_node_id=node.id,
                target_node_id=sess_node.id,
                relationship_type="ADDRESSES",
                description="Research gap identified for session.",
                provenance={"gap_id": gap.id},
                discovery_method="deterministic",
                review_status="not_required",
            )
            self._record_edge_outcome(summary, edge_out)

        self._db.commit()
        return summary

    def get_session_graph(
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
    ) -> KnowledgeGraphResponse:
        session_obj = self._session_repo.get_for_workspace(session_id, workspace_id)
        if session_obj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Research session not found.",
            )

        nodes, edges, node_count, edge_count = self._kg_repo.query_session_graph(
            workspace_id,
            session_id,
            node_type=node_type,
            relationship_type=relationship_type,
            review_status=review_status,
            query=query,
            limit=limit,
            offset=offset,
        )

        return KnowledgeGraphResponse(
            session_id=session_id,
            workspace_id=workspace_id,
            nodes=[
                KnowledgeGraphNodeView(
                    id=n.id,
                    workspace_id=n.workspace_id,
                    research_session_id=n.research_session_id,
                    node_type=n.node_type,
                    entity_key=n.entity_key,
                    label=n.label,
                    description=n.description,
                    properties=n.properties,
                    source_entity_id=n.source_entity_id,
                    content_hash=n.content_hash,
                    created_at=n.created_at,
                    updated_at=n.updated_at,
                    archived_at=n.archived_at,
                )
                for n in nodes
            ],
            edges=[
                KnowledgeGraphEdgeView(
                    id=e.id,
                    workspace_id=e.workspace_id,
                    research_session_id=e.research_session_id,
                    source_node_id=e.source_node_id,
                    target_node_id=e.target_node_id,
                    relationship_type=e.relationship_type,
                    description=e.description,
                    properties=e.properties,
                    confidence=e.confidence,
                    provenance=e.provenance,
                    discovery_method=e.discovery_method,
                    review_status=e.review_status,
                    created_at=e.created_at,
                    updated_at=e.updated_at,
                    reviewed_at=e.reviewed_at,
                    reviewed_by=e.reviewed_by,
                    archived_at=e.archived_at,
                )
                for e in edges
            ],
            node_count=node_count,
            edge_count=edge_count,
            limit=limit,
            offset=offset,
        )

    def _node_view(self, n) -> KnowledgeGraphNodeView:
        return KnowledgeGraphNodeView(
            id=n.id,
            workspace_id=n.workspace_id,
            research_session_id=n.research_session_id,
            node_type=n.node_type,
            entity_key=n.entity_key,
            label=n.label,
            description=n.description,
            properties=n.properties,
            source_entity_id=n.source_entity_id,
            content_hash=n.content_hash,
            created_at=n.created_at,
            updated_at=n.updated_at,
            archived_at=n.archived_at,
        )

    def _edge_view(self, e) -> KnowledgeGraphEdgeView:
        return KnowledgeGraphEdgeView(
            id=e.id,
            workspace_id=e.workspace_id,
            research_session_id=e.research_session_id,
            source_node_id=e.source_node_id,
            target_node_id=e.target_node_id,
            relationship_type=e.relationship_type,
            description=e.description,
            properties=e.properties,
            confidence=e.confidence,
            provenance=e.provenance,
            discovery_method=e.discovery_method,
            review_status=e.review_status,
            created_at=e.created_at,
            updated_at=e.updated_at,
            reviewed_at=e.reviewed_at,
            reviewed_by=e.reviewed_by,
            archived_at=e.archived_at,
        )

    def get_node_detail(
        self, workspace_id: str, session_id: str, node_id: str
    ) -> KnowledgeGraphNodeView:
        if self._session_repo.get_for_workspace(session_id, workspace_id) is None:
            raise HTTPException(status_code=404, detail="Research session not found.")
        node = self._kg_repo.get_node_for_session(workspace_id, session_id, node_id)
        if node is None:
            raise HTTPException(status_code=404, detail="Knowledge graph node not found.")
        return self._node_view(node)

    def get_edge_detail(
        self, workspace_id: str, session_id: str, edge_id: str
    ) -> KnowledgeGraphEdgeView:
        if self._session_repo.get_for_workspace(session_id, workspace_id) is None:
            raise HTTPException(status_code=404, detail="Research session not found.")
        edge = self._kg_repo.get_edge_for_session(workspace_id, session_id, edge_id)
        if edge is None:
            raise HTTPException(status_code=404, detail="Knowledge graph edge not found.")
        return self._edge_view(edge)

    def get_node_neighbours(
        self, workspace_id: str, session_id: str, node_id: str, *, limit: int = 50
    ) -> KnowledgeGraphResponse:
        if self._session_repo.get_for_workspace(session_id, workspace_id) is None:
            raise HTTPException(status_code=404, detail="Research session not found.")
        node = self._kg_repo.get_node_for_session(workspace_id, session_id, node_id)
        if node is None:
            raise HTTPException(status_code=404, detail="Knowledge graph node not found.")
        nodes, edges = self._kg_repo.get_node_neighbours(
            workspace_id, session_id, node_id, limit=limit
        )
        return KnowledgeGraphResponse(
            session_id=session_id,
            workspace_id=workspace_id,
            nodes=[self._node_view(n) for n in nodes],
            edges=[self._edge_view(e) for e in edges],
            node_count=len(nodes),
            edge_count=len(edges),
            limit=limit,
            offset=0,
        )
