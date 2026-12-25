"""Conexões com as corretoras: autorização oficial pela web e protocolo do conector local.

O servidor nunca recebe e-mail ou senha da corretora. Pela web, a pessoa autoriza na página da
própria corretora. Pelo conector (só IQ Option), chegam dados já lidos no computador dela.
"""
import io
import secrets
import zipfile
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from .. import legal, vault
from ..brokers import ADAPTERS, NAMES, Key, contract, sync as web
from ..brokers.ingest import SyncIn, ingest, since
from ..config import get_settings
from ..models import BrokerGrant, BrokerRequest, Connection, Device, PairingCode, User, now
from ..security import (
    CurrentAuth,
    CurrentDevice,
    Db,
    client_ip,
    digest,
    fail,
    new_token,
    rate_limit,
    require_user,
)
from ..services import (
    OFFLINE_AFTER,
    connections,
    grant_of,
    refresh_status,
    report,
    trade_count,
    unexplained_difference,
    wipe_broker_data,
)

router = APIRouter(prefix="/api", tags=["conexão"])
TERMS = [Depends(legal.require_terms)]
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


# ---------- lado do usuário ----------

def _state(db, user: User, conn: Connection) -> dict:
    device = conn.broker == "iqoption" and db.scalar(select(Device).where(Device.user_id == user.id)) or None
    diff = unexplained_difference(db, user, conn) if conn.currency else None
    return {
        "broker": conn.broker, "name": NAMES[conn.broker],
        # Como os dados chegam hoje, e quais caminhos existem para esta corretora.
        "mode": "web" if grant_of(db, conn) else "connector" if device else None,
        "web_available": ADAPTERS[conn.broker].available(),
        "connector_available": conn.broker == "iqoption",
        "status": conn.status, "account": f"•••{conn.balance_id[-4:]}" if conn.balance_id else None,
        "currency": conn.currency,
        "available": None if conn.available is None else float(conn.available),
        "last_sync_at": conn.last_sync_at, "last_heartbeat_at": conn.last_heartbeat_at,
        "last_error": conn.last_error, "pending_command": conn.pending_command,
        "rejected_count": conn.rejected_count, "open_positions_known": conn.open_positions_known,
        "trades_imported": trade_count(db, conn),
        "unexplained": float(diff) if diff is not None and abs(diff) >= Decimal("0.01") else None,
        "device": device and {"name": device.name, "created_at": device.created_at},
    }


@router.get("/connections", dependencies=TERMS)
def list_connections(auth: CurrentAuth, db: Db):
    return [_state(db, auth.user, c) for c in connections(db, auth.user)]


@router.get("/connections/{broker}", dependencies=TERMS)
def get_connection(broker: Key, auth: CurrentAuth, db: Db):
    conn = db.get_one(Connection, (auth.user.id, broker))
    return _state(db, auth.user, refresh_status(db, auth.user, conn))


@router.post("/connections/{broker}/authorize", dependencies=TERMS)
def authorize(broker: Key, auth: CurrentAuth, db: Db):
    """Começa a conexão pela web. A pessoa segue para a página oficial da corretora."""
    legal.require(db, auth.user, "risk", "Leia e aceite o aviso de risco antes de conectar a corretora.")
    if not ADAPTERS[broker].available():
        raise fail(409, "web_unavailable", f"A conexão pela web com a {NAMES[broker]} ainda não está ativa.")
    rate_limit(db, "authorize", str(auth.user.id), 10, 15)
    return {"url": web.start(db, auth.user, broker)}


@router.get("/connections/{broker}/callback", include_in_schema=False)
def callback(broker: Key, request: Request, db: Db, state: Annotated[str, Query(max_length=200)] = "",
             code: Annotated[str, Query(max_length=4000)] = ""):
    """Volta da página da corretora. Vale uma vez, só para quem começou, e some do endereço."""
    def back(result: str) -> RedirectResponse:
        return RedirectResponse(f"/conexao?corretora={broker}&resultado={result}", 303)

    try:
        auth = require_user(request, db)
        legal.require_terms(auth, db)
    except HTTPException:
        return back("sessao")
    try:
        verifier = web.take_request(db, auth.user, broker, state)
        if not verifier:
            return back("expirado")
        if not code:
            return back("recusado")
        web.grant(db, auth.user, broker, code, verifier)
    except (contract.SessionExpired, vault.Locked):
        return back("expirado")
    except (contract.BrokerError, contract.UnexpectedFormat):
        return back("indisponivel")
    web.wake()
    return back("ok")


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


@router.post("/connections/{broker}/command", dependencies=TERMS, status_code=202)
def command(broker: Key, data: CommandIn, auth: CurrentAuth, db: Db):
    rate_limit(db, "command", str(auth.user.id), 20, 5)
    conn = refresh_status(db, auth.user, db.get_one(Connection, (auth.user.id, broker)))
    if grant := grant_of(db, conn):
        grant.next_sync_at, conn.pending_command = now(), data.command
        db.commit()
        web.wake()
        return {"message": "Sincronização pedida."}
    if broker != "iqoption" or not db.scalar(select(Device.id).where(Device.user_id == auth.user.id)):
        raise fail(409, "no_device", "Esta corretora não está conectada.")
    if not conn.last_heartbeat_at or now() - conn.last_heartbeat_at > OFFLINE_AFTER:
        raise fail(409, "connector_offline", "O conector não está aberto no seu computador. "
                   "Abra-o para sincronizar.")
    conn.pending_command = data.command
    db.commit()
    return {"message": "Pedido enviado ao conector."}


@router.delete("/connections/{broker}", status_code=204)
def disconnect(broker: Key, auth: CurrentAuth, db: Db, erase: bool = False):
    """Encerra o acesso a uma corretora, sem tocar na outra. Com `erase`, apaga também os dados dela."""
    for model in (BrokerGrant, BrokerRequest):
        db.execute(delete(model).where(model.user_id == auth.user.id, model.broker == broker))
    if broker == "iqoption":
        for model in (Device, PairingCode):
            db.execute(delete(model).where(model.user_id == auth.user.id))
    conn = db.get_one(Connection, (auth.user.id, broker))
    conn.status, conn.pending_command, conn.last_error = "disconnected", None, None
    conn.last_heartbeat_at = None
    if erase:
        wipe_broker_data(db, conn)
    db.commit()


def connector_files() -> dict[str, bytes]:
    root = Path(get_settings().connector_dir).resolve()
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*"))
            if p.is_file() and "tests" not in p.parts
            and p.suffix in (".py", ".txt", ".bat", ".sh", ".md", ".ico")}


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
    conn = db.get_one(Connection, (user_id, "iqoption"))
    if not grant_of(db, conn):
        conn.status, conn.last_heartbeat_at, conn.last_error = "waiting", now(), None
    db.commit()
    return {"token": token}


class HeartbeatIn(BaseModel):
    event: Literal["ok", "waiting_login", "stopped", "session_expired", "broker_unavailable",
                   "unexpected_format", "no_real_account"]


@router.post("/agent/heartbeat")
def heartbeat(data: HeartbeatIn, device: CurrentDevice, db: Db):
    user, conn = db.get_one(User, device.user_id), db.get_one(Connection, (device.user_id, "iqoption"))
    if grant_of(db, conn):  # a conexão pela web já cuida desta conta
        return {"command": None, "since": since(conn)}
    if data.event in ("waiting_login", "stopped"):
        conn.status, conn.last_heartbeat_at = "waiting" if data.event == "waiting_login" else "offline", now()
    else:
        report(db, user, conn, data.event)
    pending, conn.pending_command = conn.pending_command, None
    db.commit()
    return {"command": pending, "since": since(conn)}


@router.post("/agent/sync")
def sync(data: SyncIn, device: CurrentDevice, db: Db):
    return {"new": ingest(db, db.get_one(User, device.user_id), "iqoption", data)}
