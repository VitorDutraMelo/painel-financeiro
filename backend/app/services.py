"""Regras que combinam banco + cálculos: consultas, sincronização, risco e notificações."""
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import BigInteger, and_, cast, delete, func, literal_column, or_, select, type_coerce
from sqlalchemy.orm import Session

from . import finance as f
from .db import insert, max_params
from .memo import memo
from .models import BalanceSnapshot, CashMovement, Connection, Notification, RiskSettings, Trade, User, now

OFFLINE_AFTER = timedelta(minutes=3)
# Escrito no próprio SQL: só assim o SQLite usa o índice parcial das operações abertas.
IS_OPEN = Trade.status == literal_column("'open'")

NOTIFICATION_KINDS = {
    "connected": "Conexão realizada",
    "connection_lost": "Conexão perdida",
    "sync_done": "Sincronização concluída",
    "sync_error": "Erros de sincronização",
    "session_expired": "Sessão da corretora expirada",
    "limit_reached": "Limites atingidos",
    "goal_reached": "Metas atingidas",
}


def tz_of(user: User) -> ZoneInfo:
    return ZoneInfo(user.timezone)


def today_of(user: User) -> date:
    return now().astimezone(tz_of(user)).date()


def brl(value: Decimal, currency: str | None) -> str:
    text = f"{value:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{currency or ''} {text}".strip()


# ---------- notificações ----------

def notify(db: Session, user: User, kind: str, title: str, body: str = "",
           dedupe: str | None = None) -> None:
    if not user.notification_prefs.get(kind, True):
        return
    db.execute(insert(db, Notification).values(
        id=uuid.uuid4(), user_id=user.id, kind=kind, title=title, body=body, created_at=now(),
        dedupe_key=dedupe or uuid.uuid4().hex).on_conflict_do_nothing())


def refresh_status(db: Session, user: User, conn: Connection) -> Connection:
    """Conector sem sinal há mais de 3 minutos → conexão perdida."""
    if conn.status in ("connected", "waiting") and (
            not conn.last_heartbeat_at or now() - conn.last_heartbeat_at > OFFLINE_AFTER):
        if conn.status == "connected":
            notify(db, user, "connection_lost", "Conexão perdida",
                   "O conector parou de enviar sinais. Verifique se ele está aberto no seu computador.",
                   f"lost:{conn.last_heartbeat_at}")
        conn.status = "offline"
        db.commit()
    return conn


# ---------- consultas ----------

def closed_trades(db: Session, user: User, start: date | None, end: date | None) -> list[f.T]:
    tz = tz_of(user)
    q = select(Trade.closed_at, Trade.opened_at, Trade.net_pnl, Trade.invested, Trade.asset,
               Trade.instrument_type, Trade.is_otc
               ).where(Trade.user_id == user.id, Trade.status == "closed")
    if start:
        q = q.where(Trade.closed_at >= f.day_start(start, tz))
    if end:
        q = q.where(Trade.closed_at < f.day_start(end + timedelta(days=1), tz))
    return [f.T(c.astimezone(tz), o.astimezone(tz), n, i, a, k, otc)
            for c, o, n, i, a, k, otc in db.execute(q.order_by(Trade.closed_at, Trade.id))]


def open_summary(db: Session, user: User) -> tuple[int, Decimal]:
    count, invested = db.execute(select(func.count(), func.coalesce(func.sum(Trade.invested), 0)).where(
        Trade.user_id == user.id, IS_OPEN)).one()
    return count, Decimal(invested)


@dataclass
class Bank:
    series: dict[date, tuple[Decimal, bool]]
    flows_by_day: dict[date, tuple[Decimal, Decimal]]  # (depósitos, retiradas)

    def before(self, day: date | None) -> Decimal | None:
        """Banca no fim do dia anterior a `day` (ou no início do histórico)."""
        if not self.series:
            return None
        first = min(self.series)
        key = first if day is None or day <= first else day - timedelta(days=1)
        point = self.series.get(key)
        return point[0] if point else None

    def flows(self, start: date | None, end: date | None) -> tuple[Decimal, Decimal]:
        picked = [v for d, v in self.flows_by_day.items()
                  if (not start or d >= start) and (not end or d <= end)]
        return sum((v[0] for v in picked), f.ZERO), sum((v[1] for v in picked), f.ZERO)


def data_version(db: Session, user: User) -> int:
    return db.get_one(Connection, user.id).data_version


def trade_count(db: Session, user: User) -> int:
    return memo((user.id, data_version(db, user), "count"), lambda: db.scalar(
        select(func.count()).select_from(Trade).where(Trade.user_id == user.id)))


def quarter_of(db: Session, column):
    """Número do intervalo de 15 minutos (UTC). Todo fuso horário começa o dia em um deles."""
    if db.get_bind().dialect.name == "sqlite":
        return type_coerce(column, BigInteger) // literal_column("900000000")
    return cast(func.floor(func.extract("epoch", column) / 900), BigInteger)


def bank(db: Session, user: User) -> Bank:
    today = today_of(user)
    return memo((user.id, data_version(db, user), "bank", user.timezone, today),
                lambda: _bank(db, user, today))


def _bank(db: Session, user: User, today: date) -> Bank:
    tz = tz_of(user)

    def day_of(quarter: int) -> date:
        return datetime.fromtimestamp(quarter * 900, UTC).astimezone(tz).date()

    flows: dict[date, tuple[Decimal, Decimal]] = defaultdict(lambda: (f.ZERO, f.ZERO))
    for kind, amount, at in db.execute(select(
            CashMovement.kind, CashMovement.amount, CashMovement.occurred_at
    ).where(CashMovement.user_id == user.id)):
        d = at.astimezone(tz).date()
        dep, wd = flows[d]
        flows[d] = (dep + amount, wd) if kind == "deposit" else (dep, wd + amount)
    quarter = quarter_of(db, BalanceSnapshot.taken_at)
    ranked = select(BalanceSnapshot.taken_at, BalanceSnapshot.total, func.row_number().over(
        partition_by=quarter, order_by=BalanceSnapshot.taken_at.desc()).label("n")
    ).where(BalanceSnapshot.user_id == user.id).subquery()
    # Em ordem crescente, o último saldo medido em cada dia prevalece.
    measured = {at.astimezone(tz).date(): total for at, total in db.execute(
        select(ranked.c.taken_at, ranked.c.total).where(ranked.c.n == 1).order_by(ranked.c.taken_at))}
    if not measured:
        return Bank({}, dict(flows))
    quarter = quarter_of(db, Trade.closed_at).label("quarter")
    pnl: dict[date, Decimal] = defaultdict(lambda: f.ZERO)
    for q, total in db.execute(select(quarter, func.sum(Trade.net_pnl)).where(
            Trade.user_id == user.id, Trade.status == "closed").group_by(quarter)):
        pnl[day_of(q)] += total
    first = min([*pnl, *flows, *measured]) - timedelta(days=1)
    last = max(today, *measured)
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    net_flows = {d: dep - wd for d, (dep, wd) in flows.items()}
    return Bank(f.bank_series(days, pnl, net_flows, measured), dict(flows))


def unexplained_difference(db: Session, user: User) -> Decimal | None:
    return memo((user.id, data_version(db, user), "diff"), lambda: _unexplained(db, user))


def _unexplained(db: Session, user: User) -> Decimal | None:
    """Variação medida do saldo que operações e movimentações registradas não explicam.

    Costuma indicar um depósito ou retirada que o usuário ainda não registrou.
    """
    def edge(order):
        return db.scalar(select(BalanceSnapshot).where(
            BalanceSnapshot.user_id == user.id).order_by(order).limit(1))
    a, b = edge(BalanceSnapshot.taken_at), edge(BalanceSnapshot.taken_at.desc())
    if not a or a.id == b.id:
        return None
    window = lambda col: (col > a.taken_at, col <= b.taken_at)  # noqa: E731
    pnl = db.scalar(select(func.coalesce(func.sum(Trade.net_pnl), 0)).where(
        Trade.user_id == user.id, Trade.status == "closed", *window(Trade.closed_at)))
    moves = f.ZERO
    for kind, amount in db.execute(select(CashMovement.kind, CashMovement.amount).where(
            CashMovement.user_id == user.id, *window(CashMovement.occurred_at))):
        moves += amount if kind == "deposit" else -amount
    return b.total - a.total - pnl - moves


# ---------- risco (somente informativo) ----------

def risk_status(db: Session, user: User) -> list[dict]:
    r = db.get_one(RiskSettings, user.id)
    today = today_of(user)
    week, month = f.week_start(today), f.month_bounds(today)[0]
    trades = closed_trades(db, user, min(week, month), today)
    net = lambda since: sum((t.net for t in trades if t.closed_at.date() >= since), f.ZERO)  # noqa: E731
    today_net, (_, exposure) = net(today), open_summary(db, user)
    midnight = f.day_start(today, tz_of(user))
    # Quem abriu hoje encerrou hoje ou segue aberta: as duas consultas usam índice.
    opened_today = sum(db.scalar(select(func.count()).select_from(Trade).where(
        Trade.user_id == user.id, Trade.opened_at >= midnight, extra))
        for extra in (Trade.closed_at >= midnight, and_(IS_OPEN, Trade.closed_at.is_(None))))
    recent = db.scalars(select(Trade.net_pnl).where(
        Trade.user_id == user.id, Trade.status == "closed")
        .order_by(Trade.closed_at.desc(), Trade.id.desc()).limit(500)).all()
    running = f.streaks(reversed(recent))[2]
    loss = lambda v: max(-v, f.ZERO)  # noqa: E731
    items = [
        ("daily_profit_goal", "goal", max(today_net, f.ZERO), f"{today}"),
        ("daily_loss_limit", "limit", loss(today_net), f"{today}"),
        ("weekly_loss_limit", "limit", loss(net(week)), f"{week}"),
        ("monthly_loss_limit", "limit", loss(net(month)), f"{month}"),
        ("consecutive_losses_limit", "limit", running, f"{today}"),
        ("exposure_limit", "limit", exposure, f"{today}"),
        ("daily_trades_limit", "limit", opened_today, f"{today}"),
    ]
    out = []
    for key, kind, current, window in items:
        target = getattr(r, key)
        out.append({"key": key, "kind": kind, "window": window,
                    "current": float(current), "target": None if target is None else float(target),
                    "pct": None if not target else round(float(current) / float(target) * 100, 1),
                    "reached": bool(target and current >= target)})
    return out


RISK_LABELS = {
    "daily_profit_goal": "Meta diária de lucro", "daily_loss_limit": "Limite diário de perdas",
    "weekly_loss_limit": "Limite semanal de perdas", "monthly_loss_limit": "Limite mensal de perdas",
    "consecutive_losses_limit": "Limite de perdas consecutivas",
    "exposure_limit": "Limite de exposição", "daily_trades_limit": "Limite de operações diárias",
}


def evaluate_risk(db: Session, user: User, currency: str | None) -> None:
    for item in risk_status(db, user):
        if not item["reached"]:
            continue
        label, goal = RISK_LABELS[item["key"]], item["kind"] == "goal"
        if item["key"] in ("consecutive_losses_limit", "daily_trades_limit"):
            values = f"{item['current']:.0f} de {item['target']:.0f}"
        else:
            values = (f"{brl(Decimal(str(item['current'])), currency)} de "
                      f"{brl(Decimal(str(item['target'])), currency)}")
        notify(db, user, "goal_reached" if goal else "limit_reached",
               f"{label} {'atingida' if goal else 'atingido'}",
               f"{values}. Aviso informativo: nenhuma ação foi feita na IQ Option.",
               f"{item['key']}:{item['window']}:{item['target']}")


# ---------- sincronização ----------

def upsert_trades(db: Session, user_id: uuid.UUID, balance_id: str, currency: str,
                  rows: list[dict]) -> tuple[int, int]:
    """Insere ou atualiza sem duplicar. Retorna (novas, novas + alteradas)."""
    if not rows:
        return 0, 0
    # Um mesmo comando não pode tocar a mesma linha duas vezes; a versão encerrada prevalece.
    unique: dict[tuple, dict] = {}
    for r in rows:
        key = (r["instrument_type"], r["external_id"])
        if key not in unique or unique[key]["status"] == "open":
            unique[key] = r
    values = [{"id": uuid.uuid4(), "user_id": user_id, "balance_id": balance_id,
               "currency": currency, "imported_at": now(), **r} for r in unique.values()]
    room = max_params(db) - 10  # folga para os parâmetros fora dos valores
    ids: dict[str, list[str]] = defaultdict(list)
    for kind, external_id in unique:
        ids[kind].append(external_id)
    known = sum(db.scalar(select(func.count()).select_from(Trade).where(
        Trade.user_id == user_id, Trade.balance_id == balance_id, Trade.instrument_type == kind,
        Trade.external_id.in_(some))) for kind, every in ids.items() for some in chunks(every, room))
    fields = ("asset", "direction", "invested", "returned", "net_pnl", "fees", "opened_at",
              "closed_at", "status", "is_otc")
    changed = 0
    for some in chunks(values, room // len(values[0])):
        stmt = insert(db, Trade).values(some)
        changed += len(db.scalars(stmt.on_conflict_do_update(
            index_elements=["user_id", "balance_id", "instrument_type", "external_id"],
            set_={k: stmt.excluded[k] for k in fields},
            # Uma operação encerrada nunca volta a aberta, e linha igual não é regravada.
            where=and_(or_(Trade.status == "open", stmt.excluded.status == "closed"),
                       or_(*(getattr(Trade, k).is_distinct_from(stmt.excluded[k]) for k in fields)))
        ).returning(Trade.id)).all())
    return len(unique) - known, changed


def chunks(items: list, size: int):
    for i in range(0, len(items), size):
        yield items[i:i + size]


def finish_sync(db: Session, user: User, conn: Connection, open_ids: set[tuple[str, str]] | None,
                started_at: datetime, rejected: int) -> bool:
    """Conclui a sincronização. Retorna se operações ou saldos mudaram."""
    changed = False
    if open_ids is not None:
        for row in db.scalars(select(Trade).where(Trade.user_id == user.id, IS_OPEN)):
            if (row.instrument_type, row.external_id) not in open_ids:
                db.delete(row)  # encerrou: o registro definitivo vem do histórico
                changed = True
    db.flush()
    conn.open_positions_known = open_ids is not None
    conn.rejected_count = rejected
    conn.last_sync_at = now()
    conn.synced_until = started_at
    _, invested = open_summary(db, user)
    total = conn.available + invested
    last = db.scalar(select(BalanceSnapshot).where(BalanceSnapshot.user_id == user.id)
                     .order_by(BalanceSnapshot.taken_at.desc()).limit(1))
    tz = tz_of(user)
    if (not last or last.total != total or last.available != conn.available
            or last.taken_at.astimezone(tz).date() != today_of(user)):
        db.add(BalanceSnapshot(user_id=user.id, total=total, available=conn.available))
        changed = True
    return changed


def wipe_broker_data(db: Session, user_id: uuid.UUID) -> None:
    for model in (Trade, BalanceSnapshot, CashMovement):
        db.execute(delete(model).where(model.user_id == user_id))
