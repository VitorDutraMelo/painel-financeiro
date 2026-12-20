"""Cifra dos tokens da corretora no banco (AES-256-GCM).

A chave fica só no segredo TOKEN_KEY: uma cópia do banco, sozinha, não dá acesso a nenhuma conta.
O dono entra na autenticação: um valor copiado para a linha de outra pessoa ou corretora não abre.
"""
import base64
import json
import secrets

from .config import get_settings


class Locked(Exception):
    """A chave mudou ou o conteúdo não pertence a esta pessoa e corretora."""


class LocalCipher:
    """Usada fora da Cloudflare. Lá, entry.py troca pela cifra nativa, com o mesmo formato."""

    def encrypt(self, key: bytes, nonce: bytes, data: bytes, owner: bytes) -> bytes:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        return AESGCM(key).encrypt(nonce, data, owner)

    def decrypt(self, key: bytes, nonce: bytes, data: bytes, owner: bytes) -> bytes:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        try:
            return AESGCM(key).decrypt(nonce, data, owner)
        except InvalidTag:
            raise Locked from None


cipher = LocalCipher()


def seal(owner: str, data: dict) -> str:
    nonce, key = secrets.token_bytes(12), base64.b64decode(get_settings().token_key)
    sealed = cipher.encrypt(key, nonce, json.dumps(data).encode(), owner.encode())
    return base64.b64encode(nonce + sealed).decode()


def open_(owner: str, secret: str) -> dict:
    raw, key = base64.b64decode(secret), base64.b64decode(get_settings().token_key)
    return json.loads(cipher.decrypt(key, raw[:12], raw[12:], owner.encode()))
