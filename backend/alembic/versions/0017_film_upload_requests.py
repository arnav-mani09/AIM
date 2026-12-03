"""Durable scoped upload replay identities, retained after film deletion."""

from alembic import op
import sqlalchemy as sa

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "film_upload_request",
        sa.Column("team_id", sa.Integer(), nullable=False),
        sa.Column("uploaded_by_id", sa.Integer(), nullable=False),
        sa.Column("client_request_id", sa.String(36), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("upload_id", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("team_id", "uploaded_by_id", "client_request_id"),
        sa.UniqueConstraint("upload_id"),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["uploaded_by_id"], ["user.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["upload_id"], ["game_upload.id"], ondelete="SET NULL"),
    )


def downgrade() -> None:
    op.drop_table("film_upload_request")
