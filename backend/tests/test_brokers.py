"""Duas corretoras: autorização oficial, sincronização pelo servidor e resultados consolidados.

As corretoras daqui são simuladas e os dados, sintéticos. Nenhum código de produção importa este arquivo.
"""
import base64
import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from sqlalchemy import func, select, update

from app import fx, net
from app.brokers import ADAPTERS, contract, normalize, quadcode, sync
from app.config import Settings, get_settings
from app.models import BrokerGrant, BrokerRequest, Connection, Trade, now

from .conftest import trade

HOSTS = {"api.iqoption.com": "iqoption", "ws.iqoption.com": "iqoption",
         "api.trade.bull-ex.com": "bullex", "ws.trade.bull-ex.com": "bullex"}
REAL_ID, DEMO_ID = 777, 888


def pos(i, net=8.0, invest=10.0, balance=REAL_ID, age=60, **kw):
    closed = int((datetime.now(UTC) - timedelta(seconds=age)).timestamp() * 1000)
    return {"id": f"p{i}", "user_balance_id": balance, "instrument_type": "turbo-option", "active_id": 76,
            "invest": invest, "close_profit": invest + net, "pnl_net": net, "close_reason": "win",
            "open_time": closed - 60_000, "close_time": closed, "status": "closed",
            "raw_event": {"binary_options_option_changed1": {"direction": "call"}}} | kw


class FakeSite:
    """Uma corretora: página de autorização, emissão de tokens e conexão de dados."""

    def __init__(self, currency="USD"):
        self.balances = [{"id": DEMO_ID, "type": 4, "amount": 10000, "currency": currency},
                         {"id": REAL_ID, "type": 1, "amount": 1000, "currency": currency}]
        self.history, self.open, self.sent, self.calls = [], [], [], []
        self.codes: dict[str, str] = {}
        self.access, self.refresh, self.n = None, None, 0
        self.down = self.refuse_renewal = False
        self.expires_in = 3600
        self.on_history = lambda: None

    def approve(self, url: str) -> dict:
        """O que a página oficial faz depois que a pessoa entra e autoriza."""
        q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        code = f"codigo-{len(self.codes)}"
        self.codes[code] = q["code_challenge"]
        return {"code": code, "state": q["state"]}

    def token(self, body: dict) -> httpx.Response:
        self.calls.append(body["grant_type"])
        if self.down:
            raise httpx.ConnectError("fora do ar")
        if body["grant_type"] == "authorization_code":
            digest = hashlib.sha256(body["code_verifier"].encode()).digest()
            ok = self.codes.pop(body["code"], None) == base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
        else:
            ok = body["refresh_token"] == self.refresh and not self.refuse_renewal
            assert body["client_secret"] == "segredo-do-app"
        if not ok:
            return httpx.Response(400, json={"code": "invalid_oauth_code", "message": "x"})
        self.n += 1  # cada renovação invalida os tokens anteriores
        self.access, self.refresh = f"acesso-{self.n}", f"renova-{self.n}"
        return httpx.Response(200, json={"access_token": self.access, "refresh_token": self.refresh,
                                         "expires_in": self.expires_in, "token_type": "bearer",
                                         "scope": "full offline_access"})


class FakeSocket:
    def __init__(self, site: FakeSite):
        if site.down:
            raise contract.BrokerError("fora do ar")
        self.site, self.out = site, [json.dumps({"name": "timeSync", "msg": 1})]

    def close(self):
        pass

    def recv(self, timeout):
        if not self.out:
            raise contract.BrokerError("sem resposta")
        return self.out.pop(0)

    def send(self, text):
        m, site = json.loads(text), self.site
        site.sent.append(m)
        if m["name"] == "authenticate":
            self.out.append(json.dumps({"name": "authenticated", "msg": m["msg"]["ssid"] == site.access}))
            return
        name, body, rid, status = m["msg"]["name"], m["msg"]["body"], m["request_id"], 2000
        self.out.append(json.dumps({"name": "result", "request_id": rid, "msg": {"success": True}}))
        if name == "balances.get-available-balances":
            msg = site.balances  # pior caso: ignora o filtro e devolve também a demonstrativa
        elif name == "binary-options.get-initialization-data":
            msg = {"turbo": {"actives": {"76": {"name": "front.EURUSD-OTC"}}}}
        elif body["instrument_types"] == ["cfd"]:
            msg, status = {}, 4000  # produto que esta corretora não tem
        elif body["instrument_types"] != ["turbo-option"]:
            msg = {"positions": []}
        else:
            if "history" in name:
                site.on_history()
            rows = site.history if "history" in name else site.open
            msg = {"positions": rows[body["offset"]:body["offset"] + body["limit"]]}
        self.out.append(json.dumps({"name": "x", "request_id": rid, "status": status, "msg": msg}))


@pytest.fixture
def sites(monkeypatch):
    found = {"iqoption": FakeSite(), "bullex": FakeSite()}

    def handle(request):
        assert request.url.path == "/auth/oauth.v5/token"
        return found[HOSTS[request.url.host]].token(json.loads(request.content))

    for k in found:
        monkeypatch.setenv(f"{k.upper()}_CLIENT_ID", f"app-{k}")
        monkeypatch.setenv(f"{k.upper()}_CLIENT_SECRET", "segredo-do-app")
    monkeypatch.setenv("TOKEN_KEY", base64.b64encode(b"k" * 32).decode())
    get_settings.cache_clear()
    monkeypatch.setattr(net, "transport", httpx.MockTransport(handle))
    monkeypatch.setattr(net, "websocket", lambda url, *_: FakeSocket(found[HOSTS[urlsplit(url).hostname]]))
    yield found
    monkeypatch.undo()
    get_settings.cache_clear()


def authorize(user, site, broker):
    r = user.post(f"/api/connections/{broker}/authorize")
    assert r.status_code == 200, r.text
    return site.approve(r.json()["url"])


def connect(user, sites, broker, sync_now=True):
    user.accept("risk")
    r = user.get(f"/api/connections/{broker}/callback", params=authorize(user, sites[broker], broker),
                 follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/conexao?corretora={broker}&resultado=ok"
    if sync_now:
        sync.run_due()


def again(db, **values):
    db.execute(update(BrokerGrant).values(next_sync_at=now() - timedelta(seconds=1), **values))
    db.commit()
    sync.run_due()


def state(user, broker):
    return user.get(f"/api/connections/{broker}").json()


# ---------- contrato ----------

def test_connector_and_server_read_positions_the_same_way():
    """O conector é distribuído sozinho, por isso leva uma cópia do arquivo."""
    here = Path(normalize.__file__)
    assert here.read_bytes() == (here.parents[3] / "connector/conector/normalize.py").read_bytes()


@pytest.mark.parametrize("broker", list(ADAPTERS))
def test_only_read_messages_can_leave(sites, broker):
    sites[broker].access = "acesso-1"
    session = ADAPTERS[broker].connect("acesso-1")
    for name in ("binary-options.open-option", "digital-options.place-digital-option",
                 "internal-billing.reset-training-balance", "portfolio.close-position"):
        with pytest.raises(PermissionError):
            session.query(name, "1.0", {})
    assert [m["name"] for m in sites[broker].sent] == ["authenticate"]
    assert all(".get-" in name for name in quadcode.READ_ONLY)


def test_test_broker_is_refused_in_production():
    with pytest.raises(ValueError):
        Settings(env="production", app_url="https://x.example", broker_test_url="http://127.0.0.1:1")


# ---------- autorização ----------

@pytest.mark.parametrize("broker", list(ADAPTERS))
def test_official_authorization_and_first_import(user, sites, db, broker):
    sites[broker].history = [pos(i, age=60 * (i + 1)) for i in range(250)]
    user.accept("risk")
    url = user.post(f"/api/connections/{broker}/authorize").json()["url"]
    q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
    assert HOSTS[urlsplit(url).hostname] == broker and urlsplit(url).path == "/auth/oauth.v5/authorize"
    assert q["client_id"] == f"app-{broker}" and q["code_challenge_method"] == "S256"
    assert q["redirect_uri"] == f"http://testserver/api/connections/{broker}/callback"
    assert "segredo" not in url

    connect(user, sites, broker)
    c = state(user, broker)
    assert (c["mode"], c["status"], c["trades_imported"], c["account"]) == ("web", "connected", 250, "•••777")
    other = next(k for k in ADAPTERS if k != broker)
    assert state(user, other)["status"] == "disconnected" and not sites[other].sent
    row = user.get("/api/trades?period=all").json()["items"][0]
    assert row["broker"] == broker and row["asset"] == "EURUSD-OTC"
    # Os tokens ficam cifrados e nunca saem pela API.
    secret = db.scalar(select(BrokerGrant.secret))
    assert "acesso" not in secret and "acesso" not in base64.b64decode(secret).decode("latin-1")
    assert "acesso-1" not in user.get("/api/account/export").text


def test_authorization_belongs_to_who_started_it(make, sites, db):
    a, b = make(), make()
    for p in (a, b):
        p.accept("risk")
    params = authorize(a, sites["bullex"], "bullex")

    def back(who, broker="bullex", **kw):
        r = who.get(f"/api/connections/{broker}/callback", params=params | kw, follow_redirects=False)
        return r.headers["location"].split("resultado=")[1]

    assert back(b) == "expirado"  # outra pessoa com o mesmo endereço
    assert back(a, "iqoption") == "expirado"  # outra corretora
    assert back(a, state="inventado") == "expirado"
    assert back(a) == "ok" and back(a) == "expirado"  # uso único
    assert db.scalar(select(func.count()).select_from(BrokerGrant)) == 1
    params = authorize(a, sites["bullex"], "bullex")
    db.execute(update(BrokerRequest).values(expires_at=now() - timedelta(seconds=1)))
    db.commit()
    assert back(a) == "expirado"
    params = authorize(a, sites["bullex"], "bullex") | {"code": ""}
    assert back(a) == "recusado"


def test_callback_without_session_goes_back_to_the_panel(anon, sites):
    r = anon.get("/api/connections/bullex/callback?code=x&state=y", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("resultado=sessao")


def test_without_official_credential_nothing_is_simulated(user):
    user.accept("risk")
    for broker in ADAPTERS:
        c = state(user, broker)
        assert c["web_available"] is False and c["connector_available"] is (broker == "iqoption")
        r = user.post(f"/api/connections/{broker}/authorize")
        assert r.status_code == 409 and r.json()["detail"]["code"] == "web_unavailable"


def test_authorization_needs_risk_notice(user, sites):
    assert user.post("/api/connections/bullex/authorize").json()["detail"]["code"] == "risk_required"


# ---------- sincronização ----------

def test_demo_account_never_enters(user, sites, db):
    site = sites["bullex"]
    site.history = [pos(1), pos(2, balance=DEMO_ID), pos(3, net=-10)]
    connect(user, sites, "bullex")
    c = state(user, "bullex")
    assert (c["available"], c["trades_imported"], c["rejected_count"]) == (1000, 2, 0)
    site.balances = site.balances[:1]
    again(db)
    c = state(user, "bullex")
    assert (c["status"], c["last_error"], c["trades_imported"]) == ("error", "no_real_account", 2)


def test_incremental_without_duplicates(user, sites, db):
    site = sites["bullex"]
    site.history = [pos(i, age=4 * 86400 + i) for i in range(400)]
    connect(user, sites, "bullex")
    site.history, site.sent = [pos("nova"), *site.history], []
    again(db)
    assert state(user, "bullex")["trades_imported"] == 401
    pages = [m for m in site.sent if m["name"] == "sendMessage"
             and m["msg"]["name"] == "portfolio.get-history-positions"
             and m["msg"]["body"]["instrument_types"] == ["turbo-option"]]
    assert len(pages) == 2  # parou na primeira página toda antiga
    version = db.scalar(select(Connection.data_version).where(Connection.broker == "bullex"))
    again(db)
    db.expire_all()
    assert db.scalar(select(Connection.data_version).where(Connection.broker == "bullex")) == version


def test_open_positions(user, sites, db):
    site = sites["iqoption"]
    site.open = [pos(9, status="open", close_time=None)]
    connect(user, sites, "iqoption")
    b = user.get("/api/dashboard?period=all").json()["balance"]
    assert (b["open_count"], b["total"], b["available"]) == (1, 1010, 1000)


def test_token_is_renewed_and_expired_authorization_is_dropped(user, sites, db):
    site = sites["bullex"]
    connect(user, sites, "bullex")
    again(db, expires_at=now() - timedelta(minutes=1))  # venceu: renova antes de conectar
    assert site.calls == ["authorization_code", "refresh_token"]
    assert state(user, "bullex")["status"] == "connected"
    site.access = "revogado"  # cancelado antes do prazo
    again(db)
    assert site.access == "acesso-3" and state(user, "bullex")["status"] == "connected"
    site.access, site.refuse_renewal = "revogado", True
    again(db)
    c = state(user, "bullex")
    assert (c["status"], c["mode"]) == ("session_expired", None)
    assert db.scalar(select(func.count()).select_from(BrokerGrant)) == 0
    note = user.get("/api/notifications").json()["items"][0]
    assert note["title"] == "Sessão da Bullex expirada" and "autorize" in note["body"]


def test_failure_waits_longer_and_recovers(user, sites, db, caplog):
    connect(user, sites, "bullex")
    sites["bullex"].down = True
    waits = []
    for _ in range(6):
        again(db)
        db.expire_all()
        waits.append(round((db.scalar(select(BrokerGrant.next_sync_at)) - now()).total_seconds() / 60))
    assert waits == [10, 20, 40, 60, 60, 60]
    assert state(user, "bullex")["status"] == "broker_unavailable"
    assert [n["kind"] for n in user.get("/api/notifications").json()["items"]].count("sync_error") == 1
    sites["bullex"].down = False
    again(db)
    assert state(user, "bullex")["status"] == "connected"
    assert "acesso-" not in caplog.text and "renova-" not in caplog.text


def test_one_broken_account_does_not_stop_the_others(make, sites, db, monkeypatch):
    a, b = make(), make()
    connect(a, sites, "bullex", sync_now=False)
    connect(b, sites, "iqoption", sync_now=False)
    monkeypatch.setattr(ADAPTERS["bullex"], "connect", lambda *_: 1 / 0)
    sync.run_due()
    assert state(a, "bullex")["status"] == "broker_unavailable"
    assert state(b, "iqoption")["status"] == "connected"


def test_unknown_format_imports_nothing(user, sites):
    sites["bullex"].history = [{"id": "x", "user_balance_id": REAL_ID, "novo": 1}]
    connect(user, sites, "bullex")
    c = state(user, "bullex")
    assert (c["last_error"], c["trades_imported"]) == ("unexpected_format", 0)


def test_manual_sync_wakes_the_server(user, sites, monkeypatch):
    connect(user, sites, "bullex")
    calls = []
    monkeypatch.setattr(sync, "wake", lambda: calls.append(1))
    assert user.post("/api/connections/bullex/command", json={"command": "sync"}).status_code == 202
    assert calls == [1] and state(user, "bullex")["pending_command"] == "sync"
    sync.run_due()
    assert state(user, "bullex")["pending_command"] is None


def test_disconnecting_one_broker_keeps_the_other(user, sites, db):
    for broker in ADAPTERS:
        sites[broker].history = [pos(1)]
        connect(user, sites, broker)
    assert user.delete("/api/connections/bullex").status_code == 204
    assert (state(user, "bullex")["mode"], state(user, "bullex")["trades_imported"]) == (None, 1)
    assert state(user, "iqoption")["mode"] == "web"
    assert user.delete("/api/connections/bullex?erase=true").status_code == 204
    assert state(user, "bullex")["trades_imported"] == 0 and state(user, "bullex")["currency"] is None
    assert state(user, "iqoption")["trades_imported"] == 1
    assert db.scalars(select(BrokerGrant.broker)).all() == ["iqoption"]


def test_disconnect_during_reading_discards_the_answer(user, sites, db):
    connect(user, sites, "bullex")
    sites["bullex"].history = [pos(1)]
    sites["bullex"].on_history = lambda: user.delete("/api/connections/bullex")
    again(db)
    c = state(user, "bullex")
    assert (c["status"], c["trades_imported"]) == ("disconnected", 0)


def test_another_real_account_is_not_mixed(user, sites, db):
    connect(user, sites, "bullex")
    sites["bullex"].balances[1]["id"] = 999
    again(db)
    assert state(user, "bullex")["last_error"] == "other_account"


def test_web_connection_replaces_connector_without_duplicating(user, sites, db):
    """Mesma conta pelos dois caminhos: o identificador da operação é o mesmo."""
    agent = user.agent()
    agent.sync([trade("p1", closed=datetime.now(UTC) - timedelta(seconds=60))])
    sites["iqoption"].history = [pos(1), pos(2, age=120)]
    connect(user, sites, "iqoption")
    assert state(user, "iqoption")["trades_imported"] == 2
    assert agent.beat("broker_unavailable").status_code == 200  # o conector não altera mais o estado
    assert state(user, "iqoption")["status"] == "connected" and state(user, "iqoption")["mode"] == "web"


# ---------- resultados consolidados ----------

@pytest.fixture
def both(user, sites):
    def build(second="USD"):
        sites["bullex"].balances[1]["currency"] = second
        sites["iqoption"].history = [pos(1, net=8), pos(2, net=-10, age=120)]
        sites["bullex"].history = [pos(1, net=20, invest=50)]  # mesmos identificadores: sem conflito
        for broker in ADAPTERS:
            connect(user, sites, broker)
        return user
    return build


def test_filters_and_consolidated_result(both, db):
    user = both()
    assert db.scalar(select(func.count()).select_from(Trade)) == 3

    def numbers(broker):
        q = f"period=all&broker={broker}"
        d = user.get(f"/api/dashboard?{q}").json()
        t = user.get(f"/api/trades?{q}").json()
        assert user.get(f"/api/statistics?{q}").json()["sample"] == t["total"] == d["summary"]["trades"]
        return d["summary"]["net"], d["balance"]["total"], t["total"], t["net"]

    assert numbers("iqoption") == (-2, 1000, 2, -2)
    assert numbers("bullex") == (20, 1000, 1, 20)
    assert numbers("") == (18, 2000, 3, 18)
    d = user.get("/api/dashboard?period=all").json()
    assert {r["key"]: r["net"] for r in d["brokers"]} == {"iqoption": -2, "bullex": 20} and d["fx"] == []
    assert user.get("/api/dashboard?broker=outra").status_code == 422
    month = datetime.now(UTC).strftime("%Y-%m")
    assert user.get(f"/api/calendar?month={month}&broker=bullex").status_code == 200
    text = user.get("/api/reports?period=all&format=csv").content.decode("utf-8-sig")
    assert "IQ Option + Bullex" in text and text.count("\nBullex;") == 1 and text.count("\nIQ Option;") == 2
    only = user.get("/api/export/trades?period=all&broker=bullex").content.decode("utf-8-sig")
    assert "IQ Option" not in only


def test_different_currencies_are_converted_and_disclosed(both, monkeypatch):
    user = both("BRL")
    # Sem taxa, moedas diferentes não se somam; cada corretora continua disponível.
    r = user.get("/api/dashboard?period=all")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "fx_unavailable"
    t = user.get("/api/trades?period=all").json()
    assert (t["total"], t["net"]) == (3, None) and {i["currency"] for i in t["items"]} == {"USD", "BRL"}
    assert user.get("/api/dashboard?period=all&broker=bullex").json()["summary"]["net"] == 20
    assert user.get("/api/account/export").status_code == 200

    def rate(base, target):
        value = {("BRL", "USD"): 0.2, ("USD", "BRL"): 5.0}[base, target]
        return {"from": base, "to": target, "rate": value, "date": "2026-12-18", "source": "teste"}
    monkeypatch.setattr(fx, "rate", rate)
    d = user.get("/api/dashboard?period=all").json()
    assert (d["currency"], d["summary"]["net"], d["balance"]["total"]) == ("USD", 2, 1200)  # -2 + 20 × 0,2
    assert d["fx"][0]["rate"] == 0.2
    assert {a["broker"]: (a["available"], a["currency"]) for a in d["balance"]["accounts"]} == {
        "iqoption": (1000, "USD"), "bullex": (1000, "BRL")}
    me = user.get("/api/auth/me").json()
    user.put("/api/account", json={"name": me["name"], "timezone": me["timezone"], "display_currency": "BRL",
                                   "notification_prefs": {}})
    d = user.get("/api/dashboard?period=all").json()
    assert (d["currency"], d["summary"]["net"], d["balance"]["total"]) == ("BRL", 10, 6000)
    info = user.get("/api/account/fx").json()
    assert (info["currency"], info["rate"], info["converted"][0]["from"]) == ("BRL", None, "USD")
    text = user.get("/api/reports?period=all&format=csv").content.decode("utf-8-sig")
    assert "1 USD = 5,0000 BRL" in text
    assert user.get("/api/reports?period=all&format=pdf").content.startswith(b"%PDF")


def test_goals_keep_their_currency(user, sites, db, monkeypatch):
    sites["bullex"].balances[1]["currency"] = "BRL"
    sites["bullex"].history = [pos(1, net=20, invest=50)]
    connect(user, sites, "bullex")
    assert user.put("/api/risk", json={"daily_profit_goal": 100}).json()["currency"] == "BRL"
    monkeypatch.setattr(fx, "rate", lambda a, b: {"from": a, "to": b, "rate": 5.0, "date": "", "source": ""})
    sites["iqoption"].history = [pos(1, net=8)]
    connect(user, sites, "iqoption")
    r = user.get("/api/risk").json()
    goal = next(i for i in r["items"] if i["key"] == "daily_profit_goal")
    if datetime.now(UTC).astimezone().hour:  # perto da meia-noite, a operação pode ser do dia anterior
        assert (r["currency"], goal["current"], goal["target"]) == ("BRL", 60, 100)  # 20 + 8 × 5


def test_movements_say_the_broker(both):
    user = both()
    body = {"kind": "deposit", "amount": "100", "occurred_at": now().isoformat()}
    assert user.post("/api/movements", json=body).json()["detail"]["code"] == "broker_required"
    created = user.post("/api/movements", json=body | {"broker": "bullex"})
    assert created.status_code == 201
    assert [m["broker"] for m in user.get("/api/movements").json()] == ["bullex"]
    assert user.get("/api/movements?broker=iqoption").json() == []
    flows = lambda b: user.get(f"/api/dashboard?period=all&broker={b}").json()["flows"]["deposits"]  # noqa: E731
    assert (flows("iqoption"), flows("bullex"), flows("")) == (0, 100, 100)
    assert user.delete(f"/api/movements/{created.json()['id']}").status_code == 204


def test_brokers_stay_isolated_between_people(make, sites, db):
    a, b = make(), make()
    sites["bullex"].history = [pos(1)]
    connect(a, sites, "bullex")
    assert state(b, "bullex")["mode"] is None and b.get("/api/trades?period=all").json()["total"] == 0
    assert b.delete("/api/connections/bullex?erase=true").status_code == 204
    assert state(a, "bullex")["trades_imported"] == 1 and state(a, "bullex")["mode"] == "web"
