"""aceite de documentos, administrador e convites pelo painel"""
import sqlalchemy as sa

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = depends_on = None
TS = sa.DateTime(timezone=True)


def _user(name: str, **kw):
    return sa.Column(name, sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, **kw)


def upgrade() -> None:
    op.add_column("users", sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false()))
    # Quem já era o único usuário é quem instalou o painel. Havendo mais de um, ninguém é promovido.
    op.execute("UPDATE users SET is_admin = true WHERE (SELECT count(*) FROM users) = 1")
    op.create_table("acceptances", _user("user_id", primary_key=True),
                    sa.Column("kind", sa.String(10), primary_key=True),
                    sa.Column("version", sa.String(20), primary_key=True),
                    sa.Column("accepted_at", TS, nullable=False))
    op.create_table("invites", sa.Column("id", sa.Uuid(), primary_key=True), _user("created_by", index=True),
                    sa.Column("label", sa.String(60), nullable=False),
                    sa.Column("code_hash", sa.String(64), nullable=False, unique=True),
                    sa.Column("created_at", TS, nullable=False), sa.Column("expires_at", TS, nullable=False),
                    sa.Column("used_at", TS))


def downgrade() -> None:
    op.drop_table("invites")
    op.drop_table("acceptances")
    op.drop_column("users", "is_admin")
