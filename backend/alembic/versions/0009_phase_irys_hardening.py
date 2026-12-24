"""Phase Irys Hardening: approval hash binding, disclosure network, and composite tx index."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0009_phase_irys_hardening"
down_revision = "0008_phase_irys_datachain"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("irys_artifacts") as batch_op:
        batch_op.add_column(sa.Column("approved_content_hash", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("disclosure_network", sa.String(length=32), nullable=True))

    op.create_index("ix_irys_tx_ws_artifact", "irys_transactions", ["workspace_id", "artifact_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_irys_tx_ws_artifact", table_name="irys_transactions")
    with op.batch_alter_table("irys_artifacts") as batch_op:
        batch_op.drop_column("disclosure_network")
        batch_op.drop_column("approved_content_hash")
