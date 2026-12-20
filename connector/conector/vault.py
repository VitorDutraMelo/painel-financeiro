"""Cofre do sistema operacional (Gerenciador de Credenciais no Windows, Keychain no macOS).

Só o token do painel e a sessão da corretora são guardados. A senha nunca é guardada.
"""
import keyring
from keyring.errors import KeyringError

SERVICE = "painel-financeiro-conector"
NO_VAULT = "O cofre do sistema não aceitou guardar o acesso. Ele será pedido de novo na próxima abertura."


def load(key: str) -> str | None:
    try:
        return keyring.get_password(SERVICE, key)
    except KeyringError:
        return None


def store(key: str, value: str | None) -> bool:
    try:
        if value is None:
            keyring.delete_password(SERVICE, key)
        else:
            keyring.set_password(SERVICE, key, value)
        return True
    except KeyringError:
        return False
