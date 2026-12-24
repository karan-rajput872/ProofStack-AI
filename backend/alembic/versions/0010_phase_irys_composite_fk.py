"""Phase Irys Composite FK: enforce same-workspace invariant between irys_transactions and irys_artifacts."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0010_phase_irys_composite_fk"
down_revision = "0009_phase_irys_hardening"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    bad_count = bind.execute(
        sa.text(
            "SELECT COUNT(*) FROM irys_transactions t "
            "LEFT JOIN irys_artifacts a ON t.artifact_id = a.id "
            "WHERE a.id IS NULL OR t.workspace_id <> a.workspace_id"
        )
    ).scalar_one()
    if bad_count and int(bad_count) > 0:
        raise RuntimeError(
            f"Cannot enforce composite workspace FK: found {int(bad_count)} orphaned or cross-workspace irys_transactions rows."
        )

    with op.batch_alter_table("irys_artifacts") as batch_op:
        batch_op.create_unique_constraint("uq_irys_artifacts_ws_id", ["workspace_id", "id"])

    inspector = sa.inspect(bind)
    old_fks = [
        fk
        for fk in inspector.get_foreign_keys("irys_transactions")
        if fk.get("constrained_columns") == ["artifact_id"]
    ]
    old_fk_names = [fk["name"] for fk in old_fks if fk.get("name")]
    has_unnamed_old_fk = any(fk.get("name") is None for fk in old_fks)
    is_sqlite = bind.dialect.name == "sqlite"

    batch_kwargs: dict = {"recreate": "always" if is_sqlite else "auto"}
    if is_sqlite and has_unnamed_old_fk:
        batch_kwargs["naming_convention"] = {
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s"
        }

    with op.batch_alter_table("irys_transactions", **batch_kwargs) as batch_op:
        for fk_name in old_fk_names:
            batch_op.drop_constraint(fk_name, type_="foreignkey")
        if is_sqlite and has_unnamed_old_fk:
            batch_op.drop_constraint(
                "fk_irys_transactions_artifact_id_irys_artifacts", type_="foreignkey"
            )
        batch_op.create_foreign_key(
            "fk_irys_tx_ws_artifact",
            "irys_artifacts",
            ["workspace_id", "artifact_id"],
            ["workspace_id", "id"],
            ondelete="CASCADE",
        )


def downgrade() -> None:
    bind = op.get_bind()
    is_sqlite = bind.dialect.name == "sqlite"
    with op.batch_alter_table("irys_transactions", recreate="always" if is_sqlite else "auto") as batch_op:
        batch_op.drop_constraint("fk_irys_tx_ws_artifact", type_="foreignkey")
        batch_op.create_foreign_key(
            "fk_irys_transactions_artifact_id",
            "irys_artifacts",
            ["artifact_id"],
            ["id"],
            ondelete="CASCADE",
        )

    with op.batch_alter_table("irys_artifacts") as batch_op:
        batch_op.drop_constraint("uq_irys_artifacts_ws_id", type_="unique")
