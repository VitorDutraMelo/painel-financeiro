"""menos índices repetidos, índice de operações abertas e versão dos dados"""
import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = depends_on = None
REPEATED = ("trades", "balance_snapshots", "notifications")


def upgrade() -> None:
    for table in REPEATED:
        op.drop_index(f"ix_{table}_user_id", table_name=table)
    op.create_index("ix_trades_open", "trades", ["user_id"], postgresql_where=sa.text("status = 'open'"))
    for column in ("data_version", "risk_version"):
        op.add_column("connections", sa.Column(column, sa.Integer(), server_default="0", nullable=False))


def downgrade() -> None:
    for column in ("risk_version", "data_version"):
        op.drop_column("connections", column)
    op.drop_index("ix_trades_open", table_name="trades")
    for table in REPEATED:
        op.create_index(f"ix_{table}_user_id", table, ["user_id"])
