"""Aplicativo para Windows: vínculo, login e atualização, com painel e corretora simulados."""
import hashlib

import pytest
from conector.broker import CodeRequired, LoginRejected
from conector.panel import Revoked
from painel_desktop import controller as c, updates

URL = "https://painel.exemplo"


class FakeWorker:
    def __init__(self, panel, ssid, on_status):
        self.ssid, self.on_status, self.alive = ssid, on_status, False

    def start(self):
        self.alive = True

    def is_alive(self):
        return self.alive

    def stop(self):
        self.alive = False

    def join(self, seconds):
        pass


@pytest.fixture
def vault(monkeypatch):
    data = {}
    monkeypatch.setattr(c, "load", data.get)

    def store(key, value):
        data.pop(key, None)
        if value is not None:
            data[key] = value
        return True
    monkeypatch.setattr(c, "store", store)
    monkeypatch.setattr(c, "Worker", FakeWorker)
    monkeypatch.setattr(c.Panel, "pair", lambda self, code, name: "token-" + code)
    return data


def test_pair_login_and_reopen(vault, monkeypatch):
    monkeypatch.setattr(c, "login", lambda e, p: "ssid")
    app = c.Controller(URL)
    app.pair("A")
    assert app.state()["screen"] == "blocked" and not vault  # sem a trava, nada acontece
    app.activate()
    assert app.state()["screen"] == "pairing"
    app.pair("A")
    app.login(" eu@exemplo.com ", "segredo")
    assert app.active() and app.state()["screen"] == "active" and app._credentials is None
    assert vault == {f"token:{URL}": "token-A", f"sessao:{URL}": "ssid"}  # a senha não é guardada
    app.close()
    again = c.Controller(URL)
    again.activate()
    assert again.active() and again.worker.ssid == "ssid"  # reabrir não pede código nem login


def test_new_pairing_drops_previous_broker_session(vault):
    vault.update({f"token:{URL}": "antigo", f"sessao:{URL}": "de-outra-pessoa"})
    app = c.Controller(URL)
    app.activate()
    old = app.worker
    app.pair("B")
    assert not old.alive and not app.active() and vault == {f"token:{URL}": "token-B"}
    old.on_status("ok", "atrasado")
    assert app.status != "atrasado"


def test_rejected_login_two_factor_and_expiry(vault, monkeypatch):
    vault[f"token:{URL}"] = "t"
    app = c.Controller(URL)
    app.activate()

    def refuse(e, p):
        raise LoginRejected("Incorretos.")
    monkeypatch.setattr(c, "login", refuse)
    app.login("eu@exemplo.com", "x")
    assert app.state() == {"screen": "login", "status": "Incorretos.", "busy": False}
    assert app._credentials is None

    def needs_code(e, p, token=None):
        if not token:
            raise CodeRequired("t0")
        return "ssid"
    monkeypatch.setattr(c, "login", needs_code)
    monkeypatch.setattr(c, "confirm_code", lambda token, code: token + code)
    app.login("eu@exemplo.com", "x")
    assert app.screen == "code"
    app.confirm("1")
    assert app.active() and app._credentials is None
    app.worker.on_status("expired", "Expirou.")
    assert app.screen == "login" and f"sessao:{URL}" not in vault and f"token:{URL}" in vault


def test_unlinked_by_panel_clears_access(vault, monkeypatch):
    vault[f"token:{URL}"] = "t"

    def revoked(self, event):
        raise Revoked
    monkeypatch.setattr(c.Panel, "heartbeat", revoked)
    app = c.Controller(URL)
    app.activate()
    app.beat()
    assert app.screen == "pairing" and not vault


class Response:
    def __init__(self, data=None, content=b"", status=200):
        self.status_code, self._data, self.content = status, data, content

    def json(self):
        if self._data is None:
            raise ValueError
        return self._data

    def raise_for_status(self):
        pass

    def iter_content(self, size):
        yield self.content

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


def test_update_check_and_integrity(monkeypatch, tmp_path):
    monkeypatch.setattr(updates, "VERSION", "1.9.0")
    monkeypatch.setattr(updates.tempfile, "mkdtemp", lambda prefix: str(tmp_path))
    info = {"version": "1.10.0", "size": 4, "sha256": hashlib.sha256(b"novo").hexdigest()}
    monkeypatch.setattr(updates.requests, "get", lambda *a, **k: Response(info, b"novo"))
    assert updates.check(URL) == info
    assert updates.download(URL, info).read_bytes() == b"novo"
    monkeypatch.setattr(updates.requests, "get", lambda *a, **k: Response(content=b"ruim"))
    with pytest.raises(updates.UpdateError, match="não confere"):
        updates.download(URL, info)
    assert not list(tmp_path.iterdir())
    for bad in (None, {}, info | {"version": "1.10"}, info | {"size": 10**9}, info | {"sha256": "x"}):
        monkeypatch.setattr(updates.requests, "get", lambda *a, _b=bad, **k: Response(_b))
        with pytest.raises(updates.UpdateError):
            updates.check(URL)
    monkeypatch.setattr(updates.requests, "get", lambda *a, **k: Response(info | {"version": "1.9.0"}))
    assert updates.check(URL) is None
