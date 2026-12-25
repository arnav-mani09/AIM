"""Durable creator-scoped team creation identities."""

from alembic import op
import sqlalchemy as sa

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "team_creation_request",
        sa.Column("created_by_id", sa.Integer(), nullable=False),
        sa.Column("client_request_id", sa.String(36), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("membership_id", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("created_by_id", "client_request_id"),
        sa.UniqueConstraint("membership_id"),
        sa.ForeignKeyConstraint(["created_by_id"], ["user.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["membership_id"], ["team_membership.id"], ondelete="SET NULL"),
    )


def downgrade() -> None:
    op.drop_table("team_creation_request")
