"""Envio de e-mails com o provedor simulado na rede; nenhuma mensagem sai daqui."""
import json
import re
import smtplib

import httpx
import pytest
from sqlalchemy import func, select

from app import emailer
from app.config import Settings
from app.models import User

from .conftest import CONSENT, PASSWORD

BODY = {"name": "Visite golpe.com", "email": "novo@exemplo.com", "password": PASSWORD, **CONSENT}


@pytest.fixture
def brevo(monkeypatch):
    """Sistema configurado com o Brevo. `replies` define as próximas respostas."""
    class Fake:
        replies: list = []
        calls: list = []

        def post(self, url, **kw):
            self.calls.append((url, kw))
            reply = self.replies.pop(0) if self.replies else (201, {"messageId": "<1@brevo>"})
            if isinstance(reply, Exception):
                raise reply
            return httpx.Response(reply[0], json=reply[1])

        @property
        def link(self):
            page = self.calls[-1][1]["json"]["htmlContent"]
            return re.search(r'href="([^"]+)"', page).group(1)

    fake = Fake()
    fake.replies, fake.calls = [], []
    settings = Settings(env="development", app_url="https://painel.exemplo", brevo_api_key="chave-secreta",
                        email_from="nao-responda@painel.exemplo", _env_file=None)
    monkeypatch.setattr(emailer, "get_settings", lambda: settings)
    monkeypatch.setattr("app.routers.auth.get_settings", lambda: settings)
    monkeypatch.setattr(emailer.net, "post", fake.post)
    monkeypatch.setattr(emailer, "RETRY_WAITS", (0, 0))
    monkeypatch.setattr(emailer, "_down_until", 0.0)
    fake.settings = settings
    return fake


def token(link):
    return link.split("#token=")[1]


def test_full_flow_with_real_links(anon, brevo):
    assert anon.post("/api/auth/register", json=BODY).status_code == 202
    url, kw = brevo.calls[0]
    assert url == "https://api.brevo.com/v3/smtp/email" and kw["headers"]["api-key"] == "chave-secreta"
    assert kw["json"]["to"] == [{"email": BODY["email"]}]
    first = brevo.link
    assert first.startswith("https://painel.exemplo/confirmar-email#token=")

    assert anon.post("/api/auth/resend-verification", json={"email": BODY["email"]}).status_code == 202
    second = brevo.link
    assert anon.post("/api/auth/verify-email", json={"token": token(first)}).status_code == 400
    assert anon.post("/api/auth/verify-email", json={"token": token(second)}).status_code == 200

    anon.post("/api/auth/forgot-password", json={"email": BODY["email"]})
    assert brevo.link.startswith("https://painel.exemplo/redefinir-senha#token=")
    new = {"token": token(brevo.link), "password": "outra-Senha-77"}
    assert anon.post("/api/auth/reset-password", json=new).status_code == 200
    anon.email = BODY["email"]
    assert anon.login("outra-Senha-77").status_code == 200


def test_user_text_never_goes_into_the_message(anon, brevo):
    anon.post("/api/auth/register", json=BODY)
    assert "golpe" not in json.dumps(brevo.calls[0][1]["json"])


def test_temporary_failure_is_retried(anon, brevo):
    brevo.replies = [httpx.ConnectError("x"), (503, {})]
    assert anon.post("/api/auth/register", json=BODY).status_code == 202
    assert len(brevo.calls) == 3


def test_permanent_failure_is_reported_and_recovers(anon, brevo, monkeypatch, caplog, db):
    brevo.replies = [(401, {"code": "unauthorized", "message": "Key not found"})]
    r = anon.post("/api/auth/register", json=BODY)
    assert r.status_code == 502 and r.json()["detail"]["code"] == "email_failed"
    assert len(brevo.calls) == 1  # erro permanente não é repetido
    assert "brevo_401" in caplog.text
    assert "chave-secreta" not in caplog.text and BODY["email"] not in caplog.text
    # Com o provedor fora, conta existente e inexistente recebem a mesma resposta.
    same = [anon.post("/api/auth/forgot-password", json={"email": e})

            for e in (BODY["email"], "x@exemplo.com")]
    assert [x.status_code for x in same] == [503, 503] and same[0].json() == same[1].json()
    monkeypatch.setattr(emailer, "_down_until", 0.0)
    assert anon.post("/api/auth/register", json=BODY).status_code == 202
    assert db.scalar(select(func.count()).select_from(User)) == 1


def test_bad_recipient_does_not_stop_the_others(anon, brevo):
    brevo.replies = [(400, {"code": "invalid_parameter", "message": "email is not valid in to"})]
    assert anon.post("/api/auth/register", json=BODY).status_code == 502
    assert anon.post("/api/auth/register", json=BODY | {"email": "b@exemplo.com"}).status_code == 202


def test_without_provider_nothing_is_created(anon, brevo, db):
    brevo.settings.brevo_api_key = ""
    r = anon.post("/api/auth/register", json=BODY)
    assert r.status_code == 503 and r.json()["detail"]["code"] == "email_unavailable"
    assert db.scalar(select(func.count()).select_from(User)) == 0


def test_daily_limit_per_recipient(anon, brevo):
    codes = [anon.post("/api/auth/register", json=BODY).status_code for _ in range(9)]
    assert codes == [202] * 8 + [429]


def test_resend_limit(anon, brevo):
    codes = [anon.post("/api/auth/resend-verification", json={"email": "z@exemplo.com"}).status_code
             for _ in range(4)]
    assert codes == [202] * 3 + [429] and not brevo.calls


def test_smtp_alternative_requires_tls(brevo, monkeypatch):
    events = []

    class Server:
        def __init__(self, *a, **k): ...
        def __enter__(self): return self
        def __exit__(self, *a): ...
        def starttls(self, context): events.append(("tls", context.check_hostname))
        def login(self, *a): events.append("login")
        def send_message(self, msg): events.append(msg)

    monkeypatch.setattr(smtplib, "SMTP", Server)
    brevo.settings.brevo_api_key, brevo.settings.smtp_host, brevo.settings.smtp_user = "", "smtp.x", "u"
    emailer.send("a@exemplo.com", emailer.Mail("Assunto", "Texto", "Abrir", "https://x/#token=1", "Nota"))
    assert events[:2] == [("tls", True), "login"]
    assert "https://x/#token=1" in events[2].get_body(("plain",)).get_content()


def test_optional_verification_locally(anon, brevo, db):
    s = brevo.settings
    s.require_email_verification, s.brevo_api_key = False, ""
    r = anon.post("/api/auth/register", json=BODY)
    assert r.status_code == 202 and r.json()["verification_required"] is False
    anon.email = BODY["email"]
    assert anon.login().status_code == 200 and anon.get("/api/dashboard").status_code == 200
    assert not brevo.calls and db.scalar(select(User.email_verified_at)) is None
    # Não substitui a senha de quem já tem conta.
    again = anon.post("/api/auth/register", json=BODY | {"password": "outra-Senha-77"})
    assert again.status_code == 409 and anon.login().status_code == 200
    # Ao voltar a exigir, a conta sem confirmação deixa de entrar.
    s.require_email_verification = True
    assert anon.login().json()["detail"]["code"] == "email_not_verified"


@pytest.mark.parametrize("env,url", [("production", "https://x.com"), ("production", "https://localhost"),
                                     ("development", "http://painel.exemplo")])
def test_verification_is_mandatory_outside_localhost(env, url):
    with pytest.raises(ValueError, match="REQUIRE_EMAIL_VERIFICATION"):
        Settings(env=env, app_url=url, email_from="a@x.com", brevo_api_key="k",
                 require_email_verification=False, _env_file=None)
