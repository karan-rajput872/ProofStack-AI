"""Phase 3D Service: Topics, Gaps, Recommendations, Timeline, Coverage, and Workspace Dashboard."""

from __future__ import annotations

from datetime import datetime, timezone
import re

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.knowledge_graph import (
    ClaimAssessment,
    KnowledgeGraphEdge,
    KnowledgeGraphNode,
    RelationshipCandidate,
    ResearchRecommendation,
    Topic,
    TopicEntityLink,
)
from app.models.research import (
    ContradictionRecord,
    EvidenceRecord,
    ResearchClaim,
    ResearchExecution,
    ResearchGap,
    ResearchSession,
    ResearchSource,
)
from app.repositories.knowledge_graph_repo import KnowledgeGraphRepository
from app.repositories.research_session_repo import ResearchSessionRepository
from app.schemas.research_intelligence import (
    ResearchCoverageView,
    ResearchRecommendationView,
    TimelineEventView,
    TopicDiscoveryResult,
    TopicView,
    WorkspaceIntelligenceDashboardView,
)
from app.schemas.source_evidence import ResearchGapResponse
from app.services.knowledge_graph_sync_service import KnowledgeGraphSyncService, _entity_key

_TOPIC_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Urban Air Pollution", ("air pollution", "pm2.5", "particulate", "no2", "emissions", "smog")),
    ("Public Health Risks", ("health", "cardiovascular", "respiratory", "mortality", "morbidity")),
    ("City-Level Mitigation", ("low emission zone", "lez", "electrification", "transit", "mitigation", "policy")),
    ("Traffic & Mobility", ("traffic", "corridor", "suburban", "ring road", "bus", "vehicle")),
)


def _normalize_topic_key(name: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9\s-]", "", name.lower()).split())


def _to_rec_view(r: ResearchRecommendation) -> ResearchRecommendationView:
    return ResearchRecommendationView(
        id=r.id,
        session_id=r.research_session_id,
        recommendation_type=r.recommendation_type,
        title=r.title,
        description=r.description,
        priority=r.priority,
        rationale=r.rationale,
        related_gap_id=r.related_gap_id,
        related_topic_id=r.related_topic_id,
        related_entity_ids=r.related_entity_ids or [],
        status=r.status,
        generated_by=r.generated_by,
        created_at=r.created_at,
        updated_at=r.updated_at,
    )


class ResearchDiscoveryService:
    """Provides topic discovery, gap lifecycle, recommendations, timeline, and coverage."""

    def __init__(self, db: Session) -> None:
        self._db = db
        self._session_repo = ResearchSessionRepository(db)
        self._kg_repo = KnowledgeGraphRepository(db)

    def _require_session(self, workspace_id: str, session_id: str) -> ResearchSession:
        sess = self._session_repo.get_for_workspace(session_id, workspace_id)
        if sess is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Research session not found.",
            )
        return sess

    def _upsert_topic(self, workspace_id: str, canonical_name: str, description: str) -> tuple[Topic, bool]:
        norm = _normalize_topic_key(canonical_name)
        existing = self._db.scalar(
            select(Topic).where(
                Topic.workspace_id == workspace_id,
                Topic.normalized_key == norm,
            )
        )
        if existing is not None:
            return existing, False
        topic = Topic(
            workspace_id=workspace_id,
            canonical_name=" ".join(canonical_name.strip().split()),
            normalized_key=norm,
            description=description,
        )
        self._db.add(topic)
        self._db.flush()
        return topic, True

    def discover_topics(self, workspace_id: str, session_id: str) -> TopicDiscoveryResult:
        self._require_session(workspace_id, session_id)
        KnowledgeGraphSyncService(self._db).sync_session(workspace_id, session_id)

        claims = list(
            self._db.scalars(
                select(ResearchClaim).where(ResearchClaim.session_id == session_id)
            ).all()
        )
        evidences = list(
            self._db.scalars(
                select(EvidenceRecord).where(EvidenceRecord.session_id == session_id)
            ).all()
        )
        kg_nodes = {
            (n.node_type, n.source_entity_id): n
            for n in self._db.scalars(
                select(KnowledgeGraphNode).where(
                    KnowledgeGraphNode.workspace_id == workspace_id,
                    KnowledgeGraphNode.research_session_id == session_id,
                )
            ).all()
            if n.source_entity_id
        }

        topics_created = 0
        links_created = 0
        touched_topics: dict[str, Topic] = {}

        entities: list[tuple[str, str, str]] = [
            ("claim", c.id, c.claim_text) for c in claims
        ] + [("evidence", e.id, e.text) for e in evidences]

        for topic_name, keywords in _TOPIC_KEYWORDS:
            matched_entities: list[tuple[str, str, str]] = []
            for etype, eid, text in entities:
                lowered = text.lower()
                hits = [kw for kw in keywords if kw in lowered]
                if hits:
                    matched_entities.append((etype, eid, ", ".join(hits)))

            if not matched_entities:
                continue

            topic, is_new = self._upsert_topic(
                workspace_id,
                topic_name,
                f"Deterministic topic derived from keyword matches ({', '.join(keywords[:3])}).",
            )
            if is_new:
                topics_created += 1
            touched_topics[topic.id] = topic

            topic_node, _ = self._kg_repo.upsert_node(
                workspace_id=workspace_id,
                research_session_id=session_id,
                node_type="topic",
                entity_key=_entity_key(workspace_id, "topic", topic.id),
                label=topic.canonical_name,
                description=topic.description,
                source_entity_id=topic.id,
            )

            for etype, eid, matched_kws in matched_entities:
                existing_link = self._db.scalar(
                    select(TopicEntityLink).where(
                        TopicEntityLink.workspace_id == workspace_id,
                        TopicEntityLink.topic_id == topic.id,
                        TopicEntityLink.entity_type == etype,
                        TopicEntityLink.entity_id == eid,
                    )
                )
                if existing_link is None:
                    self._db.add(
                        TopicEntityLink(
                            workspace_id=workspace_id,
                            research_session_id=session_id,
                            topic_id=topic.id,
                            entity_type=etype,
                            entity_id=eid,
                            relationship_strength=0.8,
                            discovery_method="deterministic",
                            explanation=f"Matched topic keywords: {matched_kws}.",
                            review_status="not_required",
                        )
                    )
                    links_created += 1

                ent_node = kg_nodes.get((etype, eid))
                if ent_node is not None:
                    self._kg_repo.upsert_edge(
                        workspace_id=workspace_id,
                        research_session_id=session_id,
                        source_node_id=ent_node.id,
                        target_node_id=topic_node.id,
                        relationship_type="BELONGS_TO",
                        description=f"Matched topic keywords: {matched_kws}.",
                        discovery_method="deterministic",
                        review_status="not_required",
                    )

        self._db.commit()
        return TopicDiscoveryResult(
            session_id=session_id,
            topics_created=topics_created,
            links_created=links_created,
            topics=self.list_topics(workspace_id, session_id),
        )

    def list_topics(self, workspace_id: str, session_id: str) -> list[TopicView]:
        self._require_session(workspace_id, session_id)
        links = list(
            self._db.scalars(
                select(TopicEntityLink).where(
                    TopicEntityLink.workspace_id == workspace_id,
                    TopicEntityLink.research_session_id == session_id,
                )
            ).all()
        )
        counts: dict[str, int] = {}
        for l in links:
            counts[l.topic_id] = counts.get(l.topic_id, 0) + 1

        if not counts:
            return []
        topics = list(
            self._db.scalars(
                select(Topic).where(
                    Topic.workspace_id == workspace_id,
                    Topic.id.in_(list(counts.keys())),
                )
            ).all()
        )
        return [
            TopicView(
                id=t.id,
                workspace_id=t.workspace_id,
                canonical_name=t.canonical_name,
                normalized_key=t.normalized_key,
                description=t.description,
                linked_entity_count=counts.get(t.id, 0),
                created_at=t.created_at,
            )
            for t in topics
        ]

    def get_topic(
        self, workspace_id: str, session_id: str, topic_id: str
    ) -> TopicView:
        self._require_session(workspace_id, session_id)
        topic = self._db.scalar(
            select(Topic).where(
                Topic.id == topic_id,
                Topic.workspace_id == workspace_id,
            )
        )
        if topic is None:
            raise HTTPException(status_code=404, detail="Topic not found.")
        count = int(
            self._db.scalar(
                select(func.count()).select_from(TopicEntityLink).where(
                    TopicEntityLink.workspace_id == workspace_id,
                    TopicEntityLink.research_session_id == session_id,
                    TopicEntityLink.topic_id == topic_id,
                )
            )
            or 0
        )
        if count == 0:
            raise HTTPException(status_code=404, detail="Topic not found in session.")
        return TopicView(
            id=topic.id,
            workspace_id=topic.workspace_id,
            canonical_name=topic.canonical_name,
            normalized_key=topic.normalized_key,
            description=topic.description,
            linked_entity_count=count,
            created_at=topic.created_at,
        )

    def list_gaps(
        self, workspace_id: str, session_id: str
    ) -> list[ResearchGapResponse]:
        self._require_session(workspace_id, session_id)
        rows = list(
            self._db.scalars(
                select(ResearchGap)
                .where(ResearchGap.session_id == session_id)
                .order_by(ResearchGap.created_at.desc())
            ).all()
        )
        return [
            ResearchGapResponse(
                id=g.id,
                session_id=g.session_id,
                execution_id=g.execution_id,
                gap_type=g.gap_type,
                description=g.description,
                severity=g.severity,
                status=g.status,
                created_at=g.created_at,
            )
            for g in rows
        ]

    def update_gap_status(
        self, workspace_id: str, session_id: str, gap_id: str, new_status: str
    ) -> ResearchGapResponse:
        self._require_session(workspace_id, session_id)
        gap = self._db.scalar(
            select(ResearchGap).where(
                ResearchGap.id == gap_id,
                ResearchGap.session_id == session_id,
            )
        )
        if gap is None:
            raise HTTPException(status_code=404, detail="Research gap not found.")
        gap.status = new_status
        self._db.commit()
        self._db.refresh(gap)
        return ResearchGapResponse(
            id=gap.id,
            session_id=gap.session_id,
            execution_id=gap.execution_id,
            gap_type=gap.gap_type,
            description=gap.description,
            severity=gap.severity,
            status=gap.status,
            created_at=gap.created_at,
        )

    def generate_recommendations(
        self, workspace_id: str, session_id: str
    ) -> list[ResearchRecommendationView]:
        self._require_session(workspace_id, session_id)
        existing_titles = {
            r.title
            for r in self._db.scalars(
                select(ResearchRecommendation).where(
                    ResearchRecommendation.workspace_id == workspace_id,
                    ResearchRecommendation.research_session_id == session_id,
                )
            ).all()
        }

        # 1. From open gaps
        gaps = list(
            self._db.scalars(
                select(ResearchGap).where(
                    ResearchGap.session_id == session_id,
                    ResearchGap.status.in_(["open", "acknowledged", "in_progress"]),
                )
            ).all()
        )
        for gap in gaps:
            title = f"Address {gap.gap_type}: {gap.description[:80]}"
            if title not in existing_titles:
                self._db.add(
                    ResearchRecommendation(
                        workspace_id=workspace_id,
                        research_session_id=session_id,
                        recommendation_type="gap_remediation",
                        title=title,
                        description=gap.description,
                        priority="high" if gap.severity == "high" else "medium",
                        rationale=f"Derived from open {gap.gap_type} gap.",
                        related_gap_id=gap.id,
                        generated_by="deterministic",
                    )
                )
                existing_titles.add(title)

        # 2. From unresolved contradictions
        cons = list(
            self._db.scalars(
                select(ContradictionRecord).where(
                    ContradictionRecord.session_id == session_id,
                    ContradictionRecord.status == "unresolved",
                )
            ).all()
        )
        for con in cons:
            title = f"Investigate contradiction: {con.reason[:80]}"
            if title not in existing_titles:
                self._db.add(
                    ResearchRecommendation(
                        workspace_id=workspace_id,
                        research_session_id=session_id,
                        recommendation_type="contradiction_resolution",
                        title=title,
                        description=con.temporal_or_scope_note or con.reason,
                        priority="high",
                        rationale="Unresolved contradiction between retrieved evidence passages.",
                        related_entity_ids=[
                            eid for eid in (con.evidence_a_id, con.evidence_b_id) if eid
                        ],
                        generated_by="deterministic",
                    )
                )
                existing_titles.add(title)

        # 3. From single-source / insufficient claims
        source_count = int(
            self._db.scalar(
                select(func.count()).select_from(ResearchSource).where(
                    ResearchSource.session_id == session_id
                )
            )
            or 0
        )
        weak_claims = list(
            self._db.scalars(
                select(ResearchClaim).where(
                    ResearchClaim.session_id == session_id,
                    ResearchClaim.verification_status.in_(
                        ["partially_supported", "insufficient_evidence", "pending_verification"]
                    ),
                )
            ).all()
        )
        if not weak_claims and source_count == 1:
            weak_claims = list(
                self._db.scalars(
                    select(ResearchClaim).where(ResearchClaim.session_id == session_id)
                ).all()
            )
        for cl in weak_claims[:5]:
            title = f"Corroborate claim: {cl.claim_text[:80]}"
            if title not in existing_titles:
                self._db.add(
                    ResearchRecommendation(
                        workspace_id=workspace_id,
                        research_session_id=session_id,
                        recommendation_type="claim_corroboration",
                        title=title,
                        description="Retrieve an independent source to corroborate or refute this claim.",
                        priority="medium",
                        rationale=(
                            "Only one source is currently attached to this session."
                            if source_count == 1
                            else f"Claim status is '{cl.verification_status}'."
                        ),
                        related_entity_ids=[cl.id],
                        generated_by="deterministic",
                    )
                )
                existing_titles.add(title)

        self._db.commit()
        return self.list_recommendations(workspace_id, session_id)

    def list_recommendations(
        self, workspace_id: str, session_id: str
    ) -> list[ResearchRecommendationView]:
        self._require_session(workspace_id, session_id)
        rows = list(
            self._db.scalars(
                select(ResearchRecommendation)
                .where(
                    ResearchRecommendation.workspace_id == workspace_id,
                    ResearchRecommendation.research_session_id == session_id,
                )
                .order_by(ResearchRecommendation.created_at.desc())
            ).all()
        )
        return [_to_rec_view(r) for r in rows]

    def update_recommendation_status(
        self,
        workspace_id: str,
        session_id: str,
        recommendation_id: str,
        new_status: str,
    ) -> ResearchRecommendationView:
        self._require_session(workspace_id, session_id)
        rec = self._db.scalar(
            select(ResearchRecommendation).where(
                ResearchRecommendation.id == recommendation_id,
                ResearchRecommendation.workspace_id == workspace_id,
                ResearchRecommendation.research_session_id == session_id,
            )
        )
        if rec is None:
            raise HTTPException(status_code=404, detail="Recommendation not found.")
        rec.status = new_status
        now = datetime.now(timezone.utc)
        if new_status == "dismissed":
            rec.dismissed_at = now
        elif new_status == "completed":
            rec.completed_at = now
        self._db.commit()
        self._db.refresh(rec)
        return _to_rec_view(rec)

    def get_timeline(
        self, workspace_id: str, session_id: str
    ) -> list[TimelineEventView]:
        sess = self._require_session(workspace_id, session_id)
        events: list[TimelineEventView] = [
            TimelineEventView(
                event_type="session_created",
                entity_type="research_session",
                entity_id=sess.id,
                title=f"Session created: {sess.title}",
                description=sess.original_task[:160],
                timestamp=sess.created_at,
            )
        ]

        for src in self._db.scalars(
            select(ResearchSource).where(ResearchSource.session_id == session_id)
        ).all():
            events.append(
                TimelineEventView(
                    event_type="source_uploaded",
                    entity_type="source",
                    entity_id=src.id,
                    title=f"Source uploaded: {src.original_filename}",
                    description=f"Status: {src.ingestion_status}",
                    timestamp=src.created_at,
                )
            )

        for exe in self._db.scalars(
            select(ResearchExecution).where(ResearchExecution.session_id == session_id)
        ).all():
            events.append(
                TimelineEventView(
                    event_type="execution_recorded",
                    entity_type="research_execution",
                    entity_id=exe.id,
                    title=f"Execution #{exe.execution_number} ({exe.status})",
                    description=f"Mode: {exe.execution_mode}",
                    timestamp=exe.created_at,
                )
            )

        for cl in self._db.scalars(
            select(ResearchClaim).where(ResearchClaim.session_id == session_id)
        ).all():
            events.append(
                TimelineEventView(
                    event_type="claim_created",
                    entity_type="claim",
                    entity_id=cl.id,
                    title=f"Claim recorded ({cl.verification_status})",
                    description=cl.claim_text[:160],
                    timestamp=cl.created_at,
                )
            )

        for a in self._db.scalars(
            select(ClaimAssessment).where(
                ClaimAssessment.workspace_id == workspace_id,
                ClaimAssessment.research_session_id == session_id,
            )
        ).all():
            events.append(
                TimelineEventView(
                    event_type="claim_assessed",
                    entity_type="claim_assessment",
                    entity_id=a.id,
                    title=f"Claim assessment v{a.assessment_version} ({a.status})",
                    description=a.reasoning_summary[:160],
                    timestamp=a.created_at,
                )
            )

        for con in self._db.scalars(
            select(ContradictionRecord).where(ContradictionRecord.session_id == session_id)
        ).all():
            events.append(
                TimelineEventView(
                    event_type="contradiction_detected",
                    entity_type="contradiction",
                    entity_id=con.id,
                    title=f"Contradiction detected ({con.status})",
                    description=con.reason[:160],
                    timestamp=con.created_at,
                )
            )

        events.sort(key=lambda e: e.timestamp or datetime.min.replace(tzinfo=timezone.utc))
        return events

    def get_coverage(
        self, workspace_id: str, session_id: str
    ) -> ResearchCoverageView:
        self._require_session(workspace_id, session_id)

        total_sources = int(
            self._db.scalar(
                select(func.count()).select_from(ResearchSource).where(
                    ResearchSource.session_id == session_id
                )
            )
            or 0
        )
        total_evidence = int(
            self._db.scalar(
                select(func.count()).select_from(EvidenceRecord).where(
                    EvidenceRecord.session_id == session_id
                )
            )
            or 0
        )
        claims = list(
            self._db.scalars(
                select(ResearchClaim).where(ResearchClaim.session_id == session_id)
            ).all()
        )
        claims_with_support = sum(
            1 for c in claims if c.verification_status in ("supported", "partially_supported")
        )
        claims_contested = sum(
            1 for c in claims if c.verification_status in ("contested", "contradicted")
        )
        unassessed = sum(
            1 for c in claims if c.verification_status in ("unassessed", "pending_verification", "insufficient_evidence")
        )
        unresolved_cons = int(
            self._db.scalar(
                select(func.count()).select_from(ContradictionRecord).where(
                    ContradictionRecord.session_id == session_id,
                    ContradictionRecord.status == "unresolved",
                )
            )
            or 0
        )
        topics_count = int(
            self._db.scalar(
                select(func.count(func.distinct(TopicEntityLink.topic_id))).where(
                    TopicEntityLink.workspace_id == workspace_id,
                    TopicEntityLink.research_session_id == session_id,
                )
            )
            or 0
        )
        open_gaps = int(
            self._db.scalar(
                select(func.count()).select_from(ResearchGap).where(
                    ResearchGap.session_id == session_id,
                    ResearchGap.status.in_(["open", "acknowledged", "in_progress"]),
                )
            )
            or 0
        )
        pending_rels = int(
            self._db.scalar(
                select(func.count()).select_from(RelationshipCandidate).where(
                    RelationshipCandidate.workspace_id == workspace_id,
                    RelationshipCandidate.research_session_id == session_id,
                    RelationshipCandidate.review_status == "pending",
                )
            )
            or 0
        )
        pending_recs = int(
            self._db.scalar(
                select(func.count()).select_from(ResearchRecommendation).where(
                    ResearchRecommendation.workspace_id == workspace_id,
                    ResearchRecommendation.research_session_id == session_id,
                    ResearchRecommendation.status.in_(["pending", "accepted", "in_progress"]),
                )
            )
            or 0
        )

        return ResearchCoverageView(
            session_id=session_id,
            total_sources=total_sources,
            total_evidence=total_evidence,
            total_claims=len(claims),
            claims_with_support=claims_with_support,
            claims_contested_or_contradicted=claims_contested,
            unassessed_claims=unassessed,
            unresolved_contradictions=unresolved_cons,
            topics_identified=topics_count,
            open_research_gaps=open_gaps,
            pending_relationship_reviews=pending_rels,
            pending_recommendations=pending_recs,
            definitions={
                "claims_with_support": "Claims with verification_status in ('supported', 'partially_supported').",
                "unassessed_claims": "Claims with status in ('unassessed', 'pending_verification', 'insufficient_evidence').",
                "topics_identified": "Distinct Topic IDs linked to entities in this session.",
            },
        )

    def get_workspace_dashboard(
        self, workspace_id: str
    ) -> WorkspaceIntelligenceDashboardView:
        session_ids = list(
            self._db.scalars(
                select(ResearchSession.id).where(
                    ResearchSession.workspace_id == workspace_id,
                    ResearchSession.status != "archived",
                )
            ).all()
        )
        if not session_ids:
            return WorkspaceIntelligenceDashboardView(
                workspace_id=workspace_id,
                total_sessions=0,
                total_sources=0,
                total_evidence=0,
                total_claims=0,
                supported_claims=0,
                contested_claims=0,
                contradicted_claims=0,
                claims_requiring_review=0,
                open_research_gaps=0,
                detected_contradictions=0,
                kg_nodes=0,
                kg_edges=0,
                pending_relationship_candidates=0,
                active_recommendations=0,
                identified_topics=0,
            )

        claims = list(
            self._db.scalars(
                select(ResearchClaim).where(ResearchClaim.session_id.in_(session_ids))
            ).all()
        )

        return WorkspaceIntelligenceDashboardView(
            workspace_id=workspace_id,
            total_sessions=len(session_ids),
            total_sources=int(
                self._db.scalar(
                    select(func.count()).select_from(ResearchSource).where(
                        ResearchSource.session_id.in_(session_ids)
                    )
                )
                or 0
            ),
            total_evidence=int(
                self._db.scalar(
                    select(func.count()).select_from(EvidenceRecord).where(
                        EvidenceRecord.session_id.in_(session_ids)
                    )
                )
                or 0
            ),
            total_claims=len(claims),
            supported_claims=sum(1 for c in claims if c.verification_status == "supported"),
            contested_claims=sum(1 for c in claims if c.verification_status == "contested"),
            contradicted_claims=sum(1 for c in claims if c.verification_status == "contradicted"),
            claims_requiring_review=sum(
                1 for c in claims if c.verification_status in ("requires_review", "partially_supported", "pending_verification")
            ),
            open_research_gaps=int(
                self._db.scalar(
                    select(func.count()).select_from(ResearchGap).where(
                        ResearchGap.session_id.in_(session_ids),
                        ResearchGap.status.in_(["open", "acknowledged", "in_progress"]),
                    )
                )
                or 0
            ),
            detected_contradictions=int(
                self._db.scalar(
                    select(func.count()).select_from(ContradictionRecord).where(
                        ContradictionRecord.session_id.in_(session_ids)
                    )
                )
                or 0
            ),
            kg_nodes=int(
                self._db.scalar(
                    select(func.count()).select_from(KnowledgeGraphNode).where(
                        KnowledgeGraphNode.workspace_id == workspace_id
                    )
                )
                or 0
            ),
            kg_edges=int(
                self._db.scalar(
                    select(func.count()).select_from(KnowledgeGraphEdge).where(
                        KnowledgeGraphEdge.workspace_id == workspace_id
                    )
                )
                or 0
            ),
            pending_relationship_candidates=int(
                self._db.scalar(
                    select(func.count()).select_from(RelationshipCandidate).where(
                        RelationshipCandidate.workspace_id == workspace_id,
                        RelationshipCandidate.review_status == "pending",
                    )
                )
                or 0
            ),
            active_recommendations=int(
                self._db.scalar(
                    select(func.count()).select_from(ResearchRecommendation).where(
                        ResearchRecommendation.workspace_id == workspace_id,
                        ResearchRecommendation.status.in_(["pending", "accepted", "in_progress"]),
                    )
                )
                or 0
            ),
            identified_topics=int(
                self._db.scalar(
                    select(func.count()).select_from(Topic).where(
                        Topic.workspace_id == workspace_id
                    )
                )
                or 0
            ),
        )
