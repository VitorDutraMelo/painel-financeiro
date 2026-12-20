"""segunda corretora: origem de cada dado e autorização oficial"""
import sqlalchemy as sa

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = depends_on = None
TS = sa.DateTime(timezone=True)
TAGGED = ("connections", "trades", "cash_movements", "balance_snapshots")
ORIGIN = ["user_id", "balance_id", "instrument_type", "external_id"]


def _user(**kw):
    return sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                     nullable=False, **kw)


def upgrade() -> None:
    for table in TAGGED:
        op.add_column(table, sa.Column("broker", sa.String(10), nullable=False, server_default="iqoption"))
    op.drop_constraint("connections_pkey", "connections", type_="primary")
    op.create_primary_key("connections_pkey", "connections", ["user_id", "broker"])
    op.execute("INSERT INTO connections (user_id, broker, status, open_positions_known, rejected_count) "
               "SELECT id, 'bullex', 'disconnected', false, 0 FROM users")
    op.drop_constraint("uq_trade_origin", "trades", type_="unique")
    op.create_unique_constraint("uq_trade_origin", "trades", [ORIGIN[0], "broker", *ORIGIN[1:]])
    op.add_column("risk_settings", sa.Column("currency", sa.String(3)))
    op.execute("UPDATE risk_settings SET currency = (SELECT currency FROM connections c WHERE "
               "c.user_id = risk_settings.user_id AND c.broker = 'iqoption')")
    op.create_table("broker_grants", sa.Column("id", sa.Uuid(), primary_key=True), _user(),
                    sa.Column("broker", sa.String(10), nullable=False),
                    sa.Column("secret", sa.Text(), nullable=False),
                    sa.Column("expires_at", TS, nullable=False),
                    sa.Column("next_sync_at", TS, nullable=False, index=True),
                    sa.Column("failures", sa.Integer(), nullable=False),
                    sa.Column("created_at", TS, nullable=False),
                    sa.UniqueConstraint("user_id", "broker", name="uq_grant_broker"))
    op.create_table("broker_requests", sa.Column("state_hash", sa.String(64), primary_key=True),
                    _user(index=True), sa.Column("broker", sa.String(10), nullable=False),
                    sa.Column("secret", sa.Text(), nullable=False),
                    sa.Column("expires_at", TS, nullable=False))


def downgrade() -> None:
    """Volta a uma corretora só: os dados da Bullex são apagados."""
    op.drop_table("broker_requests")
    op.drop_table("broker_grants")
    op.drop_column("risk_settings", "currency")
    for table in TAGGED:
        op.execute(f"DELETE FROM {table} WHERE broker <> 'iqoption'")  # noqa: S608
    op.drop_constraint("uq_trade_origin", "trades", type_="unique")
    op.create_unique_constraint("uq_trade_origin", "trades", ORIGIN)
    op.drop_constraint("connections_pkey", "connections", type_="primary")
    op.create_primary_key("connections_pkey", "connections", ["user_id"])
    for table in TAGGED:
        op.drop_column(table, "broker")
