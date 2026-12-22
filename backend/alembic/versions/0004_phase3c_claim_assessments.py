"""Phase 3C claim assessments table (claim_assessments).

Revision ID: 0004_phase3c_claim_assessments
Revises: 0003_phase3b_candidates
Create Date: 2026-12-20
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_phase3c_claim_assessments"
down_revision: Union[str, Sequence[str], None] = "0003_phase3b_candidates"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "claim_assessments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=128), nullable=False),
        sa.Column("research_session_id", sa.String(length=36), nullable=False),
        sa.Column("claim_id", sa.String(length=36), nullable=False),
        sa.Column("assessment_version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("score_definition", sa.String(length=128), nullable=True),
        sa.Column("supporting_evidence_ids", sa.JSON(), nullable=True),
        sa.Column("challenging_evidence_ids", sa.JSON(), nullable=True),
        sa.Column("evidence_summary", sa.JSON(), nullable=True),
        sa.Column("reasoning_summary", sa.Text(), nullable=False),
        sa.Column("uncertainty_notes", sa.Text(), nullable=True),
        sa.Column("missing_information", sa.Text(), nullable=True),
        sa.Column("assessment_method", sa.String(length=32), nullable=False),
        sa.Column("provider_metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=128), nullable=True),
        sa.Column("review_status", sa.String(length=24), nullable=False),
        sa.Column("reviewed_by", sa.String(length=128), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["claim_id"], ["research_claims.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["research_session_id"], ["research_sessions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("claim_id", "assessment_version", name="uq_claim_assessment_version"),
    )
    op.create_index("ix_claim_assessments_workspace_id", "claim_assessments", ["workspace_id"])
    op.create_index(
        "ix_claim_assessments_research_session_id",
        "claim_assessments",
        ["research_session_id"],
    )
    op.create_index("ix_claim_assessments_claim_id", "claim_assessments", ["claim_id"])
    op.create_index(
        "ix_claim_assessments_ws_claim",
        "claim_assessments",
        ["workspace_id", "claim_id"],
    )


def downgrade() -> None:
    op.drop_table("claim_assessments")
