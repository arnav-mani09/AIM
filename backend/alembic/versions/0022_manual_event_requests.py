"""Durable scoped manual possession, event and team swap identities."""

from alembic import op
import sqlalchemy as sa

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "manual_event_request",
        sa.Column("created_by_id", sa.Integer(), nullable=False),
        sa.Column("team_id", sa.Integer(), nullable=False),
        sa.Column("resource_id", sa.Integer(), nullable=False),
        sa.Column("operation", sa.String(32), nullable=False),
        sa.Column("client_request_id", sa.String(36), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("possession_id", sa.Integer(), nullable=True),
        sa.Column("event_id", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("created_by_id", "team_id", "resource_id", "operation", "client_request_id"),
        sa.UniqueConstraint("possession_id"),
        sa.UniqueConstraint("event_id"),
        sa.ForeignKeyConstraint(["created_by_id"], ["user.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["possession_id"], ["possession.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["event_id"], ["shot_event.id"], ondelete="SET NULL"),
    )


def downgrade() -> None:
    op.drop_table("manual_event_request")
