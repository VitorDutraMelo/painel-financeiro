import io
import re
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from openpyxl import load_workbook
from sqlalchemy import func, select, update

from app.models import BalanceSnapshot, Connection, Trade, now

from .conftest import Agent, trade

TZ = ZoneInfo("America/Sao_Paulo")


def at(days=0, hour=12):
    d = datetime.now(TZ) - timedelta(days=days)
    return min(d.replace(hour=hour, minute=0, second=0, microsecond=0), datetime.now(TZ)).astimezone(UTC)


# ---------- conta real ----------

@pytest.mark.parametrize("kind", [4, 2, 6, "1", None])
def test_only_real_account_is_accepted(user, db, kind):
    r = user.agent().sync([trade(1)], account={"balance_type": kind})
    assert r.status_code == 422
    assert db.scalar(select(func.count()).select_from(Trade)) == 0
    assert user.get("/api/dashboard").json()["balance"]["total"] is None


def test_trade_from_other_balance_is_refused(user, db):
    r = user.agent().sync([trade(1), trade(2, balance_id="888")])
    assert r.status_code == 422 and db.scalar(select(func.count()).select_from(Trade)) == 0


def test_second_account_needs_erase(user):
    user.agent().sync([trade(1)])
    other = user.agent()
    other.balance_id = "999"
    assert other.sync().status_code == 409
    assert user.delete("/api/connections/iqoption?erase=true").status_code == 204
    again = user.agent()
    again.balance_id, again.currency = "999", "BRL"
    assert again.sync().status_code == 200
    c = user.get("/api/connections/iqoption").json()
    assert (c["currency"], c["trades_imported"]) == ("BRL", 0)


# ---------- sincronização ----------

def test_sync_is_idempotent(user):
    a = user.agent()
    rows = [trade(i) for i in range(5)]
    assert a.sync(rows).json()["new"] == 5
    assert a.sync(rows + rows).json()["new"] == 0
    assert user.get("/api/trades?period=all").json()["total"] == 5


def test_open_trade_lifecycle(user):
    a = user.agent()
    a.sync([trade(1, None)], available="990", open_ids=[("turbo-option", "1")])
    d = user.get("/api/dashboard?period=today").json()
    assert d["balance"]["open_count"] == 1 and d["summary"]["trades"] == 0  # não realizado
    assert (d["balance"]["total"], d["balance"]["available"]) == (1000, 990)
    a.sync([trade(1, "8")], available="1008")
    d = user.get("/api/dashboard?period=today").json()
    assert (d["balance"]["open_count"], d["summary"]["net"], d["balance"]["total"]) == (0, 8, 1008)
    a.sync([trade(1, None)], open_ids=None)  # encerrada nunca volta a aberta
    d = user.get("/api/dashboard?period=today").json()
    assert d["summary"]["trades"] == 1 and d["balance"]["open_count"] is None


def test_interrupted_sync_does_not_advance(user):
    a = user.agent()
    a.sync([trade(1)], final=False)
    assert a.beat().json()["since"] is None
    a.sync([trade(2)])
    assert a.beat().json()["since"] is not None


def test_waiting_login_turns_offline_without_signal(user, db):
    agent = user.agent()
    assert agent.beat("waiting_login").status_code == 200
    assert user.get("/api/connections/iqoption").json()["status"] == "waiting"
    db.execute(update(Connection).values(last_heartbeat_at=now() - timedelta(minutes=10)))
    db.commit()
    assert user.get("/api/connections/iqoption").json()["status"] == "offline"


def test_commands_and_offline(user, db):
    assert user.post("/api/connections/iqoption/command", json={"command": "sync"}).status_code == 409
    a = user.agent()
    a.beat()
    assert user.get("/api/connections/iqoption").json()["status"] == "connected"
    assert user.post("/api/connections/iqoption/command", json={"command": "sync"}).status_code == 202
    assert a.beat().json()["command"] == "sync"
    assert a.beat().json()["command"] is None
    db.execute(update(Connection).values(last_heartbeat_at=now() - timedelta(minutes=5)))
    db.commit()
    assert user.get("/api/connections/iqoption").json()["status"] == "offline"
    assert user.get("/api/notifications").json()["items"][0]["kind"] == "connection_lost"
    a.beat()  # reconexão
    assert user.get("/api/connections/iqoption").json()["status"] == "connected"


def test_broker_events_notify_once(user):
    a = user.agent()
    a.beat("session_expired")
    a.beat("session_expired")
    n = user.get("/api/notifications").json()
    assert [x["kind"] for x in n["items"]] == ["session_expired"] and n["unread"] == 1
    user.post("/api/notifications/read", json={})
    assert user.get("/api/notifications").json()["unread"] == 0


def test_pairing_code_is_single_use_and_disconnect_revokes(user):
    user.accept("risk")
    code = user.post("/api/connection/pairing-code").json()["code"]
    body = {"code": code, "device_name": "PC"}
    token = user.post("/api/agent/pair", json=body).json()["token"]
    assert user.post("/api/agent/pair", json=body).status_code == 400
    a = Agent(token)
    assert a.beat().status_code == 200
    user.delete("/api/connections/iqoption")
    assert a.beat().status_code == 401 and a.sync([trade(1)]).status_code == 401


@pytest.mark.parametrize("bad", [{"net_pnl": "NaN"}, {"invested": "-1"}, {"closed_at": None},
                                 {"opened_at": "2999-01-01T00:00:00Z"}, {"extra": 1},
                                 {"opened_at": "2026-01-01T00:00:00"}])
def test_bad_trades_are_refused(user, bad):
    assert user.agent().sync([trade(1) | bad]).status_code == 422


# ---------- isolamento ----------

def test_users_never_see_each_other(make):
    a, b = make(), make()
    a.agent().sync([trade("segredo", asset="ATIVO-A")])
    b.agent().sync([trade("segredo", net="-3", asset="ATIVO-B")])  # mesmo id externo: sem conflito
    a.post("/api/movements", json={"kind": "deposit", "amount": 5, "occurred_at": now().isoformat()})
    a.put("/api/risk", json={"daily_profit_goal": 1})
    trade_id = a.get("/api/trades?period=all").json()["items"][0]["id"]
    move_id = a.get("/api/movements").json()[0]["id"]
    note_id = a.get("/api/notifications").json()["items"][0]["id"]
    session_id = a.get("/api/auth/sessions").json()[0]["id"]

    assert b.get(f"/api/trades/{trade_id}").status_code == 404
    assert b.delete(f"/api/movements/{move_id}").status_code == 404
    assert b.delete(f"/api/auth/sessions/{session_id}").status_code == 404
    unread = a.get("/api/notifications").json()["unread"]
    b.post("/api/notifications/read", json={"ids": [note_id]})
    assert a.get("/api/notifications").json()["unread"] == unread
    for path in ("dashboard", "statistics", "trades", "trades/facets", "movements", "risk",
                 "notifications", "account/export", "export/trades", "reports?format=csv",
                 f"calendar?month={datetime.now(TZ):%Y-%m}"):
        r = b.get(f"/api/{path}")
        assert r.status_code == 200 and "ATIVO-A" not in r.text, path
    assert b.get("/api/movements").json() == []


def test_every_route_requires_login(anon):
    from app.main import app
    public = {"/api/health", "/api/{path}", "/api/auth/register", "/api/auth/login",
              "/api/auth/resend-verification", "/api/auth/verify-email", "/api/auth/forgot-password",
              "/api/auth/reset-password", "/api/agent/pair"}
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        if path in public:
            continue
        for method in methods:
            url = re.sub(r"{\w+}", "x", path)
            assert anon.request(method.upper(), url).status_code == 401, (method, path)
            checked += 1
    assert checked > 25


# ---------- indicadores ----------

def test_filters_and_dashboard(user):
    a = user.agent()
    a.sync([trade(1, "8", closed=at(0, 0)), trade(2, "-10", closed=at(1)),
            trade(3, "20", closed=at(10)), trade(4, "5", closed=at(400), asset="EURUSD")],
           available="1023")
    net = lambda p: user.get(f"/api/dashboard?period={p}").json()["summary"]["net"]  # noqa: E731
    assert (net("today"), net("yesterday"), net("7d"), net("30d"), net("all")) == (8, -10, -2, 18, 23)
    day = at(10).astimezone(TZ).date()
    assert net(f"custom&start={day}&end={day}") == 20
    assert user.get("/api/dashboard?period=custom").status_code == 422
    d = user.get("/api/dashboard?period=all").json()
    assert d["bank"][0]["value"] == 1000 and d["bank"][-1] == {
        "date": f"{datetime.now(TZ):%Y-%m-%d}", "value": 1023, "measured": True}
    assert d["summary"]["return_pct"] == 2.3
    assert d["days"][-1]["cumulative"] == 23


def test_day_boundary_uses_user_timezone(user):
    # 01:30 UTC ainda é o dia anterior em São Paulo.
    closed = (datetime.now(UTC) - timedelta(days=3)).replace(hour=1, minute=30)
    user.agent().sync([trade(1, closed=closed)])
    d = user.get("/api/dashboard").json()["days"][0]["date"]
    assert d == f"{closed - timedelta(days=1):%Y-%m-%d}"


def test_deposits_and_withdrawals_are_not_results(user, db):
    a = user.agent()
    a.sync([], available="1000")
    db.execute(update(BalanceSnapshot).values(taken_at=now() - timedelta(days=2)))
    db.commit()
    a.sync([trade(1, "8", closed=at(1))], available="1508")  # +8 de operação, +500 de depósito
    assert user.get("/api/connections/iqoption").json()["unexplained"] == 500
    for kind, amount in (("deposit", 600), ("withdrawal", 100)):
        r = user.post("/api/movements", json={"kind": kind, "amount": amount,
                                              "occurred_at": at(1, 13).isoformat()})
        assert r.status_code == 201
    assert user.get("/api/connections/iqoption").json()["unexplained"] is None
    d = user.get("/api/dashboard?period=all").json()
    assert d["summary"]["net"] == 8 and d["flows"] == {"deposits": 600, "withdrawals": 100}
    assert d["summary"]["gross_loss"] == 0


def test_table_search_sort_pagination(user):
    user.agent().sync([trade(i, str(i - 3), asset="EURUSD" if i % 2 else "GBPUSD-OTC") for i in range(8)]
                      + [trade("a%b", "0.5")])
    get = lambda q: user.get(f"/api/trades?period=all&{q}").json()  # noqa: E731
    assert get("size=5&page=2")["total"] == 9 and len(get("size=5&page=2")["items"]) == 4
    nets = [t["net_pnl"] for t in get("sort=net_pnl&order=asc")["items"]]
    assert nets == sorted(nets)
    assert get("search=gbp")["total"] == 4
    assert get("search=%25")["total"] == 1  # % é texto, não curinga
    assert get("search=%27%3B+DROP+TABLE+trades%3B--")["total"] == 0
    assert (get("result=win")["total"], get("result=loss")["total"], get("result=draw")["total"]) == (5, 3, 1)
    assert get("market=regular")["total"] == 4 and get("sort=__class__")["total"] == 9


def test_calendar(user):
    user.agent().sync([trade(1, "8", closed=datetime(2026, 6, 10, 15, tzinfo=UTC)),
                       trade(2, "-10", closed=datetime(2026, 6, 10, 16, tzinfo=UTC)),
                       trade(3, "4", closed=datetime(2026, 6, 12, 16, tzinfo=UTC)),
                       trade(4, "99", closed=datetime(2026, 7, 1, 16, tzinfo=UTC))])
    c = user.get("/api/calendar?month=2026-06").json()
    cell = {d["date"]: d for w in c["weeks"] for d in w["days"]}
    assert len(cell) == 35 and cell["2026-06-10"]["net"] == -2 and cell["2026-06-10"]["losses"] == 1
    week = next(w for w in c["weeks"] if w["start"] == "2026-06-08")
    assert (week["net"], week["trades"]) == (2, 3)
    assert c["summary"]["net"] == 2 and (c["positive_days"], c["negative_days"]) == (1, 1)
    assert cell["2026-07-01"]["net"] == 99 and not cell["2026-07-01"]["in_month"]
    assert user.get("/api/calendar?month=2026-13").status_code == 422


def test_statistics(user):
    user.agent().sync([trade(1, "8", asset="EURUSD", closed=datetime(2026, 6, 8, 13, tzinfo=UTC)),
                       trade(2, "-10", closed=datetime(2026, 6, 9, 14, tzinfo=UTC)),
                       trade(3, "-1", is_otc=None, closed=datetime(2026, 6, 9, 14, 5, tzinfo=UTC))])
    s = user.get("/api/statistics?period=all").json()
    assert s["sample"] == 3 and s["assets"][0]["key"] == "EURUSD"
    assert [(h["key"], h["net"]) for h in s["hours"]] == [(10, 8), (11, -11)]
    assert [w["key"] for w in s["weekdays"]] == [0, 1]
    assert {m["key"] for m in s["markets"]} == {"OTC", "Regular", "Não informado"}
    assert {(h["weekday"], h["hour"], h["trades"]) for h in s["heatmap"]} == {(0, 10, 1), (1, 11, 2)}
    assert "não garantem" in s["warning"]


# ---------- risco ----------

def test_risk_limits_notify_once(user):
    a = user.agent()
    r = user.put("/api/risk", json={"daily_loss_limit": 15, "consecutive_losses_limit": 2,
                                    "daily_profit_goal": 50, "exposure_limit": 20})
    assert r.status_code == 200
    a.sync([trade(1, "-10"), trade(2, "-10")])
    a.sync([trade(3, None, "25")], open_ids=[("turbo-option", "3")])
    items = {i["key"]: i for i in user.get("/api/risk").json()["items"]}
    assert items["daily_loss_limit"]["current"] == 20 and items["daily_loss_limit"]["reached"]
    assert items["exposure_limit"]["reached"] and not items["daily_profit_goal"]["reached"]
    titles = [n["title"] for n in user.get("/api/notifications").json()["items"]]
    for t in ("Limite diário de perdas atingido", "Limite de perdas consecutivas atingido",
              "Limite de exposição atingido"):
        assert titles.count(t) == 1
    assert user.put("/api/risk", json={"daily_loss_limit": -1}).status_code == 422


def test_notification_preferences(user):
    me = user.get("/api/auth/me").json()
    body = {"name": me["name"], "timezone": "Europe/London", "display_currency": "BRL",
            "notification_prefs": {"goal_reached": False}}
    assert user.put("/api/account", json=body).json()["timezone"] == "Europe/London"
    user.put("/api/risk", json={"daily_profit_goal": 1})
    user.agent().sync([trade(1, "8")])
    assert "goal_reached" not in [n["kind"] for n in user.get("/api/notifications").json()["items"]]
    assert user.put("/api/account", json=body | {"timezone": "Marte/Base"}).status_code == 422
    assert user.put("/api/account", json=body | {"notification_prefs": {"x": True}}).status_code == 422


# ---------- exportações ----------

@pytest.mark.parametrize("period", ["all", "yesterday"])
@pytest.mark.parametrize("by", ["day", "week", "month", "year"])
def test_reports(user, period, by):
    user.agent().sync([trade(1, "8.5", asset="=1+1"), trade(2, "-10", closed=at(40))])
    q = f"/api/reports?period={period}&by={by}&format="
    pdf = user.get(q + "pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    text = user.get(q + "csv").content.decode("utf-8-sig")
    wb = load_workbook(io.BytesIO(user.get(q + "xlsx").content))
    assert wb.sheetnames == ["Indicadores", "Resumo", "Acumulado", "Operações"]
    if period == "all":
        assert "USD -1,50" in text and "8,50" in text and "\n=1+1" not in text and ";=1+1" not in text
        ws = wb["Operações"]
        assert ws.max_row == 3 and ws["J2"].value == 8.5 and ws["E2"].value == "'=1+1"


def test_export_trades_respects_filters(user):
    user.agent().sync([trade(1, "8"), trade(2, "-10")])
    text = user.get("/api/export/trades?period=all&result=loss").content.decode("utf-8-sig")
    assert len(text.strip().splitlines()) == 2 and "-10,00" in text
    assert user.get("/api/export/trades?period=all&format=xlsx").status_code == 200


def test_personal_data_export_has_no_secrets(user):
    user.agent().sync([trade(1)])
    r = user.get("/api/account/export")
    assert r.json()["usuario"]["email"] == user.email and len(r.json()["operacoes"]) == 1
    assert "argon2" not in r.text and "token" not in r.text


def test_repeated_sync_writes_nothing(user, db):
    a = user.agent()
    a.sync([trade(1), trade(2, net="-10")])
    before = db.execute(select(Trade.id, Trade.imported_at).order_by(Trade.id)).all()
    version = db.scalar(select(Connection.data_version))
    a.sync([trade(1) | {k: v for k, v in _raw(db, "1").items()}])
    assert db.execute(select(Trade.id, Trade.imported_at).order_by(Trade.id)).all() == before
    assert db.scalar(select(Connection.data_version)) == version


def _raw(db, ext):
    t = db.scalar(select(Trade).where(Trade.external_id == ext))
    return {"opened_at": t.opened_at.isoformat(), "closed_at": t.closed_at.isoformat()}


def test_money_is_exact_at_the_limits(user):
    a = user.agent()
    big, small = "999999999999.999999", "0.000001"
    a.sync([trade(1, net=big, returned=big), trade(2, net=small), trade(3, net=f"-{big}")],
           available=big)
    r = user.get("/api/trades?period=all").json()
    assert r["total"] == 3 and r["net"] == 0.0
    assert user.get("/api/connections/iqoption").json()["available"] == float(big)


def test_numbers_follow_every_change(user):
    """Os resultados guardados em memória nunca ficam atrás dos dados."""
    a = user.agent()
    a.sync([trade(1, net="8")], available="100")
    assert user.get("/api/connections/iqoption").json()["trades_imported"] == 1
    a.sync([trade(2, net="8", closed=datetime.now(UTC))], available="158")
    c = user.get("/api/connections/iqoption").json()
    assert (c["trades_imported"], c["unexplained"]) == (2, 50.0)
    moved = user.post("/api/movements", json={"kind": "deposit", "amount": 50,
                                              "occurred_at": datetime.now(UTC).isoformat()})
    assert moved.status_code == 201
    # A movimentação é posterior à última medição: só passa a explicar a partir da próxima.
    a.sync([], available="158.5")
    assert user.get("/api/connections/iqoption").json()["unexplained"] == 0.5
    user.delete(f"/api/movements/{moved.json()['id']}")
    assert user.get("/api/connections/iqoption").json()["unexplained"] == 50.5
