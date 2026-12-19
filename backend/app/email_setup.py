"""Configura o Brevo neste computador e confirma a entrega.  Uso: python -m app.email_setup

A chave é digitada aqui, sem aparecer na tela, e fica só em ~/.painel-financeiro/email.env.
"""
import getpass
import os
import sys
import time

import httpx

from . import emailer
from .config import LOCAL_EMAIL_FILE, get_settings

API = "https://api.brevo.com/v3"


def stop(message: str):
    sys.exit(f"\n{message}")


def main() -> None:
    print("Configuração do envio de e-mails (Brevo)\n")
    sender = input("Remetente cadastrado no Brevo: ").strip().lower()
    key = getpass.getpass("Chave de API (não aparece ao colar; tecle Enter): ").strip()
    if "@" not in sender or any(c in sender + key for c in "\r\n\"' "):
        stop("Remetente ou chave em formato inválido.")
    if key.startswith("xsmtpsib-"):
        stop("Esta é a chave SMTP. Crie uma na aba API Keys; ela começa com xkeysib-.")
    headers = {"api-key": key}
    try:
        r = httpx.get(f"{API}/senders", headers=headers, timeout=15)
    except httpx.HTTPError:
        stop("Sem conexão com o Brevo. Verifique a internet e tente de novo.")
    if r.status_code in (401, 403):
        stop("O Brevo recusou a chave. Confira se copiou inteira e se este endereço de internet "
             "está autorizado em Security > Authorized IPs.")
    if not r.is_success:
        stop(f"O Brevo respondeu com erro {r.status_code}. Tente de novo em instantes.")
    senders = {x["email"].lower(): x.get("active") for x in r.json().get("senders", [])}
    if not senders.get(sender):
        stop("Este remetente não está verificado no Brevo. Confirme-o em Senders e tente de novo.")

    LOCAL_EMAIL_FILE.parent.mkdir(exist_ok=True)
    fd = os.open(LOCAL_EMAIL_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(f"BREVO_API_KEY={key}\nEMAIL_FROM={sender}\n")
    get_settings.cache_clear()
    s = get_settings()
    print("Chave aceita. Enviando um e-mail de teste...")

    to = input(f"Enviar o teste para [{sender}]: ").strip() or sender
    try:
        message_id = emailer.send(to, emailer.Mail(
            f"Teste de envio — {s.app_name}", "O envio de e-mails do painel está funcionando.",
            "Abrir o painel", s.app_url, "Você recebeu esta mensagem porque configurou o painel."))
    except emailer.EmailError as exc:
        stop(f"O Brevo recusou o envio ({exc.code}). Se a conta for nova, ela pode estar em análise.")

    print("Aceito pelo Brevo. Aguardando a confirmação da entrega...")
    for _ in range(18):
        time.sleep(5)
        try:
            r = httpx.get(f"{API}/smtp/statistics/events", headers=headers, timeout=15,
                          params={"messageId": message_id, "limit": 20})
            events = {e.get("event") for e in r.json().get("events", [])} if r.is_success else set()
        except httpx.HTTPError:
            continue
        if events & {"delivered", "opened", "clicks"}:
            print("\nENTREGUE. Confira a caixa de entrada e, se não estiver lá, o spam.")
            return
        if bad := events & {"hardBounces", "softBounces", "blocked", "invalid", "error", "spam"}:
            stop(f"O e-mail não foi entregue: {', '.join(sorted(bad))}.")
    print("\nAinda sem confirmação. Veja em Transactional > Logs, no Brevo.")


if __name__ == "__main__":
    main()
