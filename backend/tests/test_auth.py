from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app import emailer
from app.config import Settings
from app.models import EmailToken, User, UserSession, now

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


def _live(monkeypatch, **over):
    """Produção como está no ar: cadastro aberto e ainda sem provedor de e-mail."""
    s = Settings(env="production", app_url="https://x.com", _env_file=None, **over)
    for module in ("app.emailer", "app.routers.auth"):
        monkeypatch.setattr(f"{module}.get_settings", lambda: s)
    return s


def _join(client, email, password=PASSWORD):
    client.email = email
    return client.post("/api/auth/register", json={"name": "Pessoa", "email": email,
                                                   "password": password, **CONSENT})


def test_open_signup_without_email_provider(anon, db, monkeypatch):
    _live(monkeypatch)
    sent = len(emailer.test_outbox)
    r = _join(anon, "pessoa@exemplo.com")
    assert r.status_code == 202 and r.json()["verification_required"] is False
    row = db.scalar(select(User).where(User.email == "pessoa@exemplo.com"))
    assert row.invited_at and row.email_verified_at is None and not row.is_admin
    db.commit()
    assert anon.login().status_code == 200 and len(emailer.test_outbox) == sent
    forgot = anon.post("/api/auth/forgot-password", json={"email": "pessoa@exemplo.com"})
    assert forgot.status_code == 503 and forgot.json()["detail"]["code"] == "email_unavailable"


def test_open_signup_cannot_replace_an_account(user, anon, monkeypatch):
    _live(monkeypatch)
    r = _join(anon, user.email, "senha-do-Atacante9")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "email_taken"
    assert anon.login("senha-do-Atacante9").status_code == 401


def test_accounts_created_before_the_provider_keep_access(make, anon, monkeypatch):
    with monkeypatch.context() as m:
        _live(m)
        a = make(verify=False)
        assert _join(a, "antiga@exemplo.com").status_code == 202
    # Com o envio ativo: quem já tinha conta entra, ninguém a toma e as novas contas confirmam.
    assert a.login().status_code == 200
    assert _join(anon, "antiga@exemplo.com", "senha-do-Atacante9").status_code == 202
    assert anon.login("senha-do-Atacante9").status_code == 401
    assert _join(anon, "nova@exemplo.com").status_code == 202
    assert anon.login().json()["detail"]["code"] == "email_not_verified"


def test_signup_limits(make, monkeypatch):
    _live(monkeypatch, max_accounts=2)  # `make` já cria a primeira
    a = make(verify=False)
    assert _join(a, "a1@exemplo.com").status_code == 202
    full = _join(a, "a2@exemplo.com")
    assert full.status_code == 503 and full.json()["detail"]["code"] == "signup_full"
    codes = [_join(a, f"b{i}@exemplo.com").status_code for i in range(9)]
    assert codes[-1] == 429 and codes[0] == 503
