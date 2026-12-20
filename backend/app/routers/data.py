import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from .. import finance as f
from ..brokers import NAMES, Key
from ..models import CashMovement, Connection, Notification, RiskSettings, Trade, now
from ..security import CurrentAuth, Db, fail
from ..services import (
    Scope,
    bank,
    chunks,
    closed_trades,
    connections,
    evaluate_risk,
    make_scope,
    open_summary,
    risk_scope,
    risk_status,
    today_of,
    tz_of,
)

router = APIRouter(prefix="/api", tags=["dados"])
WARNING = "Resultados passados não garantem desempenho futuro."


class Range:
    def __init__(self, auth: CurrentAuth, period: str = "30d",
                 start: date | None = None, end: date | None = None):
        try:
            self.start, self.end = f.resolve_period(period, today_of(auth.user), start, end)
        except ValueError as exc:
            raise fail(422, "invalid_period", str(exc)) from None


Period = Annotated[Range, Depends()]


def _scope(auth: CurrentAuth, db: Db, broker: Literal["", Key] = "") -> Scope:
    return make_scope(db, auth.user, broker)


Chosen = Annotated[Scope, Depends(_scope)]


def performance(db: Session, scope: Scope, rng: Range) -> dict:
    """Base comum do dashboard, das estatísticas e dos relatórios."""
    trades = closed_trades(db, scope, rng.start, rng.end)
    b = bank(db, scope)
    deposits, withdrawals = b.flows(rng.start, rng.end)
    opening = b.before(rng.start)
    base = opening + deposits if opening is not None else None
    by_day, cum, days = f.daily(trades), 0.0, []
    for d in sorted(by_day):
        cum = round(cum + by_day[d]["net"], 2)
        days.append({"date": d, **by_day[d], "cumulative": cum,
                     "return_pct": round(cum / float(base) * 100, 2) if base and base > 0 else None})
    series = [{"date": d, "value": f.num(v), "measured": m} for d, (v, m) in sorted(b.series.items())
              if (not rng.start or d >= rng.start) and (not rng.end or d <= rng.end)]
    return {"trades": trades, "summary": f.summarize(trades, opening, deposits), "days": days,
            "bank": series,
            "flows": {"deposits": f.num(deposits), "withdrawals": f.num(withdrawals)},
            "range": {"start": rng.start or (trades[0].closed_at.date() if trades else None),
                      "end": rng.end or today_of(scope.user)},
            "currency": scope.currency, "fx": scope.fx}


def balances(db: Session, scope: Scope) -> dict:
    """Saldo somado na moeda do resultado e, em `accounts`, cada conta na moeda dela."""
    count, invested = open_summary(db, scope)
    known = bool(scope.conns) and all(c.available is not None for c in scope.conns)
    opened = bool(scope.conns) and all(c.open_positions_known for c in scope.conns)
    available = scope.sum((c.currency, c.available) for c in scope.conns) if known else None
    synced = [c.last_sync_at for c in scope.conns]
    return {
        "currency": scope.currency,
        "last_sync_at": min(synced) if synced and all(synced) else None,
        "total": f.num(available + invested) if known else None, "available": f.num(available),
        "open_count": count if opened else None, "open_invested": f.num(invested) if opened else None,
        "accounts": [{"broker": c.broker, "name": NAMES[c.broker], "currency": c.currency,
                      "available": f.num(c.available), "status": c.status,
                      "last_sync_at": c.last_sync_at} for c in scope.conns],
    }


@router.get("/dashboard")
def dashboard(scope: Chosen, db: Db, rng: Period):
    p = performance(db, scope, rng)
    trades = p.pop("trades")
    assets = sorted(f.breakdown(trades, lambda t: t.asset), key=lambda r: -abs(r["net"]))[:8]
    return {**p, "balance": balances(db, scope), "assets": sorted(assets, key=lambda r: -r["net"]),
            "brokers": f.breakdown(trades, lambda t: t.broker)}


@router.get("/statistics")
def statistics(scope: Chosen, db: Db, rng: Period):
    p = performance(db, scope, rng)
    t = p.pop("trades")

    def by(key):
        return sorted(f.breakdown(t, key), key=lambda r: r["key"])

    market = {True: "OTC", False: "Regular", None: "Não informado"}
    heat = {k: f.summarize(v) for k, v in
            f.group(t, lambda x: (x.closed_at.weekday(), x.closed_at.hour)).items()}
    return {
        **p, "sample": len(t), "warning": WARNING, "brokers": by(lambda x: x.broker),
        "assets": sorted(f.breakdown(t, lambda x: x.asset), key=lambda r: -r["net"]),
        "hours": by(lambda x: x.closed_at.hour), "weekdays": by(lambda x: x.closed_at.weekday()),
        "months": by(lambda x: x.closed_at.strftime("%Y-%m")),
        "types": by(lambda x: x.instrument_type), "markets": by(lambda x: market[x.is_otc]),
        "heatmap": [{"weekday": w, "hour": h, "net": s["net"], "trades": s["trades"],
                     "win_rate": s["win_rate"]} for (w, h), s in heat.items()],
    }


@router.get("/calendar")
def calendar(scope: Chosen, db: Db,
             month: Annotated[str, Query(pattern=r"^20\d\d-(0[1-9]|1[0-2])$")]):
    first, last = f.month_bounds(date.fromisoformat(f"{month}-01"))
    # Semanas completas, para que os totais semanais não fiquem cortados no início/fim do mês.
    grid_start, grid_end = f.week_start(first), f.week_start(last) + timedelta(days=6)
    trades = closed_trades(db, scope, grid_start, grid_end)
    days = f.daily(trades)
    empty = {"net": 0.0, "trades": 0, "wins": 0, "losses": 0, "draws": 0}
    weeks = []
    for i in range(0, (grid_end - grid_start).days + 1, 7):
        start = grid_start + timedelta(days=i)
        cells = [start + timedelta(days=j) for j in range(7)]
        picked = [days[d] for d in cells if d in days]
        weeks.append({
            "start": start, "net": round(sum(x["net"] for x in picked), 2),
            "trades": sum(x["trades"] for x in picked),
            "days": [{"date": d, "in_month": first <= d <= last,
                      **{k: days.get(d, empty)[k] for k in empty}} for d in cells]})
    in_month = [t for t in trades if first <= t.closed_at.date() <= last]
    by_day = [d for k, d in days.items() if first <= k <= last]
    return {"month": month, "weeks": weeks, "summary": f.summarize(in_month),
            "currency": scope.currency, "fx": scope.fx,
            "positive_days": sum(d["net"] > 0 for d in by_day),
            "negative_days": sum(d["net"] < 0 for d in by_day)}


# ---------- operações ----------

SORTS = {"opened_at": Trade.opened_at, "closed_at": Trade.closed_at, "asset": Trade.asset,
         "instrument_type": Trade.instrument_type, "direction": Trade.direction,
         "invested": Trade.invested, "returned": Trade.returned, "net_pnl": Trade.net_pnl,
         "fees": Trade.fees, "broker": Trade.broker,
         "duration": Trade.closed_at - Trade.opened_at, "status": Trade.status,
         "is_otc": Trade.is_otc, "external_id": Trade.external_id}


class TradeFilter:
    def __init__(self, scope: Chosen, rng: Period,
                 search: Annotated[str, Query(max_length=80)] = "",
                 asset: Annotated[str, Query(max_length=80)] = "",
                 instrument_type: Annotated[str, Query(max_length=32)] = "",
                 direction: Literal["", "up", "down"] = "",
                 result: Literal["", "win", "loss", "draw", "open"] = "",
                 market: Literal["", "otc", "regular"] = "",
                 sort: str = "opened_at", order: Literal["asc", "desc"] = "desc"):
        tz = tz_of(scope.user)
        # Encerradas entram pela data de encerramento; abertas, pela de abertura.
        moment = func.coalesce(Trade.closed_at, Trade.opened_at)
        q = select(Trade).where(scope.of(Trade))
        if rng.start:
            q = q.where(moment >= f.day_start(rng.start, tz))
        if rng.end:
            q = q.where(moment < f.day_start(rng.end + timedelta(days=1), tz))
        if search:
            q = q.where(or_(Trade.asset.icontains(search, autoescape=True),
                            Trade.external_id.icontains(search, autoescape=True)))
        if asset:
            q = q.where(Trade.asset == asset)
        if instrument_type:
            q = q.where(Trade.instrument_type == instrument_type)
        if direction:
            q = q.where(Trade.direction == direction)
        if market:
            q = q.where(Trade.is_otc.is_(market == "otc"))
        if result == "open":
            q = q.where(Trade.status == "open")
        elif result:
            q = q.where(Trade.status == "closed", {
                "win": Trade.net_pnl > 0, "loss": Trade.net_pnl < 0,
                "draw": Trade.net_pnl == 0}[result])
        self.scope, self.query = scope, q
        column = SORTS.get(sort, Trade.opened_at)
        self.ordered = q.order_by(
            (column.desc() if order == "desc" else column.asc()).nulls_last(), Trade.id)


Filter = Annotated[TradeFilter, Depends()]


def result_of(t: Trade) -> str:
    if t.status == "open":
        return "open"
    return "win" if t.net_pnl > 0 else "loss" if t.net_pnl < 0 else "draw"


def duration_of(t: Trade) -> int | None:
    return int((t.closed_at - t.opened_at).total_seconds()) if t.closed_at else None


def trade_out(t: Trade) -> dict:
    return {
        "id": str(t.id), "broker": t.broker, "external_id": t.external_id, "opened_at": t.opened_at,
        "closed_at": t.closed_at, "asset": t.asset, "instrument_type": t.instrument_type,
        "direction": t.direction, "invested": f.num(t.invested), "returned": f.num(t.returned),
        "net_pnl": f.num(t.net_pnl), "fees": f.num(t.fees), "currency": t.currency,
        "duration": duration_of(t), "status": t.status, "is_otc": t.is_otc,
        "imported_at": t.imported_at, "result": result_of(t),
    }


@router.get("/trades")
def list_trades(flt: Filter, db: Db, page: Annotated[int, Query(ge=1, le=100000)] = 1,
                size: Annotated[int, Query(ge=5, le=100)] = 25):
    sub = flt.query.subquery()
    sums = db.execute(select(sub.c.currency, func.count(), func.coalesce(func.sum(sub.c.net_pnl), 0))
                      .select_from(sub).group_by(sub.c.currency)).all()
    scope = flt.scope
    # Sem taxa de câmbio, a lista aparece e a soma de moedas diferentes não.
    net = None if scope.blocked else f.num(scope.sum((c, Decimal(v)) for c, _, v in sums))
    rows = db.scalars(flt.ordered.offset((page - 1) * size).limit(size))
    return {"items": [trade_out(t) for t in rows], "total": sum(n for _, n, _ in sums), "net": net,
            "currency": scope.currency, "page": page, "size": size}


@router.get("/trades/facets")
def facets(scope: Chosen, db: Db):
    def pick(c):
        return db.scalars(select(c).where(scope.of(Trade)).distinct().order_by(c)).all()
    return {"assets": pick(Trade.asset), "instrument_types": pick(Trade.instrument_type)}


@router.get("/trades/{trade_id}")
def get_trade(trade_id: uuid.UUID, auth: CurrentAuth, db: Db):
    t = db.scalar(select(Trade).where(Trade.id == trade_id, Trade.user_id == auth.user.id))
    if not t:
        raise fail(404, "not_found", "Operação não encontrada.")
    return trade_out(t)


# ---------- risco ----------

Limit = Annotated[Decimal | None, Field(gt=0, lt=Decimal("1e12"), allow_inf_nan=False)]
Count = Annotated[int | None, Field(gt=0, le=10000)]


class RiskIn(BaseModel):
    daily_profit_goal: Limit = None
    daily_loss_limit: Limit = None
    weekly_loss_limit: Limit = None
    monthly_loss_limit: Limit = None
    consecutive_losses_limit: Count = None
    exposure_limit: Limit = None
    daily_trades_limit: Count = None


@router.get("/risk")
def get_risk(auth: CurrentAuth, db: Db):
    scope = risk_scope(db, auth.user)
    return {"items": risk_status(db, scope), "currency": scope.currency, "fx": scope.fx,
            "exposure_known": balances(db, scope)["open_count"] is not None}


@router.put("/risk")
def put_risk(data: RiskIn, auth: CurrentAuth, db: Db):
    row = db.get_one(RiskSettings, auth.user.id)
    # A moeda fica fixa: ligar outra corretora não muda o significado dos valores já definidos.
    row.currency = row.currency or next((c.currency for c in connections(db, auth.user) if c.currency), None)
    for k, v in data.model_dump().items():
        setattr(row, k, v)
    db.commit()
    evaluate_risk(db, auth.user)
    db.commit()
    return get_risk(auth, db)


# ---------- depósitos e retiradas ----------

class MovementIn(BaseModel):
    broker: Key | None = None  # pode faltar quando só há uma corretora
    kind: Literal["deposit", "withdrawal"]
    amount: Annotated[Decimal, Field(gt=0, lt=Decimal("1e12"), allow_inf_nan=False)]
    occurred_at: AwareDatetime
    note: str = Field(default="", max_length=140)


@router.get("/movements")
def list_movements(auth: CurrentAuth, db: Db, broker: Literal["", Key] = ""):
    rows = db.scalars(select(CashMovement).where(
        CashMovement.user_id == auth.user.id, *([CashMovement.broker == broker] if broker else []))
                      .order_by(CashMovement.occurred_at.desc()))
    return [{"id": str(r.id), "broker": r.broker, "kind": r.kind, "amount": f.num(r.amount),
             "currency": r.currency, "occurred_at": r.occurred_at, "note": r.note} for r in rows]


@router.post("/movements", status_code=201)
def add_movement(data: MovementIn, auth: CurrentAuth, db: Db):
    used = [c for c in connections(db, auth.user) if c.currency and data.broker in (None, c.broker)]
    if not used:
        raise fail(409, "no_account", "Conecte a corretora antes de registrar movimentações.")
    if len(used) > 1:
        raise fail(422, "broker_required", "Informe de qual corretora é a movimentação.")
    conn = used[0]
    if data.occurred_at > now() + timedelta(hours=1) or data.occurred_at.year < 2010:
        raise fail(422, "invalid_date", "Informe uma data válida, que não esteja no futuro.")
    row = CashMovement(user_id=auth.user.id, broker=conn.broker, currency=conn.currency,
                       **data.model_dump(exclude={"broker"}))
    db.add(row)
    conn.data_version += 1
    db.commit()
    return {"id": str(row.id)}


@router.delete("/movements/{movement_id}", status_code=204)
def delete_movement(movement_id: uuid.UUID, auth: CurrentAuth, db: Db):
    done = db.scalar(delete(CashMovement).where(
        CashMovement.id == movement_id,
        CashMovement.user_id == auth.user.id).returning(CashMovement.broker))
    if not done:
        raise fail(404, "not_found", "Movimentação não encontrada.")
    db.get_one(Connection, (auth.user.id, done)).data_version += 1
    db.commit()


# ---------- notificações ----------

@router.get("/notifications")
def list_notifications(auth: CurrentAuth, db: Db, unread: bool = False,
                       before: datetime | None = None,
                       limit: Annotated[int, Query(ge=1, le=100)] = 50):
    connections(db, auth.user)  # atualiza o estado, que pode gerar um aviso
    mine = Notification.user_id == auth.user.id
    q = select(Notification).where(mine)
    if unread:
        q = q.where(Notification.read_at.is_(None))
    if before:
        q = q.where(Notification.created_at < before)
    rows = db.scalars(q.order_by(Notification.created_at.desc()).limit(limit)).all()
    pending = db.scalar(select(func.count()).select_from(Notification).where(
        mine, Notification.read_at.is_(None)))
    return {"unread": pending, "more": len(rows) == limit,
            "items": [{"id": str(n.id), "kind": n.kind, "title": n.title, "body": n.body,
                       "created_at": n.created_at, "read": n.read_at is not None} for n in rows]}


class ReadIn(BaseModel):
    ids: list[uuid.UUID] | None = Field(default=None, max_length=200)  # None = todas


@router.post("/notifications/read", status_code=204)
def mark_read(data: ReadIn, auth: CurrentAuth, db: Db):
    q = update(Notification).where(
        Notification.user_id == auth.user.id, Notification.read_at.is_(None))
    q = q.values(read_at=now())
    for part in [None] if data.ids is None else chunks(data.ids, 90):
        db.execute(q if part is None else q.where(Notification.id.in_(part)))
    db.commit()
