"""Phase 3B relationship candidates table (kg_relationship_candidates).

Revision ID: 0003_phase3b_candidates
Revises: 0002_phase3_knowledge_graph
Create Date: 2026-12-20
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_phase3b_candidates"
down_revision: Union[str, Sequence[str], None] = "0002_phase3_knowledge_graph"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "kg_relationship_candidates",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=128), nullable=False),
        sa.Column("research_session_id", sa.String(length=36), nullable=False),
        sa.Column("source_node_id", sa.String(length=36), nullable=False),
        sa.Column("target_node_id", sa.String(length=36), nullable=False),
        sa.Column("proposed_relationship_type", sa.String(length=40), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("discovery_method", sa.String(length=32), nullable=False),
        sa.Column("supporting_references", sa.JSON(), nullable=True),
        sa.Column("provider_metadata", sa.JSON(), nullable=True),
        sa.Column("review_status", sa.String(length=24), nullable=False),
        sa.Column("reviewed_by", sa.String(length=128), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["research_session_id"], ["research_sessions.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["source_node_id"], ["kg_nodes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_node_id"], ["kg_nodes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id",
            "source_node_id",
            "target_node_id",
            "proposed_relationship_type",
            name="uq_kg_candidate_unique_rel",
        ),
    )
    op.create_index(
        "ix_kg_relationship_candidates_workspace_id",
        "kg_relationship_candidates",
        ["workspace_id"],
    )
    op.create_index(
        "ix_kg_relationship_candidates_research_session_id",
        "kg_relationship_candidates",
        ["research_session_id"],
    )
    op.create_index(
        "ix_kg_relationship_candidates_source_node_id",
        "kg_relationship_candidates",
        ["source_node_id"],
    )
    op.create_index(
        "ix_kg_relationship_candidates_target_node_id",
        "kg_relationship_candidates",
        ["target_node_id"],
    )
    op.create_index(
        "ix_kg_relationship_candidates_review_status",
        "kg_relationship_candidates",
        ["review_status"],
    )
    op.create_index(
        "ix_kg_candidates_ws_session_status",
        "kg_relationship_candidates",
        ["workspace_id", "research_session_id", "review_status"],
    )


def downgrade() -> None:
    op.drop_table("kg_relationship_candidates")
