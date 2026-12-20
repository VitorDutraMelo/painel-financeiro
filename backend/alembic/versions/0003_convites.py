"""acesso por convite"""
import sqlalchemy as sa

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("invited_at", sa.DateTime(timezone=True)))
    op.create_table("used_invites", sa.Column("code_hash", sa.String(64), primary_key=True),
                    sa.Column("used_at", sa.DateTime(timezone=True), nullable=False))


def downgrade() -> None:
    op.drop_table("used_invites")
    op.drop_column("users", "invited_at")
