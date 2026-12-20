"""Porta única de entrada dos dados da corretora, venham do conector ou da conexão pela web.

Aqui se garante, para qualquer corretora: só conta real, só a conta vinculada, sem duplicar.
"""
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Connection, User, now
from ..security import fail
from ..services import evaluate_risk, finish_sync, notify, trade_count, upsert_trades
from . import NAMES

Amount = Annotated[Decimal, Field(ge=0, lt=Decimal("1e12"), allow_inf_nan=False)]
Signed = Annotated[Decimal, Field(gt=Decimal("-1e12"), lt=Decimal("1e12"), allow_inf_nan=False)]


def _plausible(v: datetime) -> datetime:
    if v > datetime.now(UTC) + timedelta(hours=1) or v.year < 2010:
        raise ValueError("data fora do intervalo aceito")
    return v


Moment = Annotated[AwareDatetime, AfterValidator(_plausible)]


class AccountIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    balance_type: Literal[1]  # 1 = real; 4 = demonstrativa; 2 = torneio
    balance_id: str = Field(pattern=r"^\d{1,40}$")
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    available: Amount


class TradeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    balance_id: str
    external_id: str = Field(min_length=1, max_length=80)
    instrument_type: str = Field(pattern=r"^[a-z0-9-]{1,32}$")
    asset: str = Field(min_length=1, max_length=80)
    direction: Literal["up", "down"] | None = None
    invested: Amount
    returned: Signed | None = None
    net_pnl: Signed | None = None
    fees: Signed | None = None
    opened_at: Moment
    closed_at: Moment | None = None
    status: Literal["open", "closed"]
    is_otc: bool | None = None

    @model_validator(mode="after")
    def _complete(self):
        if self.status == "closed":
            if self.closed_at is None or self.net_pnl is None:
                raise ValueError("operação encerrada sem data ou resultado")
            if self.closed_at < self.opened_at:
                raise ValueError("encerramento anterior à abertura")
        elif self.net_pnl is not None or self.closed_at is not None:
            raise ValueError("operação aberta não pode ter resultado realizado")
        return self


class SyncIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account: AccountIn
    started_at: Moment
    trades: list[TradeIn] = Field(max_length=500)
    final: bool = False
    # Só no lote final: abertas no momento. None = a corretora não informou.
    open_ids: list[tuple[str, str]] | None = Field(default=None, max_length=2000)
    rejected: int = Field(default=0, ge=0, le=1_000_000)


def since(conn: Connection) -> datetime | None:
    """Sobreposição de 2 dias: recupera operações que encerraram fora de ordem."""
    return conn.synced_until - timedelta(days=2) if conn.synced_until else None


def ingest(db: Session, user: User, broker: str, data: SyncIn) -> int:
    """Grava um lote e devolve quantas operações são novas."""
    acc = data.account
    if any(t.balance_id != acc.balance_id for t in data.trades):
        raise fail(422, "foreign_account", "Há operações que não pertencem à conta real vinculada.")
    # Trava a linha: dois lotes da mesma conta nunca se misturam.
    conn = db.scalar(select(Connection).where(
        Connection.user_id == user.id, Connection.broker == broker).with_for_update())
    if conn.balance_id and (conn.balance_id, conn.currency) != (acc.balance_id, acc.currency):
        raise fail(409, "other_account", f"Este painel já tem dados de outra conta da {NAMES[broker]}. "
                   "Desconecte apagando os dados para vincular uma conta diferente.")
    conn.balance_id, conn.currency, conn.available = acc.balance_id, acc.currency, acc.available
    first = conn.synced_until is None
    new, changed = upsert_trades(db, conn, [t.model_dump(exclude={"balance_id"}) for t in data.trades])
    conn.last_heartbeat_at = now()
    if data.final:
        ids = None if data.open_ids is None else set(data.open_ids)
        changed += finish_sync(db, user, conn, ids, data.started_at, data.rejected)
    if changed:
        conn.data_version += 1
    db.commit()
    if data.final:
        if first:
            notify(db, user, "sync_done", f"Histórico importado: {NAMES[broker]}",
                   f"{trade_count(db, conn)} operações importadas.")
            db.commit()
        if conn.risk_version != conn.data_version and evaluate_risk(db, user):
            conn.risk_version = conn.data_version
            db.commit()
    return new
