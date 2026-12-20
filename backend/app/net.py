"""Saída para a internet. Na Cloudflare não há soquetes: `transport` e `websocket` usam o `fetch` dela
(ver cloudflare/api/src/entry.py)."""
from collections.abc import Callable
from typing import Protocol

import httpx


class Socket(Protocol):
    """Falhas de rede saem como BrokerError."""

    def send(self, text: str) -> None: ...
    def recv(self, timeout: float) -> str: ...
    def close(self) -> None: ...


# (endereço https, cabeçalhos, prazo) → conexão aberta. Só existe na Cloudflare.
websocket: Callable[[str, dict[str, str], float], Socket] | None = None

transport: httpx.BaseTransport | None = None


def get(url: str, **kw) -> httpx.Response:
    return _send("GET", url, **kw)


def post(url: str, **kw) -> httpx.Response:
    return _send("POST", url, **kw)


def _send(method: str, url: str, timeout: float, **kw) -> httpx.Response:
    with httpx.Client(transport=transport, timeout=timeout, trust_env=transport is None) as client:
        return client.request(method, url, **kw)
