"""Envio real de e-mails: API HTTPS do Brevo ou, como alternativa, qualquer servidor SMTP.

Sem provedor configurado nada é simulado: as rotas respondem que o envio está indisponível.
"""
import logging
import smtplib
import ssl
import time
from dataclasses import dataclass
from email.message import EmailMessage
from html import escape

import httpx

from .config import Settings, get_settings

log = logging.getLogger("uvicorn.error")
test_outbox: list[EmailMessage] = []  # usado somente com ENV=test

BREVO_URL = "https://api.brevo.com/v3/smtp/email"
RETRY_WAITS = (0.5, 1.5)
PAUSE = 60  # segundos sem novas tentativas depois de uma falha do provedor
_down_until = 0.0


class EmailError(Exception):
    """Falha no envio. `code` é seguro para logs; nunca contém destinatário nem conteúdo."""

    def __init__(self, code: str, *, retry: bool = False, provider_down: bool = True):
        super().__init__(code)
        self.code, self.retry, self.provider_down = code, retry, provider_down


@dataclass(frozen=True, slots=True)
class Mail:
    subject: str
    text: str
    button: str
    link: str
    note: str


def available() -> bool:
    """Independe do destinatário, então pode ser informado sem revelar quem tem conta."""
    s = get_settings()
    return s.env == "test" or (s.email_configured and time.monotonic() >= _down_until)


def plain(mail: Mail) -> str:
    return f"{mail.text}\n\n{mail.button}:\n{mail.link}\n\n{mail.note}"


def html(mail: Mail, app_name: str) -> str:
    link = escape(mail.link, quote=True)
    return f"""<!doctype html><html lang="pt-BR"><body style="margin:0;padding:24px;background:#f4f4f5;\
font-family:Arial,sans-serif;color:#18181b">
<div style="max-width:480px;margin:auto;padding:28px;background:#fff;border-radius:12px">
<p style="margin:0 0 20px;font-size:16px;font-weight:bold">{escape(app_name)}</p>
<p style="font-size:15px;line-height:1.5">{escape(mail.text)}</p>
<p style="margin:24px 0"><a href="{link}" style="display:inline-block;padding:12px 20px;background:#f59e0b;\
color:#18181b;font-weight:bold;text-decoration:none;border-radius:8px">{escape(mail.button)}</a></p>
<p style="font-size:13px;line-height:1.5;color:#52525b">Se o botão não abrir, copie este endereço:<br>\
<span style="word-break:break-all">{link}</span></p>
<p style="font-size:13px;line-height:1.5;color:#52525b">{escape(mail.note)}</p>
</div></body></html>"""


def _brevo(s: Settings, to: str, mail: Mail) -> str:
    try:
        r = httpx.post(BREVO_URL, timeout=12, headers={"api-key": s.brevo_api_key}, json={
            "sender": {"email": s.email_from, "name": s.app_name[:70]}, "to": [{"email": to}],
            "subject": mail.subject, "htmlContent": html(mail, s.app_name)})
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        raise EmailError("sem_conexao", retry=True) from exc
    except httpx.HTTPError as exc:  # pode ter sido aceito: repetir duplicaria a mensagem
        raise EmailError("sem_resposta") from exc
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.is_success:
        return str(data.get("messageId", ""))
    if r.status_code == 429 or r.status_code >= 500:
        raise EmailError(f"brevo_{r.status_code}", retry=True)
    code = str(data.get("code", ""))[:40]
    # Endereço do destinatário recusado não significa que o provedor parou.
    recipient = code == "invalid_parameter" and "sender" not in str(data.get("message", "")).lower()
    raise EmailError(f"brevo_{r.status_code}_{code}", provider_down=not recipient)


def _smtp(s: Settings, to: str, mail: Mail) -> str:
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = f"{s.app_name} <{s.email_from}>", to, mail.subject
    msg.set_content(plain(mail))
    msg.add_alternative(html(mail, s.app_name), subtype="html")
    try:
        ctx = ssl.create_default_context()
        if s.smtp_port == 465:
            server = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=12, context=ctx)
        else:
            server = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=12)
        with server:
            if s.smtp_port != 465:
                server.starttls(context=ctx)
            if s.smtp_user:
                server.login(s.smtp_user, s.smtp_password)
            server.send_message(msg)
    except smtplib.SMTPRecipientsRefused as exc:
        raise EmailError("smtp_destinatario", provider_down=False) from exc
    except (smtplib.SMTPException, OSError) as exc:
        raise EmailError(f"smtp_{type(exc).__name__}") from exc
    return ""


def send(to: str, mail: Mail) -> str:
    """Envia e devolve o identificador do provedor. Repete só falhas temporárias."""
    global _down_until
    s = get_settings()
    if s.env == "test":
        msg = EmailMessage()
        msg["To"], msg["Subject"] = to, mail.subject
        msg.set_content(plain(mail))
        test_outbox.append(msg)
        return "teste"
    if not s.email_configured:
        raise EmailError("nao_configurado")
    for wait in (*RETRY_WAITS, None):
        try:
            message_id = (_brevo if s.brevo_api_key else _smtp)(s, to, mail)
            log.info("E-mail aceito pelo provedor")
            return message_id
        except EmailError as exc:
            if exc.retry and wait is not None:
                time.sleep(wait)
                continue
            log.error("Falha ao enviar e-mail: %s", exc.code)
            if exc.provider_down:
                _down_until = time.monotonic() + PAUSE
            raise
    raise AssertionError("inalcançável")


def send_quietly(to: str, mail: Mail) -> None:
    """Para tarefas em segundo plano: a falha fica no log e pausa novos pedidos."""
    try:
        send(to, mail)
    except EmailError:
        pass
