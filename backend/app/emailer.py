import logging
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path

from .config import get_settings
from .models import now

log = logging.getLogger(__name__)
test_outbox: list[EmailMessage] = []


def send_email(to: str, subject: str, body: str) -> None:
    s = get_settings()
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.email_from or "dev@localhost", to, subject
    msg.set_content(body)
    if s.env == "test":
        test_outbox.append(msg)
    elif not s.smtp_host:  # só possível em desenvolvimento (config exige SMTP em produção)
        folder = Path(".outbox")
        folder.mkdir(exist_ok=True)
        (folder / f"{now():%Y%m%d-%H%M%S-%f}.txt").write_text(
            f"Para: {to}\nAssunto: {subject}\n\n{body}", encoding="utf-8")
    else:
        try:
            ctx = ssl.create_default_context()
            if s.smtp_port == 465:
                server = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=20, context=ctx)
            else:
                server = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20)
                server.starttls(context=ctx)
            with server:
                if s.smtp_user:
                    server.login(s.smtp_user, s.smtp_password)
                server.send_message(msg)
        except (smtplib.SMTPException, OSError) as exc:
            # Nunca registra destinatário nem conteúdo (o corpo contém tokens).
            log.error("Falha ao enviar e-mail: %s", type(exc).__name__)
