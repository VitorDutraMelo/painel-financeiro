"""Preenche um banco LOCAL com dados sintéticos para testes manuais da interface.

Uso: python -m tests.seed_local   (com a API rodando em http://localhost:8000)
Recusa qualquer endereço que não seja local.
"""
import json
import os
import random
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from app.brokers import ADAPTERS
from app.config import get_settings
from app.db import SessionLocal
from app.legal import VERSIONS
from app.models import Connection, RiskSettings, User
from app.security import hash_password

URL = os.environ.get("SEED_URL", "http://localhost:8000")
if httpx.URL(URL).host not in ("localhost", "127.0.0.1"):
    raise SystemExit("Dados sintéticos só podem ser usados localmente.")
if httpx.URL(get_settings().database_url).host not in ("localhost", "127.0.0.1"):
    raise SystemExit("O banco configurado não é local.")

random.seed(7)
root = Path(__file__).resolve().parents[2]
email, password = f"teste{secrets.randbelow(10**6)}@exemplo.com", secrets.token_urlsafe(12)
c = httpx.Client(base_url=URL, timeout=60)


def post(path, body, **kw):
    r = c.post(path, json=body, **kw)
    r.raise_for_status()
    return r.json() if r.content else None


# A conta de teste nasce confirmada direto no banco local: nenhum e-mail é enviado.
with SessionLocal() as db:
    user = User(id=uuid.uuid4(), name="Conta de Teste", email=email, password_hash=hash_password(password),
                email_verified_at=datetime.now(UTC), is_admin=True)
    db.add(user)
    db.flush()
    db.add_all([RiskSettings(user_id=user.id), *(Connection(user_id=user.id, broker=b) for b in ADAPTERS)])
    db.commit()
csrf = {"X-CSRF-Token": post("/api/auth/login", {"email": email, "password": password})["csrf_token"]}
post("/api/auth/accept", {"kind": "terms", "version": VERSIONS["terms"], "adult": True}, headers=csrf)
post("/api/auth/accept", {"kind": "risk", "version": VERSIONS["risk"], "adult": True}, headers=csrf)
code = post("/api/connection/pairing-code", {}, headers=csrf)["code"]
token = post("/api/agent/pair", {"code": code, "device_name": "PC de teste"})["token"]
auth = {"Authorization": f"Bearer {token}"}

ASSETS = [("EURUSD", False), ("GBPUSD", False), ("EURUSD-OTC", True), ("USDJPY", False), ("BTCUSD", False),
          ("GBPJPY-OTC", True), ("Apple", False), ("Gold", False), ("AUDCAD-OTC", True)]
TYPES = ["binary-option", "turbo-option", "digital-option"]
now, trades, total = datetime.now(UTC), [], 1000.0
for i in range(620):
    closed = now - timedelta(days=random.triangular(0, 190, 10), minutes=random.randint(2, 900))
    asset, otc = random.choice(ASSETS)
    invested = random.choice([5, 10, 10, 20, 25])
    net = random.choices([round(invested * 0.85, 2), -invested, 0], [56, 42, 2])[0]
    total += net
    trades.append({"balance_id": "41234567", "external_id": f"sintetico-{i}",
                   "instrument_type": random.choice(TYPES),
                   "asset": asset, "is_otc": otc, "direction": random.choice(["up", "down"]),
                   "invested": str(invested),
                   "returned": str(invested + net), "net_pnl": str(net), "status": "closed",
                   "opened_at": (closed - timedelta(seconds=random.choice([60, 300, 900]))).isoformat(),
                   "closed_at": closed.isoformat()})
trades.append({"balance_id": "41234567", "external_id": "sintetico-aberta", "instrument_type": "turbo-option",
               "asset": "EURUSD", "is_otc": False, "direction": "up", "invested": "20", "status": "open",
               "opened_at": (now - timedelta(minutes=1)).isoformat()})
for i in range(0, len(trades), 200):
    last = i + 200 >= len(trades)
    body = {"account": {"balance_type": 1, "balance_id": "41234567", "currency": "USD",
                        "available": f"{total - 20:.2f}"},
            "started_at": now.isoformat(), "trades": trades[i:i + 200], "final": last}
    if last:
        body["open_ids"] = [["turbo-option", "sintetico-aberta"]]
    post("/api/agent/sync", body, headers=auth)
post("/api/agent/heartbeat", {"event": "ok"}, headers=auth)
(root / ".devdata").mkdir(exist_ok=True)
(root / ".devdata/acesso-teste.json").write_text(json.dumps(
    {"email": email, "senha": password, "token_conector": token}), encoding="utf-8")
print(f"{len(trades)} operações sintéticas criadas. Acesso em .devdata/acesso-teste.json")
