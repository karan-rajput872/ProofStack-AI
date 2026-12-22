"""Phase 3A knowledge graph tables (kg_nodes, kg_edges).

Revision ID: 0002_phase3_knowledge_graph
Revises: 0001_initial_phase2
Create Date: 2026-12-20
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_phase3_knowledge_graph"
down_revision: Union[str, Sequence[str], None] = "0001_initial_phase2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "kg_nodes",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=128), nullable=False),
        sa.Column("research_session_id", sa.String(length=36), nullable=True),
        sa.Column("node_type", sa.String(length=40), nullable=False),
        sa.Column("entity_key", sa.String(length=255), nullable=False),
        sa.Column("label", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("properties", sa.JSON(), nullable=True),
        sa.Column("source_entity_id", sa.String(length=64), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["research_session_id"], ["research_sessions.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id", "entity_key", name="uq_kg_node_workspace_entity_key"
        ),
    )
    op.create_index("ix_kg_nodes_workspace_id", "kg_nodes", ["workspace_id"])
    op.create_index("ix_kg_nodes_research_session_id", "kg_nodes", ["research_session_id"])
    op.create_index("ix_kg_nodes_node_type", "kg_nodes", ["node_type"])
    op.create_index("ix_kg_nodes_source_entity_id", "kg_nodes", ["source_entity_id"])
    op.create_index(
        "ix_kg_nodes_ws_session_type",
        "kg_nodes",
        ["workspace_id", "research_session_id", "node_type"],
    )

    op.create_table(
        "kg_edges",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=128), nullable=False),
        sa.Column("research_session_id", sa.String(length=36), nullable=True),
        sa.Column("source_node_id", sa.String(length=36), nullable=False),
        sa.Column("target_node_id", sa.String(length=36), nullable=False),
        sa.Column("relationship_type", sa.String(length=40), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("properties", sa.JSON(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("provenance", sa.JSON(), nullable=True),
        sa.Column("discovery_method", sa.String(length=32), nullable=False),
        sa.Column("review_status", sa.String(length=24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by", sa.String(length=128), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["research_session_id"], ["research_sessions.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["source_node_id"], ["kg_nodes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_node_id"], ["kg_nodes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id",
            "source_node_id",
            "target_node_id",
            "relationship_type",
            name="uq_kg_edge_unique_rel",
        ),
    )
    op.create_index("ix_kg_edges_workspace_id", "kg_edges", ["workspace_id"])
    op.create_index("ix_kg_edges_research_session_id", "kg_edges", ["research_session_id"])
    op.create_index("ix_kg_edges_source_node_id", "kg_edges", ["source_node_id"])
    op.create_index("ix_kg_edges_target_node_id", "kg_edges", ["target_node_id"])
    op.create_index("ix_kg_edges_relationship_type", "kg_edges", ["relationship_type"])
    op.create_index("ix_kg_edges_review_status", "kg_edges", ["review_status"])
    op.create_index(
        "ix_kg_edges_ws_session_rel",
        "kg_edges",
        ["workspace_id", "research_session_id", "relationship_type"],
    )


def downgrade() -> None:
    op.drop_table("kg_edges")
    op.drop_table("kg_nodes")
