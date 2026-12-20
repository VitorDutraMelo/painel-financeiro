"""Vínculo com a IQ Option e protocolo do conector local.

O servidor nunca recebe e-mail ou senha da corretora: só dados já lidos pelo conector,
autenticado por um token de dispositivo revogável.
"""
import io
import secrets
import zipfile
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import delete, select

from .. import legal
from ..config import get_settings
from ..models import Connection, Device, PairingCode, User, now
from ..security import CurrentAuth, CurrentDevice, Db, client_ip, digest, fail, new_token, rate_limit
from ..services import (
    OFFLINE_AFTER,
    evaluate_risk,
    finish_sync,
    notify,
    refresh_status,
    trade_count,
    unexplained_difference,
    upsert_trades,
    wipe_broker_data,
)

router = APIRouter(prefix="/api", tags=["conexão"])
TERMS = [Depends(legal.require_terms)]
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"

Amount = Annotated[Decimal, Field(ge=0, lt=Decimal("1e12"), allow_inf_nan=False)]
Signed = Annotated[Decimal, Field(gt=Decimal("-1e12"), lt=Decimal("1e12"), allow_inf_nan=False)]


def _plausible(v: datetime) -> datetime:
    if v > datetime.now(UTC) + timedelta(hours=1) or v.year < 2010:
        raise ValueError("data fora do intervalo aceito")
    return v


Moment = Annotated[AwareDatetime, AfterValidator(_plausible)]


# ---------- lado do usuário ----------

@router.get("/connection", dependencies=TERMS)
def get_connection(auth: CurrentAuth, db: Db):
    conn = refresh_status(db, auth.user, db.get_one(Connection, auth.user.id))
    device = db.scalar(select(Device).where(Device.user_id == auth.user.id))
    diff = unexplained_difference(db, auth.user)
    return {
        "status": conn.status, "account": f"•••{conn.balance_id[-4:]}" if conn.balance_id else None,
        "currency": conn.currency,
        "available": None if conn.available is None else float(conn.available),
        "last_sync_at": conn.last_sync_at, "last_heartbeat_at": conn.last_heartbeat_at,
        "last_error": conn.last_error, "pending_command": conn.pending_command,
        "rejected_count": conn.rejected_count, "open_positions_known": conn.open_positions_known,
        "trades_imported": trade_count(db, auth.user),
        "unexplained": float(diff) if diff is not None and abs(diff) >= Decimal("0.01") else None,
        "device": device and {"name": device.name, "created_at": device.created_at},
    }


@router.post("/connection/pairing-code", dependencies=TERMS)
def pairing_code(auth: CurrentAuth, db: Db):
    code, expires = _new_code(db, auth.user, 10, timedelta(minutes=10))
    return {"code": f"{code[:5]}-{code[5:]}", "expires_at": expires}


def _new_code(db, user: User, size: int, valid: timedelta) -> tuple[str, datetime]:
    """Só existe um código por pessoa, de uso único; criar outro invalida o anterior."""
    legal.require(db, user, "risk", "Leia e aceite o aviso de risco antes de vincular a corretora.")
    rate_limit(db, "pairing", str(user.id), 10, 15)
    code = "".join(secrets.choice(ALPHABET) for _ in range(size))
    db.execute(delete(PairingCode).where(PairingCode.user_id == user.id))
    expires = now() + valid
    db.add(PairingCode(user_id=user.id, code_hash=digest(code), expires_at=expires))
    db.commit()
    return code, expires


class CommandIn(BaseModel):
    command: Literal["sync", "reconnect"]


@router.post("/connection/command", dependencies=TERMS, status_code=202)
def command(data: CommandIn, auth: CurrentAuth, db: Db):
    rate_limit(db, "command", str(auth.user.id), 20, 5)
    conn = refresh_status(db, auth.user, db.get_one(Connection, auth.user.id))
    if not db.scalar(select(Device.id).where(Device.user_id == auth.user.id)):
        raise fail(409, "no_device", "Nenhum conector vinculado. Gere um código de pareamento.")
    if not conn.last_heartbeat_at or now() - conn.last_heartbeat_at > OFFLINE_AFTER:
        raise fail(409, "connector_offline", "O conector não está aberto no seu computador. "
                   "Abra-o para sincronizar.")
    conn.pending_command = data.command
    db.commit()
    return {"message": "Pedido enviado ao conector."}


@router.delete("/connection", status_code=204)
def disconnect(auth: CurrentAuth, db: Db, erase: bool = False):
    """Revoga o conector. Com `erase`, apaga também os dados importados."""
    db.execute(delete(Device).where(Device.user_id == auth.user.id))
    db.execute(delete(PairingCode).where(PairingCode.user_id == auth.user.id))
    conn = db.get_one(Connection, auth.user.id)
    conn.status, conn.pending_command, conn.last_error = "disconnected", None, None
    conn.last_heartbeat_at = None
    if erase:
        wipe_broker_data(db, auth.user.id)
        conn.balance_id = conn.currency = conn.available = None
        conn.last_sync_at = conn.synced_until = None
        conn.rejected_count, conn.open_positions_known = 0, False
        conn.data_version += 1
    db.commit()


def connector_files() -> dict[str, bytes]:
    root = Path(get_settings().connector_dir).resolve()
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*"))
            if p.is_file() and "tests" not in p.parts
            and p.suffix in (".py", ".txt", ".bat", ".sh", ".md")}


@router.get("/connector/download", dependencies=TERMS)
def download(auth: CurrentAuth, db: Db):
    """Cada arquivo sai com um código longo, que vincula o conector a esta conta ao abrir."""
    files = connector_files()
    if not files:
        raise fail(503, "unavailable", "O conector não está disponível nesta instalação.")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in files.items():
            z.writestr(f"conector-iqoption/{name}", content)
        z.writestr("conector-iqoption/servidor.txt", get_settings().app_url)
        z.writestr("conector-iqoption/vinculo.txt", _new_code(db, auth.user, 32, timedelta(hours=24))[0])
    return Response(buf.getvalue(), media_type="application/zip", headers={
        "Content-Disposition": 'attachment; filename="conector-iqoption.zip"'})


# ---------- lado do conector ----------

class PairIn(BaseModel):
    code: str = Field(min_length=10, max_length=40)
    device_name: str = Field(min_length=1, max_length=80)


@router.post("/agent/pair")
def pair(data: PairIn, request: Request, db: Db):
    rate_limit(db, "pair", client_ip(request), 10, 15)
    code = data.code.replace("-", "").strip().upper()
    user_id = db.scalar(delete(PairingCode).where(
        PairingCode.code_hash == digest(code), PairingCode.expires_at > now()
    ).returning(PairingCode.user_id))
    if not user_id:
        raise fail(400, "invalid_code", "Código inválido ou expirado. Gere outro no painel.")
    db.execute(delete(Device).where(Device.user_id == user_id))  # um conector por usuário
    token = new_token()
    db.add(Device(user_id=user_id, name=data.device_name, token_hash=digest(token)))
    conn = db.get_one(Connection, user_id)
    conn.status, conn.last_heartbeat_at, conn.last_error = "waiting", now(), None
    db.commit()
    return {"token": token}


EVENTS = {
    "session_expired": ("session_expired", "session_expired", "Sessão da IQ Option expirada",
                        "Abra o conector e entre de novo na corretora."),
    "broker_unavailable": ("broker_unavailable", "sync_error", "IQ Option indisponível",
                           "Não foi possível falar com a corretora. O conector tentará de novo."),
    "unexpected_format": ("error", "sync_error", "Formato de dados não reconhecido",
                          "A IQ Option enviou dados em um formato desconhecido. Por segurança, "
                          "nada foi importado desta vez."),
    "no_real_account": ("error", "sync_error", "Conta real não encontrada",
                        "Nenhuma conta real foi encontrada. Contas demonstrativas são ignoradas."),
}


class HeartbeatIn(BaseModel):
    event: Literal["ok", "waiting_login", "stopped", "session_expired", "broker_unavailable",
                   "unexpected_format", "no_real_account"]


@router.post("/agent/heartbeat")
def heartbeat(data: HeartbeatIn, device: CurrentDevice, db: Db):
    user, conn = db.get_one(User, device.user_id), db.get_one(Connection, device.user_id)
    conn.last_heartbeat_at = now()
    if data.event == "ok":
        if conn.status != "connected":
            notify(db, user, "connected", "Conexão realizada", "Sua conta real está conectada.")
        conn.status, conn.last_error = "connected", None
    elif data.event == "waiting_login":
        conn.status = "waiting"
    elif data.event == "stopped":
        conn.status = "offline"
    else:
        status, kind, title, body = EVENTS[data.event]
        if conn.last_error != data.event:
            notify(db, user, kind, title, body)
        conn.status, conn.last_error = status, data.event
    pending, conn.pending_command = conn.pending_command, None
    db.commit()
    # Sobreposição de 2 dias: recupera operações que encerraram fora de ordem.
    since = conn.synced_until - timedelta(days=2) if conn.synced_until else None
    return {"command": pending, "since": since}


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


@router.post("/agent/sync")
def sync(data: SyncIn, device: CurrentDevice, db: Db):
    acc = data.account
    if any(t.balance_id != acc.balance_id for t in data.trades):
        raise fail(422, "foreign_account", "Há operações que não pertencem à conta real vinculada.")
    user = db.get_one(User, device.user_id)
    # Trava a linha: dois lotes do mesmo usuário nunca se misturam.
    conn = db.scalar(select(Connection).where(Connection.user_id == user.id).with_for_update())
    if conn.balance_id and (conn.balance_id, conn.currency) != (acc.balance_id, acc.currency):
        raise fail(409, "other_account", "Este painel já tem dados de outra conta da IQ Option. "
                   "Desconecte apagando os dados para vincular uma conta diferente.")
    conn.balance_id, conn.currency, conn.available = acc.balance_id, acc.currency, acc.available
    first = conn.synced_until is None
    new, changed = upsert_trades(db, user.id, acc.balance_id, acc.currency,
                        [t.model_dump(exclude={"balance_id"}) for t in data.trades])
    conn.last_heartbeat_at = now()
    if data.final:
        ids = None if data.open_ids is None else set(data.open_ids)
        changed += finish_sync(db, user, conn, ids, data.started_at, data.rejected)
    if changed:
        conn.data_version += 1
    db.flush()
    if data.final:
        if first:
            notify(db, user, "sync_done", "Histórico importado",
                   f"{trade_count(db, user)} operações importadas.")
        if conn.risk_version != conn.data_version:
            evaluate_risk(db, user, acc.currency)
            conn.risk_version = conn.data_version
    db.commit()
    return {"new": new}
