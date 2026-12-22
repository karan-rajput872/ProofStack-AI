"""Phase 3D discovery tables (topics, topic_entity_links, research_recommendations).

Revision ID: 0005_phase3d_discovery
Revises: 0004_phase3c_claim_assessments
Create Date: 2026-12-20
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005_phase3d_discovery"
down_revision: Union[str, Sequence[str], None] = "0004_phase3c_claim_assessments"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "topics",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=128), nullable=False),
        sa.Column("canonical_name", sa.String(length=160), nullable=False),
        sa.Column("normalized_key", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "normalized_key", name="uq_topic_ws_norm_key"),
    )
    op.create_index("ix_topics_workspace_id", "topics", ["workspace_id"])

    op.create_table(
        "topic_entity_links",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=128), nullable=False),
        sa.Column("research_session_id", sa.String(length=36), nullable=False),
        sa.Column("topic_id", sa.String(length=36), nullable=False),
        sa.Column("entity_type", sa.String(length=40), nullable=False),
        sa.Column("entity_id", sa.String(length=64), nullable=False),
        sa.Column("relationship_strength", sa.Float(), nullable=True),
        sa.Column("discovery_method", sa.String(length=32), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("review_status", sa.String(length=24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["research_session_id"], ["research_sessions.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["topic_id"], ["topics.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id", "topic_id", "entity_type", "entity_id", name="uq_topic_entity_link"
        ),
    )
    op.create_index("ix_topic_entity_links_workspace_id", "topic_entity_links", ["workspace_id"])
    op.create_index(
        "ix_topic_entity_links_research_session_id",
        "topic_entity_links",
        ["research_session_id"],
    )
    op.create_index("ix_topic_entity_links_topic_id", "topic_entity_links", ["topic_id"])

    op.create_table(
        "research_recommendations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=128), nullable=False),
        sa.Column("research_session_id", sa.String(length=36), nullable=False),
        sa.Column("recommendation_type", sa.String(length=48), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("priority", sa.String(length=24), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("related_gap_id", sa.String(length=36), nullable=True),
        sa.Column("related_topic_id", sa.String(length=36), nullable=True),
        sa.Column("related_entity_ids", sa.JSON(), nullable=True),
        sa.Column("expected_research_value", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("generated_by", sa.String(length=48), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dismissed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["research_session_id"], ["research_sessions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_research_recommendations_workspace_id",
        "research_recommendations",
        ["workspace_id"],
    )
    op.create_index(
        "ix_research_recommendations_research_session_id",
        "research_recommendations",
        ["research_session_id"],
    )
    op.create_index(
        "ix_research_recommendations_status",
        "research_recommendations",
        ["status"],
    )


def downgrade() -> None:
    op.drop_table("research_recommendations")
    op.drop_table("topic_entity_links")
    op.drop_table("topics")
