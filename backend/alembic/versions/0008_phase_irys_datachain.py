"""Phase Irys Datachain: irys_artifacts and irys_transactions tables."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0008_phase_irys_datachain"
down_revision = "0007_phase51_platform"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "irys_artifacts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=128), nullable=False),
        sa.Column("research_run_id", sa.String(length=36), nullable=False),
        sa.Column("artifact_type", sa.String(length=64), nullable=False),
        sa.Column("schema_version", sa.String(length=32), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("content_size", sa.Integer(), nullable=False),
        sa.Column("mime_type", sa.String(length=128), nullable=False),
        sa.Column("sanitization_status", sa.String(length=32), nullable=False),
        sa.Column("upload_status", sa.String(length=32), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("approved_by", sa.String(length=128), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["research_run_id"], ["research_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("research_run_id", "content_hash", name="uq_irys_artifact_run_hash"),
    )
    op.create_index("ix_irys_artifacts_workspace_id", "irys_artifacts", ["workspace_id"], unique=False)
    op.create_index("ix_irys_artifacts_research_run_id", "irys_artifacts", ["research_run_id"], unique=False)
    op.create_index("ix_irys_artifacts_content_hash", "irys_artifacts", ["content_hash"], unique=False)
    op.create_index("ix_irys_artifacts_upload_status", "irys_artifacts", ["upload_status"], unique=False)
    op.create_index("ix_irys_artifacts_verification_status", "irys_artifacts", ["verification_status"], unique=False)
    op.create_index("ix_irys_artifacts_ws_run", "irys_artifacts", ["workspace_id", "research_run_id"], unique=False)

    op.create_table(
        "irys_transactions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=128), nullable=False),
        sa.Column("artifact_id", sa.String(length=36), nullable=False),
        sa.Column("network", sa.String(length=32), nullable=False),
        sa.Column("token", sa.String(length=32), nullable=False),
        sa.Column("transaction_id", sa.String(length=128), nullable=True),
        sa.Column("uploader_address", sa.String(length=128), nullable=True),
        sa.Column("gateway_url", sa.String(length=512), nullable=True),
        sa.Column("is_mock", sa.Boolean(), nullable=False),
        sa.Column("receipt_metadata", sa.JSON(), nullable=True),
        sa.Column("readback_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_hash", sa.String(length=64), nullable=True),
        sa.Column("verification_result", sa.String(length=32), nullable=False),
        sa.Column("failure_code", sa.String(length=64), nullable=True),
        sa.Column("failure_message", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["artifact_id"], ["irys_artifacts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
        sa.UniqueConstraint("transaction_id"),
    )
    op.create_index("ix_irys_transactions_workspace_id", "irys_transactions", ["workspace_id"], unique=False)
    op.create_index("ix_irys_transactions_artifact_id", "irys_transactions", ["artifact_id"], unique=False)
    op.create_index("ix_irys_transactions_transaction_id", "irys_transactions", ["transaction_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_irys_transactions_transaction_id", table_name="irys_transactions")
    op.drop_index("ix_irys_transactions_artifact_id", table_name="irys_transactions")
    op.drop_index("ix_irys_transactions_workspace_id", table_name="irys_transactions")
    op.drop_table("irys_transactions")
    op.drop_index("ix_irys_artifacts_ws_run", table_name="irys_artifacts")
    op.drop_index("ix_irys_artifacts_verification_status", table_name="irys_artifacts")
    op.drop_index("ix_irys_artifacts_upload_status", table_name="irys_artifacts")
    op.drop_index("ix_irys_artifacts_content_hash", table_name="irys_artifacts")
    op.drop_index("ix_irys_artifacts_research_run_id", table_name="irys_artifacts")
    op.drop_index("ix_irys_artifacts_workspace_id", table_name="irys_artifacts")
    op.drop_table("irys_artifacts")
