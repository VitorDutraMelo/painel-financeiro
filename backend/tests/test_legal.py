"""Aceite dos documentos, aviso de risco, convites pelo painel e renovação da sessão."""
from datetime import timedelta

import pytest
from sqlalchemy import delete, select, update

from app.legal import VERSIONS
from app.models import Acceptance, Invite, User, UserSession, now

from .conftest import CONSENT, PASSWORD, ROOT, trade

BODY = {"name": "Pessoa", "email": "nova@exemplo.com", "password": PASSWORD}


def put(db, query):
    db.execute(query)
    db.commit()  # no banco da Cloudflare, uma transação aberta bloquearia a própria API


def rows(db, query):
    found = db.execute(query).all()
    db.commit()
    return found


def _code(r):
    return r.json()["detail"]["code"]


@pytest.mark.parametrize("change", [{"adult": False}, {"adult": None}, {"terms_version": None}])
def test_signup_requires_terms_and_age(anon, db, change):
    body = {k: v for k, v in (BODY | CONSENT | change).items() if v is not None}
    assert anon.post("/api/auth/register", json=body).status_code == 422
    assert not rows(db, select(User.id))


def test_signup_refuses_old_version_and_records_current(anon, user, db):
    old = anon.post("/api/auth/register", json=BODY | CONSENT | {"terms_version": "2020-01-01"})
    assert old.status_code == 409 and _code(old) == "terms_outdated"
    assert rows(db, select(Acceptance.kind, Acceptance.version)) == [("terms", VERSIONS["terms"])]
    docs = user.get("/api/auth/me").json()["documents"]
    assert docs["terms"]["accepted_at"] and docs["risk"]["accepted_at"] is None


def test_existing_user_must_accept_but_connector_keeps_syncing(user, db):
    agent = user.agent()
    put(db, delete(Acceptance))  # como uma conta criada antes dos Termos
    for path in ("dashboard", "trades", "connection", "risk", "reports?format=csv", "notifications"):
        r = user.get(f"/api/{path}")
        assert r.status_code == 403 and _code(r) == "terms_required", path
    assert user.get("/api/auth/me").json()["documents"]["terms"]["accepted_at"] is None
    assert agent.beat().status_code == 200 and agent.sync([trade(1)]).status_code == 200
    # Quem não aceita continua dono dos dados: exporta, desvincula e sai.
    assert user.get("/api/account/export").status_code == 200
    assert user.accept("terms", "2020-01-01").status_code == 409
    assert user.accept("terms").status_code == 200 and user.accept("terms").status_code == 200
    assert user.get("/api/dashboard").json()["summary"]["trades"] == 1


def test_refusing_terms_allows_disconnect_and_delete(user, db):
    user.agent()
    put(db, delete(Acceptance))
    assert user.delete("/api/connection?erase=true").status_code == 204
    assert user.post("/api/account/delete", json={"password": PASSWORD}).status_code == 204


def test_pairing_requires_risk_notice(user):
    r = user.post("/api/connection/pairing-code")
    assert r.status_code == 403 and _code(r) == "risk_required"
    assert user.accept("risk").json()["documents"]["risk"]["accepted_at"]
    assert user.post("/api/connection/pairing-code").status_code == 200
    assert {a["documento"] for a in user.get("/api/account/export").json()["aceites"]} == {"terms", "risk"}


def test_acceptance_belongs_to_one_user(make):
    a, b = make(), make()
    a.accept("risk")
    assert b.post("/api/connection/pairing-code").status_code == 403


def test_published_text_matches_server_version():
    for kind, name in {"terms": "termos", "risk": "risco"}.items():
        first = (ROOT / f"frontend/src/legal/{name}.md").read_text(encoding="utf-8").splitlines()[0]
        assert first == f"versao: {VERSIONS[kind]}"


# ---------- convites ----------

@pytest.fixture
def admin(make, db):
    client = make()
    put(db, update(User).values(is_admin=True))
    return client


def test_admin_invites_do_not_cancel_each_other(admin, make, anon):
    links = [admin.post("/api/invites", json={"label": f"Amigo {i}"}).json()["link"] for i in range(2)]
    for i, link in enumerate(links):
        code = link.split("#convite=")[1]
        body = BODY | CONSENT | {"email": f"amigo{i}@exemplo.com", "invite": code}
        assert anon.post("/api/auth/register", json=body).status_code == 202
        again = anon.post("/api/auth/register", json=body | {"email": "outro@exemplo.com"})
        assert _code(again) == "invalid_invite"
        anon.email = body["email"]
        assert anon.login().status_code == 200 and anon.get("/api/dashboard").status_code == 200
        assert anon.get("/api/auth/me").json()["is_admin"] is False
        assert anon.post("/api/invites", json={"label": "x"}).status_code == 403
    listed = admin.get("/api/invites").json()
    assert [r["status"] for r in listed] == ["used", "used"]
    assert "exemplo.com" not in str(listed) and "link" not in listed[0]  # não diz quem usou


def test_invite_cancelled_or_expired_does_not_work(admin, anon, db):
    made = [admin.post("/api/invites", json={"label": "A"}).json() for _ in range(2)]
    assert admin.delete(f"/api/invites/{made[0]['id']}").status_code == 204
    put(db, update(Invite).values(expires_at=now() - timedelta(minutes=1)))
    for m in made:
        r = anon.post("/api/auth/register", json=BODY | CONSENT | {"invite": m["link"].split("=")[1]})
        assert _code(r) == "invalid_invite"
    assert [r["status"] for r in admin.get("/api/invites").json()] == ["expired"]


def test_invites_of_another_admin_are_private(make, db):
    a, b = make(), make()
    put(db, update(User).values(is_admin=True))
    made = a.post("/api/invites", json={"label": "Da A"}).json()
    assert b.get("/api/invites").json() == []
    assert b.delete(f"/api/invites/{made['id']}").status_code == 404


def test_open_invites_are_limited(admin):
    codes = [admin.post("/api/invites", json={"label": "x"}).status_code for _ in range(21)]
    assert codes[:20] == [201] * 20 and codes[20] == 409


def test_public_signup_never_becomes_admin(user):
    assert user.get("/api/auth/me").json()["is_admin"] is False


# ---------- sessão ----------

def test_session_is_renewed_up_to_the_limit(user, db):
    assert "set-cookie" not in user.get("/api/auth/me").headers  # recém-criada
    put(db, update(UserSession).values(expires_at=now() + timedelta(days=3)))
    cookie = user.get("/api/auth/me").headers["set-cookie"]
    assert "HttpOnly" in cookie and "Max-Age=2592000" in cookie
    assert rows(db, select(UserSession.expires_at))[0][0] > now() + timedelta(days=29)
    put(db, update(UserSession).values(created_at=now() - timedelta(days=179),
                                        expires_at=now() + timedelta(hours=2)))
    user.get("/api/auth/me")
    assert rows(db, select(UserSession.expires_at))[0][0] < now() + timedelta(days=2)
