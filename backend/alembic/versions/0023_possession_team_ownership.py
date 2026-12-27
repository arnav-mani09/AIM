"""Explicit team ownership for new manual and CSV possessions."""

from alembic import op
import sqlalchemy as sa

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def _check_sqlite_batch_safety() -> None:
    if op.get_context().dialect.name == "sqlite":
        if op.get_bind().exec_driver_sql("PRAGMA foreign_keys").scalar():
            raise RuntimeError(
                "SQLite migration 0023 requires foreign_keys=OFF before the migration "
                "transaction; restore enforcement and run PRAGMA foreign_key_check afterward"
            )


def upgrade() -> None:
    _check_sqlite_batch_safety()
    op.add_column("possession", sa.Column("team_id", sa.Integer(), nullable=True))
    with op.batch_alter_table("possession") as batch:
        batch.create_foreign_key("fk_possession_team_id_team", "team", ["team_id"], ["id"])


def downgrade() -> None:
    _check_sqlite_batch_safety()
    with op.batch_alter_table("possession") as batch:
        batch.drop_constraint("fk_possession_team_id_team", type_="foreignkey")
        batch.drop_column("team_id")
