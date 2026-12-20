"""Contrato comum das corretoras. O resto do painel só conhece o que está aqui."""
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol

REAL = 1  # 4 = demonstrativa; 2 = torneio


class BrokerError(Exception):
    """Falha temporária: rede ou corretora fora do ar."""


class SessionExpired(Exception):
    """A corretora não aceita mais a autorização: só a pessoa pode autorizar de novo."""


class UnexpectedFormat(Exception):
    pass


class NoRealAccount(Exception):
    pass


class RequestRefused(Exception):
    """A corretora respondeu com erro a uma consulta específica."""


@dataclass(frozen=True)
class Tokens:
    access: str
    refresh: str | None
    expires_in: int


class Session(Protocol):
    """Conexão aberta, somente leitura."""
    instruments: tuple[str, ...]

    def real_account(self) -> dict: ...  # {"id", "currency", "amount"}; nunca outra que não a real
    def asset_names(self) -> dict[int, str]: ...
    # Páginas da operação mais nova para a mais antiga.
    def history(self, balance_id: int, instrument: str) -> Iterator[list[dict]]: ...
    def open_positions(self, balance_id: int, instrument: str) -> list[dict]: ...
    def close(self) -> None: ...


class Adapter(Protocol):
    key: str
    name: str

    def available(self) -> bool: ...  # há credencial oficial configurada?
    def authorize_url(self, state: str, challenge: str) -> str: ...
    def exchange(self, code: str, verifier: str) -> Tokens: ...
    def renew(self, refresh_token: str) -> Tokens: ...
    def connect(self, access_token: str) -> Session: ...
