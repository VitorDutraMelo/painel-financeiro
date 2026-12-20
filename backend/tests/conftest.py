import os
import re
import socket
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "connector"))
sys.path.insert(0, str(ROOT / "desktop"))
PORT = 55439
_process = None

if "TEST_DATABASE_URL" not in os.environ:  # sem PostgreSQL externo: usa o local em WASM
    _process = subprocess.Popen(["node", str(ROOT / "scripts/devdb/server.mjs"), str(PORT)],
                                stdout=subprocess.DEVNULL)
    for _ in range(100):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", PORT)) == 0:
                break
        time.sleep(0.2)
    os.environ["TEST_DATABASE_URL"] = (
        f"postgresql://postgres:postgres@127.0.0.1:{PORT}/postgres?sslmode=disable")

os.environ.update(ENV="test", DATABASE_URL=os.environ["TEST_DATABASE_URL"], FX_ENABLED="false",
                  APP_URL="http://testserver", STATIC_DIR="/inexistente",
                  CONNECTOR_DIR=str(ROOT / "connector"))

from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from alembic import command  # noqa: E402
from app import emailer  # noqa: E402
from app.db import Base, SessionLocal  # noqa: E402
from app.legal import VERSIONS  # noqa: E402
from app.main import app  # noqa: E402

DURABLE = os.environ["DATABASE_URL"].startswith("durable:")
if DURABLE:  # mesmo adaptador usado na Cloudflare, com um armazenamento simulado
    from app.durable import bind
    from tests.fake_storage import FakeStorage
    engine = bind(FakeStorage())
else:
    from app.db import engine
PASSWORD = "senha-Forte-42"
CONSENT = {"terms_version": VERSIONS["terms"], "adult": True}


@pytest.fixture(scope="session", autouse=True)
def schema():
    if not DURABLE:
        command.upgrade(Config(str(ROOT / "backend/alembic.ini")), "head")
    yield
    engine.dispose()
    if _process:
        _process.terminate()


@pytest.fixture(autouse=True)
def clean(schema):
    with engine.begin() as c:
        for table in reversed(Base.metadata.sorted_tables):
            c.execute(table.delete())
    emailer.test_outbox.clear()


@pytest.fixture
def db():
    # Autocommit: no banco local em WASM, uma transação aberta bloquearia a própria API.
    bind = engine if DURABLE else engine.execution_options(isolation_level="AUTOCOMMIT")
    with SessionLocal(bind=bind) as session:
        yield session


def last_token(kind: str) -> str:
    return re.search(rf"{kind}#token=(\S+)", emailer.test_outbox[-1].get_content()).group(1)


class Client(TestClient):
    """Navegador simulado: guarda cookies e envia o token CSRF."""

    def register(self, email=None, verify=True):
        self.email = email or f"{uuid.uuid4().hex[:8]}@exemplo.com"
        r = self.post("/api/auth/register", json={"name": "Pessoa Teste", "email": self.email,
                                                  "password": PASSWORD, **CONSENT})
        assert r.status_code == 202, r.text
        if verify:
            assert self.post("/api/auth/verify-email",
                             json={"token": last_token("confirmar-email")}).status_code == 200
            self.login()
        return self

    def login(self, password=PASSWORD):
        r = self.post("/api/auth/login", json={"email": self.email, "password": password})
        if r.status_code == 200:
            self.headers["X-CSRF-Token"] = r.json()["csrf_token"]
        return r

    def accept(self, kind, version=None):
        return self.post("/api/auth/accept", json={"kind": kind, "adult": True,
                                                   "version": version or VERSIONS[kind]})

    def agent(self) -> "Agent":
        self.accept("risk")
        code = self.post("/api/connection/pairing-code").json()["code"]
        r = self.post("/api/agent/pair", json={"code": code, "device_name": "PC"})
        assert r.status_code == 200, r.text
        return Agent(r.json()["token"])


class Agent:
    def __init__(self, token, balance_id="777", currency="USD"):
        self.http = TestClient(app, headers={"Authorization": f"Bearer {token}"})
        self.token, self.balance_id, self.currency = token, balance_id, currency

    def beat(self, event="ok"):
        return self.http.post("/api/agent/heartbeat", json={"event": event})

    def sync(self, trades=(), available="1000", final=True, open_ids=(), **over):
        account = {"balance_type": 1, "balance_id": self.balance_id, "currency": self.currency,
                   "available": available, **over.pop("account", {})}
        body = {"account": account, "started_at": datetime.now(UTC).isoformat(),
                "trades": list(trades), "final": final, **over}
        if final:
            body["open_ids"] = None if open_ids is None else list(open_ids)
        return self.http.post("/api/agent/sync", json=body)


def trade(ext, net="8", invested="10", closed=None, asset="EURUSD-OTC", **kw):
    """Operação encerrada; com net=None, aberta."""
    closed = closed or datetime.now(UTC) - timedelta(seconds=5)
    row = {"balance_id": "777", "external_id": str(ext), "instrument_type": "turbo-option",
           "asset": asset, "direction": "up", "invested": invested, "is_otc": "OTC" in asset,
           "opened_at": (closed - timedelta(minutes=1)).isoformat()}
    if net is None:
        row["status"] = "open"
    else:
        row |= {"status": "closed", "closed_at": closed.isoformat(), "net_pnl": net,
                "returned": str(float(invested) + float(net))}
    return row | kw


@pytest.fixture
def make():
    return lambda **kw: Client(app).register(**kw)


@pytest.fixture
def user(make):
    return make()


@pytest.fixture
def anon():
    return Client(app)
