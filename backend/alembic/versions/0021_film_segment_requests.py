"""Durable scoped segment creation and publication identities."""

from alembic import op
import sqlalchemy as sa

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "film_segment_request",
        sa.Column("created_by_id", sa.Integer(), nullable=False),
        sa.Column("team_id", sa.Integer(), nullable=False),
        sa.Column("upload_id", sa.Integer(), nullable=False),
        sa.Column("operation", sa.String(16), nullable=False),
        sa.Column("client_request_id", sa.String(36), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("segment_id", sa.Integer(), nullable=True),
        sa.Column("clip_id", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("created_by_id", "team_id", "upload_id", "operation", "client_request_id"),
        sa.UniqueConstraint("segment_id"),
        sa.UniqueConstraint("clip_id"),
        sa.ForeignKeyConstraint(["created_by_id"], ["user.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["segment_id"], ["film_segment.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["clip_id"], ["clip.id"], ondelete="SET NULL"),
    )


def downgrade() -> None:
    op.drop_table("film_segment_request")
