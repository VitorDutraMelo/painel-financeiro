"""Conector de ponta a ponta contra uma corretora simulada.

Os dados abaixo são sintéticos e existem só aqui: nenhum código de produção importa este arquivo.
"""
import io
import json
import os
import threading
import time
import zipfile
from pathlib import Path

import pytest
from conector import broker as b, normalize, worker
from conector.panel import Panel, PanelError, Revoked, check_url
from websockets.sync.server import serve

from app.main import app

from .conftest import Client

REAL_ID, DEMO_ID = 777, 888
NOW = int(time.time() * 1000)


def pos(i, net=8.0, invest=10.0, balance=REAL_ID, age=60_000, **kw):
    return {"id": f"p{i}", "user_balance_id": balance, "instrument_type": "turbo-option", "active_id": 76,
            "invest": invest, "close_profit": invest + net, "pnl_realized": net, "close_reason": "win",
            "open_time": NOW - age - 60_000, "close_time": NOW - age, "status": "closed",
            "raw_event": {"binary_options_option_changed1": {"direction": "call"}}} | kw


class FakeBroker:
    """Responde como a corretora e registra tudo o que o conector enviou."""

    def __init__(self):
        self.balances = [{"id": DEMO_ID, "type": 4, "amount": 10000, "currency": "USD"},
                         {"id": REAL_ID, "type": 1, "amount": 1234.56, "currency": "USD"}]
        self.history, self.open, self.sent, self.drop = [], [], [], 0
        self.server = serve(self.handle, "127.0.0.1", 0)
        self.url = f"ws://127.0.0.1:{self.server.socket.getsockname()[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def handle(self, ws):
        for raw in ws:
            m = json.loads(raw)
            self.sent.append(m)
            ws.send(json.dumps({"name": "timeSync", "msg": NOW}))
            if m["name"] == "ssid":
                ws.send(json.dumps({"name": "profile", "msg": m["msg"] == "boa" and {"id": 1}}))
                continue
            name, body, rid = m["msg"]["name"], m["msg"]["body"], m["request_id"]
            if self.drop and "history" in name:
                self.drop -= 1
                return ws.close()
            ws.send(json.dumps({"name": "result", "request_id": rid, "msg": {"success": True}}))
            status = 2000
            if name == "internal-billing.get-balances":
                # Pior caso: a corretora ignora o filtro e devolve também a conta demo.
                msg = self.balances
            elif name == "get-initialization-data":
                msg = {"turbo": {"actives": {"76": {"name": "front.EURUSD-OTC"}}}}
            elif body["instrument_types"] != ["turbo-option"]:
                msg, status = ({"positions": []}, 2000) if body["instrument_types"] != ["cfd"] else ({}, 4000)
            else:
                rows = self.history if "history" in name else self.open
                msg = {"positions": rows[body["offset"]:body["offset"] + body["limit"]]}
            ws.send(json.dumps({"name": "x", "request_id": rid, "status": status, "msg": msg}))


@pytest.fixture
def fake():
    f = FakeBroker()
    yield f
    f.server.shutdown()


class LocalPanel(Panel):
    """Usa a API real do painel dentro do processo de teste."""

    def __init__(self, http, token):
        super().__init__("http://localhost", token)
        self.http = http

    def _post(self, path, body):
        r = self.http.post(f"/api/agent/{path}", json=body, headers={"Authorization": f"Bearer {self.token}"})
        if r.status_code == 401:
            raise Revoked
        if r.status_code != 200:
            raise PanelError(r.text)
        return r.json()


@pytest.fixture
def panel(user):
    return LocalPanel(Client(app), user.agent().token)


def run(fake, panel):
    client = b.Broker("boa", fake.url, 5)
    try:
        return worker.synchronize(client, panel, panel.heartbeat("ok")["since"], client.asset_names(),
                                  lambda _: None)
    finally:
        client.close()


def test_full_import_incremental_and_no_duplicates(user, fake, panel):
    fake.history = [pos(i, age=60_000 * (i + 1)) for i in range(250)]
    assert run(fake, panel) == (250, 0)
    d = user.get("/api/dashboard?period=all").json()
    assert d["balance"]["total"] == 1234.56 and d["summary"]["net"] == 2000
    t = user.get("/api/trades?period=all").json()["items"][0]
    assert (t["asset"], t["direction"], t["is_otc"], t["returned"]) == ("EURUSD-OTC", "up", True, 18)
    assert run(fake, panel) == (0, 0)
    fake.history.insert(0, pos("nova", net=-10.0, age=1000, close_reason="loose"))
    assert run(fake, panel) == (1, 0)
    assert user.get("/api/connections/iqoption").json()["trades_imported"] == 251


def test_incremental_stops_at_old_pages(fake, panel):
    old = 10 * 86_400_000
    fake.history = [pos(i, age=old + i * 60_000) for i in range(450)]
    run(fake, panel)
    fake.sent.clear()
    run(fake, panel)
    pages = [m for m in fake.sent[1:] if m["msg"]["name"] == "portfolio.get-history-positions"
             and m["msg"]["body"]["instrument_types"] == ["turbo-option"]]
    assert len(pages) == 1


def test_demo_is_never_requested_or_imported(user, fake, panel):
    fake.history = [pos(1), pos(2, balance=DEMO_ID), pos(3, user_balance_id=None)]
    assert run(fake, panel) == (1, 2)
    assert user.get("/api/connections/iqoption").json()["rejected_count"] == 2
    assert str(DEMO_ID) not in json.dumps(fake.sent)
    fake.balances = fake.balances[:1]
    with pytest.raises(b.NoRealAccount):
        run(fake, panel)


def test_connector_only_sends_read_messages(fake, panel):
    fake.open = [pos("a", status="open", close_time=None)]
    run(fake, panel)
    names = {m["msg"]["name"] for m in fake.sent if m["name"] == "sendMessage"}
    assert names <= b.READ_ONLY and {m["name"] for m in fake.sent} == {"ssid", "sendMessage"}
    client = b.Broker("boa", fake.url, 5)
    for forbidden in ("binary-options.open-option", "digital-options.place-digital-option",
                      "internal-billing.reset-training-balance"):
        with pytest.raises(PermissionError):
            client.query(forbidden, "1.0", {})
    client.close()


def test_unknown_format_imports_nothing(user, fake, panel):
    fake.history = [{"novo": "formato", "user_balance_id": REAL_ID}]
    with pytest.raises(b.UnexpectedFormat):
        run(fake, panel)
    assert user.get("/api/connections/iqoption").json()["trades_imported"] == 0


def wait_for(check, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(0.05)
    return False


def test_worker_reconnects_and_stops(user, fake, panel, monkeypatch):
    monkeypatch.setattr(worker.Worker, "_pause", lambda self, s: self._halt.wait(0.1))
    fake.history, fake.drop = [pos(1)], 2  # a conexão cai duas vezes no meio da leitura
    log = []
    w = worker.Worker(panel, "boa", lambda k, t: log.append(k), lambda s: b.Broker(s, fake.url, 5))
    w.start()
    assert wait_for(lambda: "ok" in log)
    assert log.count("error") == 2
    w.stop()
    w.join(5)
    c = user.get("/api/connections/iqoption").json()
    assert c["trades_imported"] == 1 and c["status"] == "offline"
    kinds = [n["kind"] for n in user.get("/api/notifications").json()["items"]]
    assert "sync_error" in kinds and "connected" in kinds


def test_worker_reports_expired_session(user, fake, panel):
    log = []
    w = worker.Worker(panel, "vencida", lambda k, t: log.append(k), lambda s: b.Broker(s, fake.url, 5))
    w.start()
    w.join(10)
    assert log[-1] == "expired"
    assert user.get("/api/connections/iqoption").json()["status"] == "session_expired"


def test_one_refusal_does_not_ask_for_login(user, fake, panel, monkeypatch):
    monkeypatch.setattr(worker.Worker, "_pause", lambda self, s: self._halt.wait(0.1))
    log, sessions = [], iter(["vencida"])  # só a primeira conexão é recusada
    w = worker.Worker(panel, "boa", lambda k, t: log.append(k),
                      lambda s: b.Broker(next(sessions, s), fake.url, 5))
    w.start()
    assert wait_for(lambda: "ok" in log)
    w.stop()
    w.join(5)
    assert "expired" not in log


# ---------- login ----------

@pytest.mark.parametrize("answer,expected", [
    ((200, {}, "abc"), "abc"), ((401, {"code": "invalid_credentials"}, None), b.LoginRejected),
    ((403, {"code": "captcha"}, None), b.LoginRejected), ((429, {}, None), b.LoginRejected),
    ((503, {}, None), b.BrokerError), ((200, {"code": "verify", "token": "t"}, None), b.CodeRequired),
])
def test_login_outcomes(monkeypatch, answer, expected):
    monkeypatch.setattr(b, "_post", lambda *_: answer)
    if isinstance(expected, str):
        assert b.login("a", "b") == expected
    else:
        with pytest.raises(expected):
            b.login("a", "b")


# ---------- conversão ----------

@pytest.mark.parametrize("change,net", [
    ({}, "8.0"), ({"pnl_net": 8.0}, "8.0"), ({"pnl_realized": 18.0}, "8.0"),
    ({"pnl_realized": None}, "8.0"),
    ({"close_profit": 0, "pnl_realized": -10, "close_reason": "loose"}, "-10.0"),
    ({"close_profit": 10, "pnl_realized": 0, "close_reason": "equal"}, "0.0"),
    ({"close_reason": "default", "close_profit": 0, "pnl_realized": -3.5}, "-3.5"),
])
def test_net_result(change, net):
    row = normalize.position(pos(1) | change, "turbo-option", "777", {}, is_open=False)
    assert float(row["net_pnl"]) == float(net)


@pytest.mark.parametrize("change", [
    {"pnl_realized": 5.0}, {"pnl_net": -10.0}, {"close_profit": None, "pnl_realized": None},
    {"invest": None}, {"open_time": None}, {"status": "open"}, {"user_balance_id": DEMO_ID},
])
def test_inconsistent_records_are_rejected(change):
    with pytest.raises(normalize.Rejected):
        normalize.position(pos(1) | change, "turbo-option", "777", {}, is_open=False)


def test_margin_instruments_use_net_pnl_and_fees():
    row = normalize.position(pos(1) | {"pnl_net": 4.5, "pnl_realized": 5, "commission": 0.5, "type": "short",
                                       "raw_event": {}}, "cfd", "777", {76: "Apple"}, is_open=False)
    assert (row["net_pnl"], row["fees"], row["direction"], row["is_otc"]) == ("4.5", "0.5", "down", False)


def test_panel_url_must_be_https():
    assert check_url("https://x.com/") == "https://x.com"
    with pytest.raises(PanelError):
        check_url("http://x.com")


def test_download_links_one_account_once(make, anon):
    a, b = make(), make()
    assert a.get("/api/connector/download").json()["detail"]["code"] == "risk_required"
    a.accept("risk")
    z = zipfile.ZipFile(io.BytesIO(a.get("/api/connector/download").content))
    body = {"code": z.read("conector-iqoption/vinculo.txt").decode(), "device_name": "PC"}
    assert len(body["code"]) == 32
    assert anon.post("/api/agent/pair", json=body).status_code == 200
    assert anon.post("/api/agent/pair", json=body).status_code == 400  # uso único
    assert a.get("/api/connections/iqoption").json()["device"]["name"] == "PC"
    assert b.get("/api/connections/iqoption").json()["device"] is None


def test_included_code_is_read_once(tmp_path, monkeypatch):
    from conector import __main__ as window
    (tmp_path / "conector").mkdir()
    file = tmp_path / "vinculo.txt"
    file.write_text("CODIGO\n", encoding="utf-8")
    monkeypatch.setattr(window, "__file__", str(tmp_path / "conector" / "__main__.py"))
    monkeypatch.setattr("sys.argv", ["conector", "https://outro.exemplo"])
    assert window.included_code() == "" and file.exists()  # o código vale só para o painel de origem
    monkeypatch.setattr("sys.argv", ["conector"])
    assert window.included_code() == "CODIGO" and not file.exists() and window.included_code() == ""


def test_download_has_no_tests(user):
    user.accept("risk")
    z = zipfile.ZipFile(io.BytesIO(user.get("/api/connector/download").content))
    names = z.namelist()
    for name in ("iniciar.py", "iniciar.bat", "requirements-bandeja.txt", "conector/broker.py",
                 "conector/icone.ico"):
        assert f"conector-iqoption/{name}" in names
    assert z.read("conector-iqoption/servidor.txt") == b"http://testserver"
    assert not any("test" in n or ".venv" in n for n in names)


def test_only_one_instance(tmp_path):
    from conector.instance import Instance
    first = Instance(tmp_path)
    assert first.first and not first.asked_to_show()
    assert not Instance(tmp_path).first
    assert first.asked_to_show() and not first.asked_to_show()  # a segunda só pede para mostrar a primeira
    first.close()
    assert Instance(tmp_path).first


def test_tray_icon_needs_no_native_library():
    from conector.tray import Image
    out = io.BytesIO()
    Image().save(out, format="ICO")
    assert out.getvalue()[:4] == b"\x00\x00\x01\x00"


def test_autostart_opens_through_the_launcher(monkeypatch):
    from conector import autostart
    monkeypatch.setattr("sys.argv", ["conector", "https://painel.exemplo"])
    line = autostart.command()
    assert "pythonw.exe" in line and "iniciar.py" in line and line.endswith("https://painel.exemplo")


@pytest.mark.skipif(os.name != "nt", reason="regra só do Windows")
def test_launcher_installs_pure_python_and_keeps_old_copy_on_failure(tmp_path, monkeypatch):
    import iniciar
    calls = []
    monkeypatch.setattr(iniciar, "LIBS", tmp_path / "bibliotecas")

    def pip(python, *args):
        calls.append(args)
        Path(args[args.index("--target") + 1]).mkdir(exist_ok=True)
    monkeypatch.setattr(iniciar, "pip", pip)
    iniciar.prepare()
    iniciar.prepare()  # nada mudou: não reinstala
    assert len(calls) == 2 and all("--only-binary=:all:" in c and "any" in c for c in calls)

    def offline(*_):
        raise OSError
    monkeypatch.setattr(iniciar, "pip", offline)
    (iniciar.LIBS / "ok").write_text("versão antiga", encoding="utf-8")
    with pytest.raises(OSError):
        iniciar.prepare()
    assert (iniciar.LIBS / "ok").exists()
