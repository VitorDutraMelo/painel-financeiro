import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base
from .types import Moment as TS, Money


def now() -> datetime:
    return datetime.now(UTC)


def pk() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid4)


def owner(index: bool = True) -> Mapped[uuid.UUID]:
    """Dono da linha. Sem índice próprio quando outro índice da tabela já começa por user_id."""
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=index)


def broker(**kw) -> Mapped[str]:
    """Corretora de origem. Tudo o que existia antes da segunda corretora é da IQ Option."""
    return mapped_column(String(10), default="iqoption", server_default="iqoption", **kw)


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    email_verified_at: Mapped[datetime | None] = mapped_column(TS)
    # Acesso liberado sem confirmar o e-mail, que segue marcado como não confirmado.
    invited_at: Mapped[datetime | None] = mapped_column(TS)
    # Sem uso desde o fim dos convites; fica para não alterar o banco publicado.
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    timezone: Mapped[str] = mapped_column(String(64), default="America/Sao_Paulo")
    # None = moeda original da conta da corretora.
    display_currency: Mapped[str | None] = mapped_column(String(3))
    # {"tipo": false} desliga; ausente = ligado.
    notification_prefs: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(TS, default=now)


class UserSession(Base):
    __tablename__ = "sessions"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = owner()
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    user_agent: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(TS, default=now)
    last_seen_at: Mapped[datetime] = mapped_column(TS, default=now)
    expires_at: Mapped[datetime] = mapped_column(TS)


class EmailToken(Base):
    __tablename__ = "email_tokens"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = owner()
    kind: Mapped[str] = mapped_column(String(10))  # verify | reset
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(TS)
    used_at: Mapped[datetime | None] = mapped_column(TS)


class Acceptance(Base):
    """Versão de cada documento aceita por cada pessoa. Aceites antigos são mantidos."""
    __tablename__ = "acceptances"
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(10), primary_key=True)  # terms | risk
    version: Mapped[str] = mapped_column(String(20), primary_key=True)
    accepted_at: Mapped[datetime] = mapped_column(TS, default=now)


class Invite(Base):
    __tablename__ = "invites"
    id: Mapped[uuid.UUID] = pk()
    created_by: Mapped[uuid.UUID] = owner()
    label: Mapped[str] = mapped_column(String(60))  # anotação de quem convidou
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(TS, default=now)
    expires_at: Mapped[datetime] = mapped_column(TS)
    used_at: Mapped[datetime | None] = mapped_column(TS)


class UsedInvite(Base):
    """Sem uso, como `invites`: só preserva o banco publicado."""
    __tablename__ = "used_invites"
    code_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    used_at: Mapped[datetime] = mapped_column(TS, default=now)


class RateLimit(Base):
    __tablename__ = "rate_limits"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    reset_at: Mapped[datetime] = mapped_column(TS)
    count: Mapped[int] = mapped_column(Integer, default=0)


class Connection(Base):
    """Vínculo do usuário com UMA conta real em cada corretora."""
    __tablename__ = "connections"
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    broker: Mapped[str] = broker(primary_key=True)
    status: Mapped[str] = mapped_column(String(24), default="disconnected")
    balance_id: Mapped[str | None] = mapped_column(String(40))
    currency: Mapped[str | None] = mapped_column(String(3))
    available: Mapped[Decimal | None] = mapped_column(Money)
    open_positions_known: Mapped[bool] = mapped_column(Boolean, default=False)
    rejected_count: Mapped[int] = mapped_column(Integer, default=0)
    last_sync_at: Mapped[datetime | None] = mapped_column(TS)
    # Só avança quando uma sincronização termina por completo.
    synced_until: Mapped[datetime | None] = mapped_column(TS)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(TS)
    last_error: Mapped[str | None] = mapped_column(String(40))
    pending_command: Mapped[str | None] = mapped_column(String(12))  # sync | reconnect
    # Muda a cada alteração de operações, saldos ou movimentações (ver memo.py).
    data_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Versão dos dados na última avaliação de metas e limites.
    risk_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class BrokerGrant(Base):
    """Autorização oficial (OAuth) dada na página da corretora. `secret` é cifrado: ver vault.py."""
    __tablename__ = "broker_grants"
    __table_args__ = (UniqueConstraint("user_id", "broker", name="uq_grant_broker"),)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = owner(index=False)
    broker: Mapped[str] = mapped_column(String(10))
    secret: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(TS)  # validade do token de acesso
    next_sync_at: Mapped[datetime] = mapped_column(TS, index=True)
    failures: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(TS, default=now)


class BrokerRequest(Base):
    """Autorização em andamento. Uso único, presa à pessoa e à corretora que a iniciaram."""
    __tablename__ = "broker_requests"
    state_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = owner()
    broker: Mapped[str] = mapped_column(String(10))
    secret: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(TS)


class Device(Base):
    """Conector instalado no computador. Só existe para a IQ Option."""
    __tablename__ = "devices"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = owner()
    name: Mapped[str] = mapped_column(String(80))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(TS, default=now)


class PairingCode(Base):
    __tablename__ = "pairing_codes"
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(TS)


class Trade(Base):
    __tablename__ = "trades"
    __table_args__ = (
        UniqueConstraint("user_id", "broker", "balance_id", "instrument_type", "external_id",
                         name="uq_trade_origin"),
        Index("ix_trades_user_closed", "user_id", "closed_at"),
        Index("ix_trades_open", "user_id", postgresql_where=text("status = 'open'"),
              sqlite_where=text("status = 'open'")),
        CheckConstraint("status in ('open','closed')", name="ck_trade_status"),
        CheckConstraint("status = 'open' or (closed_at is not null and net_pnl is not null)",
                        name="ck_trade_closed_complete"),
    )
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = owner(index=False)
    broker: Mapped[str] = broker()
    balance_id: Mapped[str] = mapped_column(String(40))
    external_id: Mapped[str] = mapped_column(String(80))
    instrument_type: Mapped[str] = mapped_column(String(32))
    asset: Mapped[str] = mapped_column(String(80))
    direction: Mapped[str | None] = mapped_column(String(10))  # up | down
    currency: Mapped[str] = mapped_column(String(3))
    invested: Mapped[Decimal] = mapped_column(Money)
    returned: Mapped[Decimal | None] = mapped_column(Money)
    net_pnl: Mapped[Decimal | None] = mapped_column(Money)
    fees: Mapped[Decimal | None] = mapped_column(Money)
    opened_at: Mapped[datetime] = mapped_column(TS)
    closed_at: Mapped[datetime | None] = mapped_column(TS)
    status: Mapped[str] = mapped_column(String(8))
    is_otc: Mapped[bool | None] = mapped_column(Boolean)
    imported_at: Mapped[datetime] = mapped_column(TS, default=now)


class CashMovement(Base):
    __tablename__ = "cash_movements"
    __table_args__ = (
        CheckConstraint("kind in ('deposit','withdrawal')", name="ck_movement_kind"),
        CheckConstraint("amount > 0", name="ck_movement_amount"),
    )
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = owner()
    broker: Mapped[str] = broker()
    kind: Mapped[str] = mapped_column(String(10))
    amount: Mapped[Decimal] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3))
    occurred_at: Mapped[datetime] = mapped_column(TS)
    note: Mapped[str] = mapped_column(String(140), default="")


class BalanceSnapshot(Base):
    """Saldo medido na corretora: disponível + valor investido em posições abertas."""
    __tablename__ = "balance_snapshots"
    __table_args__ = (Index("ix_snapshots_user_at", "user_id", "taken_at"),)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = owner(index=False)
    broker: Mapped[str] = broker()
    taken_at: Mapped[datetime] = mapped_column(TS, default=now)
    total: Mapped[Decimal] = mapped_column(Money)
    available: Mapped[Decimal] = mapped_column(Money)


class RiskSettings(Base):
    __tablename__ = "risk_settings"
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    daily_profit_goal: Mapped[Decimal | None] = mapped_column(Money)
    daily_loss_limit: Mapped[Decimal | None] = mapped_column(Money)
    weekly_loss_limit: Mapped[Decimal | None] = mapped_column(Money)
    monthly_loss_limit: Mapped[Decimal | None] = mapped_column(Money)
    consecutive_losses_limit: Mapped[int | None] = mapped_column(Integer)
    exposure_limit: Mapped[Decimal | None] = mapped_column(Money)
    daily_trades_limit: Mapped[int | None] = mapped_column(Integer)
    # Moeda em que os valores foram definidos. Vazia = moeda da conta.
    currency: Mapped[str | None] = mapped_column(String(3))


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "dedupe_key", name="uq_notification_dedupe"),
        Index("ix_notifications_user_created", "user_id", "created_at"),
    )
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = owner(index=False)
    kind: Mapped[str] = mapped_column(String(24))
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(String(400), default="")
    dedupe_key: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(TS, default=now)
    read_at: Mapped[datetime | None] = mapped_column(TS)
