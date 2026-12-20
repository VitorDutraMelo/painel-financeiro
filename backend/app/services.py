"""Regras que combinam banco + cálculos: consultas, sincronização, risco e notificações."""
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import BigInteger, and_, cast, delete, func, literal_column, or_, select, type_coerce
from sqlalchemy.orm import Session

from . import finance as f, fx
from .brokers import ADAPTERS, NAMES
from .db import insert, max_params
from .memo import memo
from .models import (
    BalanceSnapshot,
    BrokerGrant,
    CashMovement,
    Connection,
    Notification,
    RiskSettings,
    Trade,
    User,
    now,
)
from .security import fail

OFFLINE_AFTER = timedelta(minutes=3)  # o conector avisa a cada 30 segundos
WEB_OFFLINE_AFTER = timedelta(hours=2)  # o servidor tenta no máximo a cada hora (ver brokers/sync.py)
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


def grant_of(db: Session, conn: Connection) -> BrokerGrant | None:
    return db.scalar(select(BrokerGrant).where(
        BrokerGrant.user_id == conn.user_id, BrokerGrant.broker == conn.broker))


def refresh_status(db: Session, user: User, conn: Connection) -> Connection:
    """Sem sinal do conector (ou da sincronização do servidor) há tempo demais → conexão perdida."""
    if conn.status in ("connected", "waiting"):
        web = grant_of(db, conn) is not None
        limit = WEB_OFFLINE_AFTER if web else OFFLINE_AFTER
        if not conn.last_heartbeat_at or now() - conn.last_heartbeat_at > limit:
            if conn.status == "connected":
                notify(db, user, "connection_lost", f"Conexão perdida: {NAMES[conn.broker]}",
                       "A sincronização automática parou. Abra Conexões e sincronize de novo." if web else
                       "O conector parou de enviar sinais. Verifique se ele está aberto no seu computador.",
                       f"lost:{conn.broker}:{conn.last_heartbeat_at}")
            conn.status = "offline"
            db.commit()
    return conn


EVENTS = {
    "session_expired": ("session_expired", "session_expired", "Sessão da {} expirada",
                        "Abra o conector e entre de novo na corretora."),
    "broker_unavailable": ("broker_unavailable", "sync_error", "{} indisponível",
                           "Não foi possível falar com a corretora. Uma nova tentativa é automática."),
    "unexpected_format": ("error", "sync_error", "Formato de dados não reconhecido: {}",
                          "A corretora enviou dados em um formato desconhecido. Por segurança, "
                          "nada foi importado desta vez."),
    "no_real_account": ("error", "sync_error", "Conta real não encontrada: {}",
                        "Nenhuma conta real foi encontrada. Contas demonstrativas são ignoradas."),
    "other_account": ("error", "sync_error", "Conta diferente: {}",
                      "O painel já tem dados de outra conta desta corretora. Para trocar, desconecte "
                      "apagando os dados."),
}


def report(db: Session, user: User, conn: Connection, event: str, body: str = "") -> None:
    """Registra como a conexão está. Vale para o conector e para a sincronização do servidor."""
    conn.last_heartbeat_at = now()
    if event == "ok":
        if conn.status != "connected":
            notify(db, user, "connected", f"{NAMES[conn.broker]} conectada", "Sua conta real está conectada.")
        conn.status, conn.last_error = "connected", None
        return
    status, kind, title, text = EVENTS[event]
    if conn.last_error != event:
        notify(db, user, kind, title.format(NAMES[conn.broker]), body or text)
    conn.status, conn.last_error = status, event


# ---------- corretoras e moedas ----------

@dataclass(frozen=True)
class Scope:
    """Quais corretoras entram na conta e em que moeda o resultado sai.

    Valores de moedas diferentes nunca são somados sem conversão. Com uma moeda só, nada é convertido.
    """
    user: User
    broker: str  # vazio = todas
    conns: list[Connection]  # só as que já têm conta identificada
    every: list[Connection]
    currency: str | None
    rates: dict[str, Decimal]  # moeda → quanto vale em `currency`
    fx: list[dict]

    def of(self, model):
        mine = model.user_id == self.user.id
        return and_(mine, model.broker == self.broker) if self.broker else mine

    @property
    def blocked(self) -> bool:
        return any(c.currency not in self.rates for c in self.conns)

    def require(self) -> None:
        if self.blocked:
            raise fail(409, "fx_unavailable", "Suas contas usam moedas diferentes e a taxa de câmbio está "
                       "indisponível agora. Escolha uma corretora no filtro para ver os valores originais.")

    def sum(self, rows) -> Decimal:
        """Soma pares (moeda, valor) já convertidos."""
        return sum((self.rates[c] * v for c, v in rows), f.ZERO)


def connections(db: Session, user: User) -> list[Connection]:
    rows = {c.broker: c for c in db.scalars(select(Connection).where(Connection.user_id == user.id))}
    return [refresh_status(db, user, rows[k]) for k in ADAPTERS]


def make_scope(db: Session, user: User, broker: str = "", target: str | None = None) -> Scope:
    every = [c for c in connections(db, user) if broker in ("", c.broker)]
    used = [c for c in every if c.currency]
    found = list(dict.fromkeys(c.currency for c in used))
    if not found or found == [target] or (len(found) == 1 and not target):
        return Scope(user, broker, used, every, found[0] if found else None,
                     {c: Decimal(1) for c in found}, [])
    currency = target or (user.display_currency if user.display_currency else found[0])
    quotes = [fx.rate(c, currency) for c in found if c != currency]
    rates = {currency: Decimal(1)} | {q["from"]: Decimal(str(q["rate"])) for q in quotes if q}
    return Scope(user, broker, used, every, currency, rates, [q for q in quotes if q])


def single(user: User, conn: Connection) -> Scope:
    return Scope(user, conn.broker, [conn], [conn], conn.currency, {conn.currency: Decimal(1)}, [])


# ---------- consultas ----------

def closed_trades(db: Session, scope: Scope, start: date | None, end: date | None) -> list[f.T]:
    scope.require()
    tz = tz_of(scope.user)
    q = select(Trade.closed_at, Trade.opened_at, Trade.net_pnl, Trade.invested, Trade.asset,
               Trade.instrument_type, Trade.is_otc, Trade.broker, Trade.currency
               ).where(scope.of(Trade), Trade.status == "closed")
    if start:
        q = q.where(Trade.closed_at >= f.day_start(start, tz))
    if end:
        q = q.where(Trade.closed_at < f.day_start(end + timedelta(days=1), tz))
    rate = scope.rates
    return [f.T(c.astimezone(tz), o.astimezone(tz), n * rate[cur], i * rate[cur], a, k, otc, b)
            for c, o, n, i, a, k, otc, b, cur in db.execute(q.order_by(Trade.closed_at, Trade.id))]


def open_summary(db: Session, scope: Scope) -> tuple[int, Decimal]:
    rows = db.execute(select(Trade.currency, func.count(), func.sum(Trade.invested)).where(
        scope.of(Trade), IS_OPEN).group_by(Trade.currency)).all()
    return sum(n for _, n, _ in rows), scope.sum((c, Decimal(v)) for c, _, v in rows)


@dataclass
class Bank:
    """Banca de uma conta, na moeda dela."""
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


class Banks:
    """Banca das contas escolhidas, na moeda do resultado."""

    def __init__(self, parts: list[tuple[Bank, Decimal]]):
        self.parts = parts
        # Só os dias em que todas têm saldo conhecido: antes disso a soma estaria incompleta.
        days = set.intersection(*(set(b.series) for b, _ in parts)) if parts else set()
        self.series = {d: (sum((b.series[d][0] * r for b, r in parts), f.ZERO),
                           all(b.series[d][1] for b, _ in parts)) for d in sorted(days)}

    def before(self, day: date | None) -> Decimal | None:
        values = [(b.before(day), r) for b, r in self.parts]
        if not values or any(v is None for v, _ in values):
            return None
        return sum((v * r for v, r in values), f.ZERO)

    def flows(self, start: date | None, end: date | None) -> tuple[Decimal, Decimal]:
        both = [(b.flows(start, end), r) for b, r in self.parts]
        return sum((v[0] * r for v, r in both), f.ZERO), sum((v[1] * r for v, r in both), f.ZERO)


def trade_count(db: Session, conn: Connection) -> int:
    return memo((conn.user_id, conn.broker, conn.data_version, "count"), lambda: db.scalar(
        select(func.count()).select_from(Trade).where(
            Trade.user_id == conn.user_id, Trade.broker == conn.broker)))


def quarter_of(db: Session, column):
    """Número do intervalo de 15 minutos (UTC). Todo fuso horário começa o dia em um deles."""
    if db.get_bind().dialect.name == "sqlite":
        return type_coerce(column, BigInteger) // literal_column("900000000")
    return cast(func.floor(func.extract("epoch", column) / 900), BigInteger)


def bank(db: Session, scope: Scope) -> Banks:
    scope.require()
    user, today = scope.user, today_of(scope.user)
    return Banks([(memo((user.id, c.broker, c.data_version, "bank", user.timezone, today),
                        lambda c=c: _bank(db, single(user, c), today)), scope.rates[c.currency])
                  for c in scope.conns])


def _bank(db: Session, scope: Scope, today: date) -> Bank:
    tz = tz_of(scope.user)

    def day_of(quarter: int) -> date:
        return datetime.fromtimestamp(quarter * 900, UTC).astimezone(tz).date()

    flows: dict[date, tuple[Decimal, Decimal]] = defaultdict(lambda: (f.ZERO, f.ZERO))
    for kind, amount, at in db.execute(select(
            CashMovement.kind, CashMovement.amount, CashMovement.occurred_at
    ).where(scope.of(CashMovement))):
        d = at.astimezone(tz).date()
        dep, wd = flows[d]
        flows[d] = (dep + amount, wd) if kind == "deposit" else (dep, wd + amount)
    quarter = quarter_of(db, BalanceSnapshot.taken_at)
    ranked = select(BalanceSnapshot.taken_at, BalanceSnapshot.total, func.row_number().over(
        partition_by=quarter, order_by=BalanceSnapshot.taken_at.desc()).label("n")
    ).where(scope.of(BalanceSnapshot)).subquery()
    # Em ordem crescente, o último saldo medido em cada dia prevalece.
    measured = {at.astimezone(tz).date(): total for at, total in db.execute(
        select(ranked.c.taken_at, ranked.c.total).where(ranked.c.n == 1).order_by(ranked.c.taken_at))}
    if not measured:
        return Bank({}, dict(flows))
    quarter = quarter_of(db, Trade.closed_at).label("quarter")
    pnl: dict[date, Decimal] = defaultdict(lambda: f.ZERO)
    for q, total in db.execute(select(quarter, func.sum(Trade.net_pnl)).where(
            scope.of(Trade), Trade.status == "closed").group_by(quarter)):
        pnl[day_of(q)] += total
    first = min([*pnl, *flows, *measured]) - timedelta(days=1)
    last = max(today, *measured)
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    net_flows = {d: dep - wd for d, (dep, wd) in flows.items()}
    return Bank(f.bank_series(days, pnl, net_flows, measured), dict(flows))


def unexplained_difference(db: Session, user: User, conn: Connection) -> Decimal | None:
    return memo((user.id, conn.broker, conn.data_version, "diff"),
                lambda: _unexplained(db, single(user, conn)))


def _unexplained(db: Session, scope: Scope) -> Decimal | None:
    """Variação medida do saldo que operações e movimentações registradas não explicam.

    Costuma indicar um depósito ou retirada que o usuário ainda não registrou.
    """
    def edge(order):
        return db.scalar(select(BalanceSnapshot).where(
            scope.of(BalanceSnapshot)).order_by(order).limit(1))
    a, b = edge(BalanceSnapshot.taken_at), edge(BalanceSnapshot.taken_at.desc())
    if not a or a.id == b.id:
        return None
    window = lambda col: (col > a.taken_at, col <= b.taken_at)  # noqa: E731
    pnl = db.scalar(select(func.coalesce(func.sum(Trade.net_pnl), 0)).where(
        scope.of(Trade), Trade.status == "closed", *window(Trade.closed_at)))
    moves = f.ZERO
    for kind, amount in db.execute(select(CashMovement.kind, CashMovement.amount).where(
            scope.of(CashMovement), *window(CashMovement.occurred_at))):
        moves += amount if kind == "deposit" else -amount
    return b.total - a.total - pnl - moves


# ---------- risco (somente informativo) ----------

def risk_scope(db: Session, user: User) -> Scope:
    """Metas e limites valem para todas as corretoras juntas, na moeda em que foram definidos."""
    return make_scope(db, user, target=db.get_one(RiskSettings, user.id).currency)


def risk_status(db: Session, scope: Scope) -> list[dict]:
    user = scope.user
    r = db.get_one(RiskSettings, user.id)
    today = today_of(user)
    week, month = f.week_start(today), f.month_bounds(today)[0]
    trades = closed_trades(db, scope, min(week, month), today)
    net = lambda since: sum((t.net for t in trades if t.closed_at.date() >= since), f.ZERO)  # noqa: E731
    today_net, (_, exposure) = net(today), open_summary(db, scope)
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


def evaluate_risk(db: Session, user: User) -> bool:
    """Falso quando falta a taxa de câmbio para comparar: a próxima sincronização avalia de novo."""
    scope = risk_scope(db, user)
    if scope.blocked:
        return False
    currency = scope.currency
    for item in risk_status(db, scope):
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
               f"{values}. Aviso informativo: nenhuma ação foi feita na corretora.",
               f"{item['key']}:{item['window']}:{item['target']}")
    return True


# ---------- sincronização ----------

def upsert_trades(db: Session, conn: Connection, rows: list[dict]) -> tuple[int, int]:
    """Insere ou atualiza sem duplicar. Retorna (novas, novas + alteradas)."""
    if not rows:
        return 0, 0
    # Um mesmo comando não pode tocar a mesma linha duas vezes; a versão encerrada prevalece.
    unique: dict[tuple, dict] = {}
    for r in rows:
        key = (r["instrument_type"], r["external_id"])
        if key not in unique or unique[key]["status"] == "open":
            unique[key] = r
    values = [{"id": uuid.uuid4(), "user_id": conn.user_id, "broker": conn.broker,
               "balance_id": conn.balance_id, "currency": conn.currency, "imported_at": now(), **r}
              for r in unique.values()]
    room = max_params(db) - 10  # folga para os parâmetros fora dos valores
    ids: dict[str, list[str]] = defaultdict(list)
    for kind, external_id in unique:
        ids[kind].append(external_id)
    known = sum(db.scalar(select(func.count()).select_from(Trade).where(
        Trade.user_id == conn.user_id, Trade.broker == conn.broker, Trade.balance_id == conn.balance_id,
        Trade.instrument_type == kind, Trade.external_id.in_(some)))
        for kind, every in ids.items() for some in chunks(every, room))
    fields = ("asset", "direction", "invested", "returned", "net_pnl", "fees", "opened_at",
              "closed_at", "status", "is_otc")
    changed = 0
    for some in chunks(values, room // len(values[0])):
        stmt = insert(db, Trade).values(some)
        changed += len(db.scalars(stmt.on_conflict_do_update(
            index_elements=["user_id", "broker", "balance_id", "instrument_type", "external_id"],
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
    scope, changed = single(user, conn), False
    if open_ids is not None:
        for row in db.scalars(select(Trade).where(scope.of(Trade), IS_OPEN)):
            if (row.instrument_type, row.external_id) not in open_ids:
                db.delete(row)  # encerrou: o registro definitivo vem do histórico
                changed = True
    db.flush()
    conn.open_positions_known = open_ids is not None
    conn.rejected_count = rejected
    conn.last_sync_at = now()
    conn.synced_until = started_at
    _, invested = open_summary(db, scope)
    total = conn.available + invested
    last = db.scalar(select(BalanceSnapshot).where(scope.of(BalanceSnapshot))
                     .order_by(BalanceSnapshot.taken_at.desc()).limit(1))
    tz = tz_of(user)
    if (not last or last.total != total or last.available != conn.available
            or last.taken_at.astimezone(tz).date() != today_of(user)):
        db.add(BalanceSnapshot(user_id=user.id, broker=conn.broker, total=total,
                               available=conn.available))
        changed = True
    return changed


def wipe_broker_data(db: Session, conn: Connection) -> None:
    for model in (Trade, BalanceSnapshot, CashMovement):
        db.execute(delete(model).where(model.user_id == conn.user_id, model.broker == conn.broker))
    conn.balance_id = conn.currency = conn.available = None
    conn.last_sync_at = conn.synced_until = None
    conn.rejected_count, conn.open_positions_known = 0, False
    conn.data_version += 1
    db.flush()
    if not db.scalar(select(Connection.broker).where(
            Connection.user_id == conn.user_id, Connection.currency.is_not(None)).limit(1)):
        db.get_one(RiskSettings, conn.user_id).currency = None  # a próxima conta pode ser de outra moeda
