import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from .. import finance as f
from ..models import CashMovement, Connection, Notification, RiskSettings, Trade, now
from ..security import Auth, CurrentAuth, Db, fail
from ..services import (
    bank,
    chunks,
    closed_trades,
    evaluate_risk,
    open_summary,
    refresh_status,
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


def performance(db: Session, auth: Auth, rng: Range) -> dict:
    """Base comum do dashboard, das estatísticas e dos relatórios."""
    user = auth.user
    trades = closed_trades(db, user, rng.start, rng.end)
    b = bank(db, user)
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
                      "end": rng.end or today_of(user)}}


def balances(db: Session, auth: Auth) -> dict:
    conn = refresh_status(db, auth.user, db.get_one(Connection, auth.user.id))
    count, invested = open_summary(db, auth.user)
    known = conn.available is not None
    return {
        "currency": conn.currency, "status": conn.status, "last_sync_at": conn.last_sync_at,
        "total": f.num(conn.available + invested) if known else None,
        "available": f.num(conn.available) if known else None,
        "open_count": count if conn.open_positions_known else None,
        "open_invested": f.num(invested) if conn.open_positions_known else None,
    }


@router.get("/dashboard")
def dashboard(auth: CurrentAuth, db: Db, rng: Period):
    p = performance(db, auth, rng)
    assets = sorted(f.breakdown(p.pop("trades"), lambda t: t.asset),
                    key=lambda r: -abs(r["net"]))[:8]
    return {**p, "balance": balances(db, auth), "assets": sorted(assets, key=lambda r: -r["net"])}


@router.get("/statistics")
def statistics(auth: CurrentAuth, db: Db, rng: Period):
    p = performance(db, auth, rng)
    t = p.pop("trades")

    def by(key):
        return sorted(f.breakdown(t, key), key=lambda r: r["key"])

    market = {True: "OTC", False: "Regular", None: "Não informado"}
    heat = {k: f.summarize(v) for k, v in
            f.group(t, lambda x: (x.closed_at.weekday(), x.closed_at.hour)).items()}
    return {
        **p, "sample": len(t), "warning": WARNING, "currency": balances(db, auth)["currency"],
        "assets": sorted(f.breakdown(t, lambda x: x.asset), key=lambda r: -r["net"]),
        "hours": by(lambda x: x.closed_at.hour), "weekdays": by(lambda x: x.closed_at.weekday()),
        "months": by(lambda x: x.closed_at.strftime("%Y-%m")),
        "types": by(lambda x: x.instrument_type), "markets": by(lambda x: market[x.is_otc]),
        "heatmap": [{"weekday": w, "hour": h, "net": s["net"], "trades": s["trades"],
                     "win_rate": s["win_rate"]} for (w, h), s in heat.items()],
    }


@router.get("/calendar")
def calendar(auth: CurrentAuth, db: Db,
             month: Annotated[str, Query(pattern=r"^20\d\d-(0[1-9]|1[0-2])$")]):
    first, last = f.month_bounds(date.fromisoformat(f"{month}-01"))
    # Semanas completas, para que os totais semanais não fiquem cortados no início/fim do mês.
    grid_start, grid_end = f.week_start(first), f.week_start(last) + timedelta(days=6)
    trades = closed_trades(db, auth.user, grid_start, grid_end)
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
            "currency": balances(db, auth)["currency"],
            "positive_days": sum(d["net"] > 0 for d in by_day),
            "negative_days": sum(d["net"] < 0 for d in by_day)}


# ---------- operações ----------

SORTS = {"opened_at": Trade.opened_at, "closed_at": Trade.closed_at, "asset": Trade.asset,
         "instrument_type": Trade.instrument_type, "direction": Trade.direction,
         "invested": Trade.invested, "returned": Trade.returned, "net_pnl": Trade.net_pnl,
         "fees": Trade.fees, "duration": Trade.closed_at - Trade.opened_at, "status": Trade.status,
         "is_otc": Trade.is_otc, "external_id": Trade.external_id}


class TradeFilter:
    def __init__(self, auth: CurrentAuth, rng: Period,
                 search: Annotated[str, Query(max_length=80)] = "",
                 asset: Annotated[str, Query(max_length=80)] = "",
                 instrument_type: Annotated[str, Query(max_length=32)] = "",
                 direction: Literal["", "up", "down"] = "",
                 result: Literal["", "win", "loss", "draw", "open"] = "",
                 market: Literal["", "otc", "regular"] = "",
                 sort: str = "opened_at", order: Literal["asc", "desc"] = "desc"):
        tz = tz_of(auth.user)
        # Encerradas entram pela data de encerramento; abertas, pela de abertura.
        moment = func.coalesce(Trade.closed_at, Trade.opened_at)
        q = select(Trade).where(Trade.user_id == auth.user.id)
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
        self.query = q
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
        "id": str(t.id), "external_id": t.external_id, "opened_at": t.opened_at,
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
    total, net = db.execute(select(func.count(), func.coalesce(func.sum(sub.c.net_pnl), 0))
                            .select_from(sub)).one()
    rows = db.scalars(flt.ordered.offset((page - 1) * size).limit(size))
    return {"items": [trade_out(t) for t in rows], "total": total, "net": f.num(net),
            "page": page, "size": size}


@router.get("/trades/facets")
def facets(auth: CurrentAuth, db: Db):
    def pick(c):
        return db.scalars(select(c).where(Trade.user_id == auth.user.id).distinct().order_by(c)).all()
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
    b = balances(db, auth)
    return {"items": risk_status(db, auth.user), "currency": b["currency"],
            "exposure_known": b["open_count"] is not None}


@router.put("/risk")
def put_risk(data: RiskIn, auth: CurrentAuth, db: Db):
    row = db.get_one(RiskSettings, auth.user.id)
    for k, v in data.model_dump().items():
        setattr(row, k, v)
    db.flush()
    evaluate_risk(db, auth.user, db.get_one(Connection, auth.user.id).currency)
    db.commit()
    return get_risk(auth, db)


# ---------- depósitos e retiradas ----------

class MovementIn(BaseModel):
    kind: Literal["deposit", "withdrawal"]
    amount: Annotated[Decimal, Field(gt=0, lt=Decimal("1e12"), allow_inf_nan=False)]
    occurred_at: AwareDatetime
    note: str = Field(default="", max_length=140)


@router.get("/movements")
def list_movements(auth: CurrentAuth, db: Db):
    rows = db.scalars(select(CashMovement).where(CashMovement.user_id == auth.user.id)
                      .order_by(CashMovement.occurred_at.desc()))
    return [{"id": str(r.id), "kind": r.kind, "amount": f.num(r.amount), "currency": r.currency,
             "occurred_at": r.occurred_at, "note": r.note} for r in rows]


@router.post("/movements", status_code=201)
def add_movement(data: MovementIn, auth: CurrentAuth, db: Db):
    conn = db.get_one(Connection, auth.user.id)
    currency = conn.currency
    if not currency:
        raise fail(409, "no_account", "Conecte sua conta da IQ Option antes de registrar movimentações.")
    if data.occurred_at > now() + timedelta(hours=1) or data.occurred_at.year < 2010:
        raise fail(422, "invalid_date", "Informe uma data válida, que não esteja no futuro.")
    row = CashMovement(user_id=auth.user.id, currency=currency, **data.model_dump())
    db.add(row)
    conn.data_version += 1
    db.commit()
    return {"id": str(row.id)}


@router.delete("/movements/{movement_id}", status_code=204)
def delete_movement(movement_id: uuid.UUID, auth: CurrentAuth, db: Db):
    done = db.scalar(delete(CashMovement).where(
        CashMovement.id == movement_id,
        CashMovement.user_id == auth.user.id).returning(CashMovement.id))
    if not done:
        raise fail(404, "not_found", "Movimentação não encontrada.")
    db.get_one(Connection, auth.user.id).data_version += 1
    db.commit()


# ---------- notificações ----------

@router.get("/notifications")
def list_notifications(auth: CurrentAuth, db: Db, unread: bool = False,
                       before: datetime | None = None,
                       limit: Annotated[int, Query(ge=1, le=100)] = 50):
    refresh_status(db, auth.user, db.get_one(Connection, auth.user.id))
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
