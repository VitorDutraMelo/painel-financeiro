"""Sincronização feita pelo servidor, com o painel aberto ou fechado.

Cada autorização tem a hora da próxima leitura. Na Cloudflare, o alarme do Durable Object chama
`run_due` (ver cloudflare/api/src/entry.py). Nenhuma transação fica aberta enquanto a corretora responde.
"""
import base64
import hashlib
import logging
import secrets
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import vault
from ..db import SessionLocal
from ..models import BrokerGrant, BrokerRequest, Connection, User, now
from ..security import digest, new_token
from ..services import report
from . import ADAPTERS, NAMES, contract, normalize
from .ingest import SyncIn, ingest, since

EVERY = timedelta(minutes=5)
MAX_DELAY = timedelta(hours=1)
REQUEST_TTL = timedelta(minutes=10)
BATCH = 200
log = logging.getLogger("painel")


def _no_alarm() -> None:
    """Fora da Cloudflare ninguém agenda sozinho."""


wake: Callable[[], None] = _no_alarm


class Revoked(Exception):
    """A pessoa desconectou ou autorizou de novo durante a leitura."""


# ---------- autorização ----------

def _owner(user_id: uuid.UUID, broker: str) -> str:
    return f"{user_id}:{broker}"


def start(db: Session, user: User, broker: str) -> str:
    """Endereço da página oficial da corretora, onde a pessoa entra e autoriza."""
    state, verifier = new_token(), secrets.token_urlsafe(64)
    db.execute(delete(BrokerRequest).where(BrokerRequest.expires_at < now()))
    db.execute(delete(BrokerRequest).where(
        BrokerRequest.user_id == user.id, BrokerRequest.broker == broker))
    db.add(BrokerRequest(
        state_hash=digest(state), user_id=user.id, broker=broker, expires_at=now() + REQUEST_TTL,
        secret=vault.seal(_owner(user.id, broker), {"verifier": verifier})))
    db.commit()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return ADAPTERS[broker].authorize_url(state, challenge)


def take_request(db: Session, user: User, broker: str, state: str) -> str | None:
    """Devolve o verificador uma única vez, e só para quem começou a autorização."""
    secret = db.scalar(delete(BrokerRequest).where(
        BrokerRequest.state_hash == digest(state), BrokerRequest.user_id == user.id,
        BrokerRequest.broker == broker, BrokerRequest.expires_at > now()).returning(BrokerRequest.secret))
    db.commit()
    return secret and vault.open_(_owner(user.id, broker), secret)["verifier"]


def grant(db: Session, user: User, broker: str, code: str, verifier: str) -> None:
    tokens = ADAPTERS[broker].exchange(code, verifier)
    db.execute(delete(BrokerGrant).where(BrokerGrant.user_id == user.id, BrokerGrant.broker == broker))
    row = BrokerGrant(user_id=user.id, broker=broker, next_sync_at=now(), failures=0)
    _store(row, tokens)
    db.add(row)
    conn = db.get_one(Connection, (user.id, broker))
    conn.status, conn.last_error, conn.last_heartbeat_at = "waiting", None, now()
    db.commit()


def _store(row: BrokerGrant, tokens: contract.Tokens) -> None:
    row.secret = vault.seal(_owner(row.user_id, row.broker),
                            {"access": tokens.access, "refresh": tokens.refresh})
    row.expires_at = now() + timedelta(seconds=tokens.expires_in)


# ---------- agenda ----------

def next_due(db: Session) -> datetime | None:
    return db.scalar(select(func.min(BrokerGrant.next_sync_at)))


def run_due(limit: int = 5) -> None:
    """Uma leitura por vez. O que sobrar fica para o próximo alarme."""
    with SessionLocal() as db:
        due = db.scalars(select(BrokerGrant.id).where(BrokerGrant.next_sync_at <= now())
                         .order_by(BrokerGrant.next_sync_at).limit(limit)).all()
    for grant_id in due:
        with SessionLocal() as db:
            sync_one(db, grant_id)


EVENTS = {contract.BrokerError: "broker_unavailable", contract.UnexpectedFormat: "unexpected_format",
          contract.NoRealAccount: "no_real_account", contract.SessionExpired: "session_expired",
          vault.Locked: "session_expired"}


def sync_one(db: Session, grant_id: uuid.UUID) -> None:
    row = db.get(BrokerGrant, grant_id)
    if row is None:
        return
    user_id, broker = row.user_id, row.broker
    try:
        _read(db, row)
        event = "ok"
    except Revoked:
        return
    except HTTPException as exc:
        event = "other_account" if exc.detail["code"] == "other_account" else "unexpected_format"
    except tuple(EVENTS) as exc:
        event = EVENTS[type(exc)]
    except ValueError:  # valor fora do que o painel aceita (pydantic)
        event = "unexpected_format"
    except Exception as exc:  # um erro nosso não pode parar a fila das outras pessoas
        log.error("Sincronização %s: %s", broker, type(exc).__name__)
        event = "broker_unavailable"
    db.rollback()
    row = db.get(BrokerGrant, grant_id, populate_existing=True)
    if row is None:
        return
    conn = db.get_one(Connection, (user_id, broker), populate_existing=True)
    report(db, db.get_one(User, user_id), conn, event,
           f"Abra Conexões e autorize a {NAMES[broker]} de novo." if event == "session_expired" else "")
    conn.pending_command = None
    if event == "session_expired":
        db.delete(row)  # o token não serve mais para nada
    else:
        row.failures = 0 if event == "ok" else row.failures + 1
        row.next_sync_at = now() + min(EVERY * 2 ** min(row.failures, 6), MAX_DELAY)
    db.commit()


def _read(db: Session, row: BrokerGrant) -> None:
    """Lê a conta real e o histórico novo, com a transação fechada durante a espera."""
    adapter, grant_id, user_id = ADAPTERS[row.broker], row.id, row.user_id
    if not adapter.available():
        raise contract.BrokerError("credencial ausente")
    tokens = vault.open_(_owner(user_id, row.broker), row.secret)
    limit = since(db.get_one(Connection, (user_id, row.broker)))
    fresh = row.expires_at - now() > timedelta(minutes=2)
    db.commit()

    def renew() -> str:
        if not tokens["refresh"]:
            raise contract.SessionExpired
        new = adapter.renew(tokens["refresh"])
        current = db.get(BrokerGrant, grant_id, populate_existing=True)
        if current is None:
            raise Revoked
        _store(current, new)  # grava já: a corretora pode aceitar cada renovação uma vez só
        db.commit()
        return new.access

    session = None
    if fresh:
        try:
            session = adapter.connect(tokens["access"])
        except contract.SessionExpired:
            pass  # pode ter sido revogado antes do prazo: a renovação decide
    session = session or adapter.connect(renew())
    try:
        def save(data: dict) -> None:
            if db.get(BrokerGrant, grant_id, populate_existing=True) is None:
                raise Revoked
            ingest(db, db.get_one(User, user_id), adapter.key, SyncIn.model_validate(data))
        read_account(session, limit, save)
    finally:
        session.close()


def read_account(session: contract.Session, limit: datetime | None, save: Callable[[dict], None]) -> None:
    """Uma leitura completa. Na dúvida sobre um registro, ele é recusado e contado."""
    started, batch, rejected, answered, skipped = now(), [], 0, 0, set()
    acc = session.real_account()
    balance_id = str(acc["id"])
    account = {"balance_type": contract.REAL, "balance_id": balance_id, "currency": acc["currency"],
               "available": str(acc["amount"])}
    names = session.asset_names()

    def flush(**final) -> None:
        save({"account": account, "started_at": started, "trades": batch[:], **final})
        batch.clear()

    def mine(p: dict) -> bool:
        """Outras contas da mesma pessoa (demonstrativa, torneio) são ignoradas."""
        return str(p.get("user_balance_id", balance_id)) == balance_id

    for instrument in session.instruments:
        seen = bad = 0
        try:
            for page in session.history(int(balance_id), instrument):
                newest = None
                for p in filter(mine, page):
                    seen += 1
                    try:
                        trade = normalize.position(p, instrument, balance_id, names, is_open=False)
                    except normalize.Rejected:
                        bad += 1
                        continue
                    closed = datetime.fromisoformat(trade["closed_at"])
                    newest = max(newest or closed, closed)
                    if not limit or closed >= limit:
                        batch.append(trade)
                    if len(batch) >= BATCH:
                        flush()
                if limit and newest and newest < limit:
                    break  # a página inteira é mais antiga que a última sincronização
            answered += 1
        except contract.RequestRefused:
            skipped.add(instrument)
            continue
        if seen and bad == seen:
            raise contract.UnexpectedFormat(instrument)  # nada reconhecido: o formato mudou
        rejected += bad
    if not answered:
        raise contract.UnexpectedFormat("histórico")

    open_ids: list | None = []
    try:
        for instrument in (i for i in session.instruments if i not in skipped):
            for p in filter(mine, session.open_positions(int(balance_id), instrument)):
                trade = normalize.position(p, instrument, balance_id, names, is_open=True)
                batch.append(trade)
                open_ids.append([trade["instrument_type"], trade["external_id"]])
                if len(batch) >= BATCH:
                    flush()
    except (contract.RequestRefused, contract.UnexpectedFormat, normalize.Rejected):
        open_ids = None  # o painel mostra "não informado" em vez de zero
    # Relê o saldo no fim, para ficar coerente com as operações recém-lidas.
    account["available"] = str(session.real_account()["amount"])
    flush(final=True, open_ids=open_ids, rejected=rejected)
