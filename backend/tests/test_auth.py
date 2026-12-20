from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app import emailer
from app.config import Settings
from app.models import EmailToken, User, UserSession, now
from app.security import digest

from .conftest import CONSENT, PASSWORD, last_token


def test_register_verify_login_logout(anon):
    anon.register(verify=False)
    assert anon.login().json()["detail"]["code"] == "email_not_verified"
    token = last_token("confirmar-email")
    assert anon.post("/api/auth/verify-email", json={"token": token}).status_code == 200
    assert anon.post("/api/auth/verify-email", json={"token": token}).status_code == 400  # uso único
    r = anon.login()
    cookie = r.headers["set-cookie"]
    assert "HttpOnly" in cookie and "samesite=lax" in cookie.lower()
    assert anon.get("/api/auth/me").json()["email"] == anon.email
    stolen = anon.cookies["sid"]
    assert anon.post("/api/auth/logout").status_code == 204
    anon.cookies.set("sid", stolen)
    assert anon.get("/api/auth/me").status_code == 401  # revogada no servidor, não só no navegador


def test_password_is_hashed_and_tokens_are_not_stored(user, db):
    row = db.scalar(select(User))
    assert row.password_hash.startswith("$argon2id$") and PASSWORD not in row.password_hash
    assert db.scalar(select(UserSession)).token_hash != user.cookies["sid"]


def test_registration_does_not_reveal_accounts(user, anon):
    body = {"name": "Outra", "email": user.email, "password": PASSWORD, **CONSENT}
    a = anon.post("/api/auth/register", json=body)
    b = anon.post("/api/auth/register", json=body | {"email": "novo@exemplo.com"})
    assert (a.status_code, a.json()) == (b.status_code, b.json())
    r1 = anon.post("/api/auth/forgot-password", json={"email": user.email})
    r2 = anon.post("/api/auth/forgot-password", json={"email": "ninguem@exemplo.com"})
    assert r1.json() == r2.json()


def test_unverified_email_cannot_be_hijacked(anon):
    """Atacante cadastra o e-mail da vítima; a vítima se cadastra depois e confirma."""
    anon.post("/api/auth/register", json={"name": "Atacante", "email": "v@exemplo.com",
                                          "password": "senha-do-Atacante9", **CONSENT})
    old = last_token("confirmar-email")
    anon.register(email="v@exemplo.com")
    assert anon.login("senha-do-Atacante9").status_code == 401
    assert anon.post("/api/auth/verify-email", json={"token": old}).status_code == 400


def test_password_reset_revokes_sessions(user, anon):
    anon.post("/api/auth/forgot-password", json={"email": user.email})
    token = last_token("redefinir-senha")
    new = "outra-Senha-77"
    assert anon.post("/api/auth/reset-password", json={"token": token, "password": new}).status_code == 200
    assert anon.post("/api/auth/reset-password", json={"token": token, "password": new}).status_code == 400
    assert user.get("/api/auth/me").status_code == 401
    assert user.login().status_code == 401
    assert user.login(new).status_code == 200


def test_expired_links_are_refused(user, anon, db):
    anon.post("/api/auth/forgot-password", json={"email": user.email})
    db.execute(update(EmailToken).values(expires_at=now() - timedelta(minutes=1)))
    db.commit()
    r = anon.post("/api/auth/reset-password",
                  json={"token": last_token("redefinir-senha"), "password": "outra-Senha-77"})
    assert r.status_code == 400


def test_expired_session(user, db):
    db.execute(update(UserSession).values(expires_at=now() - timedelta(minutes=1)))
    db.commit()
    assert user.get("/api/auth/me").status_code == 401


def test_change_password_keeps_only_current_session(user, anon):
    anon.email = user.email
    anon.login()
    body = {"current_password": "errada", "new_password": "outra-Senha-77"}
    assert user.post("/api/auth/change-password", json=body).status_code == 400
    assert user.post("/api/auth/change-password",
                     json=body | {"current_password": PASSWORD}).status_code == 200
    assert user.get("/api/auth/me").status_code == 200
    assert anon.get("/api/auth/me").status_code == 401


def test_session_management(user, anon):
    anon.email = user.email
    anon.login()
    rows = user.get("/api/auth/sessions").json()
    other = next(r for r in rows if not r["current"])
    assert user.delete(f"/api/auth/sessions/{other['id']}").status_code == 204
    assert anon.get("/api/auth/me").status_code == 401


def test_login_rate_limit(user, anon):
    anon.email = user.email
    codes = [anon.login("errada").status_code for _ in range(8)]
    assert codes[:6] == [401] * 6 and codes[6:] == [429] * 2
    assert anon.login().status_code == 429  # nem a senha certa passa durante o bloqueio


def test_csrf_and_origin(user):
    del user.headers["X-CSRF-Token"]
    assert user.post("/api/auth/logout").json()["detail"]["code"] == "csrf"
    r = user.post("/api/auth/login", json={}, headers={"Origin": "https://malicioso.example"})
    assert r.json()["detail"]["code"] == "origin"


@pytest.mark.parametrize("change", [{"email": "x"}, {"name": " "}, {"password": "curta"},
                                    {"password": "aaaaaaaaaaaa"}])
def test_form_validation_never_echoes_password(anon, change):
    body = {"name": "Nome", "email": "a@exemplo.com", "password": PASSWORD, **CONSENT} | change
    r = anon.post("/api/auth/register", json=body)
    assert r.status_code == 422 and body["password"] not in r.text
    assert not emailer.test_outbox


def test_delete_account(user, anon, db):
    agent = user.agent()
    assert user.post("/api/account/delete", json={"password": "errada"}).status_code == 400
    assert user.post("/api/account/delete", json={"password": PASSWORD}).status_code == 204
    assert user.get("/api/auth/me").status_code == 401
    assert agent.beat().status_code == 401
    assert db.scalar(select(User)) is None


def test_security_headers(anon):
    h = anon.get("/api/health").headers
    assert h["x-frame-options"] == "DENY" and "script-src 'self'" in h["content-security-policy"]


def test_production_requires_https():
    with pytest.raises(ValueError, match="https"):
        Settings(env="production", app_url="http://x.com", _env_file=None)
    ok = Settings(env="production", app_url="https://x.com", _env_file=None)
    assert ok.cookie_name == "__Host-sid" and ok.secure and ok.require_email_verification


def test_production_without_email_provider_blocks_signup(anon, db, monkeypatch):
    s = Settings(env="production", app_url="https://x.com", _env_file=None)
    for module in ("app.emailer", "app.routers.auth"):
        monkeypatch.setattr(f"{module}.get_settings", lambda: s)
    r = anon.post("/api/auth/register", json={"name": "Pessoa", "email": "pessoa@exemplo.com",
                                                  "password": PASSWORD, **CONSENT})
    assert r.status_code == 503 and r.json()["detail"]["code"] == "email_unavailable"
    assert db.scalar(select(User)) is None


def _invited(monkeypatch, *codes, hours=1):
    until = int((now() + timedelta(hours=hours)).timestamp())
    s = Settings(env="test", app_url="http://testserver", _env_file=None,
                 invites=",".join(f"{digest(c)}:{until}" for c in codes))
    monkeypatch.setattr("app.routers.auth.get_settings", lambda: s)


def _join(client, email, code, password=PASSWORD):
    client.email = email
    return client.post("/api/auth/register", json={"name": "Convidada", "email": email,
                                                   "password": password, "invite": code, **CONSENT})


def test_invite_gives_access_once_without_email(make, db, monkeypatch):
    _invited(monkeypatch, "convite-de-teste-1")
    a, b = make(verify=False), make(verify=False)
    sent = len(emailer.test_outbox)
    assert _join(a, "dona@exemplo.com", "convite-errado").json()["detail"]["code"] == "invalid_invite"
    r = _join(a, "dona@exemplo.com", "convite-de-teste-1")
    assert r.status_code == 202 and r.json()["verification_required"] is False
    assert a.login().status_code == 200 and a.get("/api/dashboard").status_code == 200
    assert _join(b, "outra@exemplo.com", "convite-de-teste-1").status_code == 400
    row = db.scalar(select(User).where(User.email == "dona@exemplo.com"))
    assert row.invited_at and row.email_verified_at is None and len(emailer.test_outbox) == sent


def test_expired_invite_and_taken_email(user, make, monkeypatch):
    a = make(verify=False)
    _invited(monkeypatch, "c1", hours=-1)
    assert _join(a, "x@exemplo.com", "c1").status_code == 400
    _invited(monkeypatch, "c2")
    assert _join(a, user.email, "c2").status_code == 409
    assert _join(a, "x@exemplo.com", "c2").status_code == 202  # a recusa não gastou o convite


def test_public_signup_cannot_take_over_invited_account(make, anon, monkeypatch):
    _invited(monkeypatch, "c3")
    a = make(verify=False)
    assert _join(a, "dona@exemplo.com", "c3").status_code == 202
    attack = {"name": "Atacante", "email": "dona@exemplo.com", "password": "senha-do-Atacante9", **CONSENT}
    assert anon.post("/api/auth/register", json=attack).status_code == 202
    anon.email = "dona@exemplo.com"
    assert anon.login("senha-do-Atacante9").status_code == 401 and a.login().status_code == 200


def test_public_signup_still_requires_confirmation(anon, monkeypatch):
    _invited(monkeypatch, "c4")
    anon.register(verify=False)
    assert anon.login().json()["detail"]["code"] == "email_not_verified"


def test_invited_person_is_not_blocked_by_network_limit(make, monkeypatch):
    _invited(monkeypatch, "c5")
    a = make(verify=False)
    codes = [_join(a, "dona@exemplo.com", "errado").status_code for _ in range(11)]
    assert codes[-1] == 429
    assert _join(a, "dona@exemplo.com", "c5").status_code == 202
