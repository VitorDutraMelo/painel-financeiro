"""Protocolo da Quadcode, a plataforma usada pelas duas corretoras. SOMENTE LEITURA.

Segue o SDK oficial (github.com/quadcode/client-sdk-js): OAuth 2 com PKCE e WebSocket. A senha é
digitada na página da própria corretora e nunca passa por aqui. O escopo oficial não tem uma versão
"somente leitura", então quem garante isso é este arquivo: só saem mensagens da lista READ_ONLY.
"""
import itertools
import json
import time
from urllib.parse import urlencode

import httpx

from .. import net
from ..config import get_settings
from .contract import (
    REAL,
    BrokerError,
    NoRealAccount,
    RequestRefused,
    SessionExpired,
    Tokens,
    UnexpectedFormat,
)

READ_ONLY = frozenset({
    "balances.get-available-balances",
    "portfolio.get-history-positions",
    "portfolio.get-positions",
    "binary-options.get-initialization-data",
})
HEADERS = {"User-Agent": "PainelFinanceiro/1.0 (somente leitura)"}
PAGE, MAX_PAGES, TIMEOUT = 100, 5000, 25


class Quadcode:
    """Base dos adaptadores: cada corretora informa os próprios endereços e o que tiver de diferente."""
    key = name = api = ws = ""
    # Todos os tipos já vistos na plataforma. O que a corretora não oferece ela recusa, e é pulado.
    instruments: tuple[str, ...] = (
        "binary-option", "turbo-option", "blitz-option", "digital-option", "fx-option", "forex", "cfd",
        "crypto", "marginal-forex", "marginal-cfd", "marginal-crypto")

    @property
    def _credentials(self) -> tuple[str, str]:
        s = get_settings()
        return getattr(s, f"{self.key}_client_id"), getattr(s, f"{self.key}_client_secret")

    def available(self) -> bool:
        return all(self._credentials) and bool(get_settings().token_key) and net.websocket is not None

    def _endpoint(self, url: str) -> str:
        test = get_settings().broker_test_url  # sempre vazio em produção
        return f"{test}/{self.key}{'/ws' if url == self.ws else ''}" if test else url

    @property
    def redirect_uri(self) -> str:
        return f"{get_settings().app_url}/api/connections/{self.key}/callback"

    def authorize_url(self, state: str, challenge: str) -> str:
        return f"{self._endpoint(self.api)}/auth/oauth.v5/authorize?" + urlencode({
            "response_type": "code", "redirect_uri": self.redirect_uri, "client_id": self._credentials[0],
            "scope": "full offline_access", "code_challenge": challenge, "code_challenge_method": "S256",
            "state": state})

    def exchange(self, code: str, verifier: str) -> Tokens:
        return self._token({"grant_type": "authorization_code", "code": code, "code_verifier": verifier,
                            "redirect_uri": self.redirect_uri, "client_id": self._credentials[0]})

    def renew(self, refresh_token: str) -> Tokens:
        client_id, client_secret = self._credentials
        return self._token({"grant_type": "refresh_token", "refresh_token": refresh_token,
                            "client_id": client_id, "client_secret": client_secret}, refresh_token)

    def _token(self, body: dict, previous: str | None = None) -> Tokens:
        try:
            r = net.post(f"{self._endpoint(self.api)}/auth/oauth.v5/token", json=body, headers=HEADERS,
                         timeout=TIMEOUT)
        except httpx.HTTPError as exc:
            raise BrokerError(type(exc).__name__) from None  # sem o endereço nem o corpo
        if r.status_code in (400, 401):
            # Só a recusa da autorização em si exige a pessoa. Credencial do painel errada é falha nossa.
            if "client" in _code(r):
                raise BrokerError("credencial do painel recusada")
            raise SessionExpired
        if r.status_code != 200:
            raise BrokerError(f"HTTP {r.status_code}")
        try:
            data = r.json()
            return Tokens(str(data["access_token"]), data.get("refresh_token") or previous,
                          int(data.get("expires_in") or 3600))
        except (ValueError, KeyError, TypeError, AttributeError):
            raise UnexpectedFormat("token") from None

    def connect(self, access_token: str) -> "QuadcodeSession":
        return QuadcodeSession(self._endpoint(self.ws), access_token, self.instruments)


def _code(r: httpx.Response) -> str:
    try:
        return str(r.json().get("code", "")).lower()
    except (ValueError, AttributeError):
        return ""


class QuadcodeSession:
    def __init__(self, url: str, access_token: str, instruments: tuple[str, ...]):
        self.instruments, self._ids = instruments, itertools.count(1)
        self._ws = net.websocket(url, HEADERS, TIMEOUT)
        try:
            self._send("authenticate", {"ssid": access_token, "protocol": 3, "session_id": "",
                                        "client_session_id": ""})
            if self._wait(lambda m: m.get("name") == "authenticated").get("msg") is not True:
                raise SessionExpired
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        self._ws.close()

    def _send(self, name: str, msg: dict) -> str:
        request_id = f"p{next(self._ids)}"
        self._ws.send(json.dumps({"name": name, "request_id": request_id, "local_time": 0, "msg": msg}))
        return request_id

    def _wait(self, match) -> dict:
        deadline = time.monotonic() + TIMEOUT
        while (left := deadline - time.monotonic()) > 0:
            try:
                message = json.loads(self._ws.recv(left))
            except ValueError:
                continue
            if isinstance(message, dict) and match(message):
                return message
        raise BrokerError("tempo esgotado")

    def query(self, name: str, version: str, body: dict):
        if name not in READ_ONLY:
            raise PermissionError(f"Mensagem não permitida: {name}")
        request_id = self._send("sendMessage", {"name": name, "version": version, "body": body})
        # A corretora pode mandar antes um aviso "result" de recebimento.
        answer = self._wait(lambda m: m.get("request_id") == request_id and (
            m.get("name") != "result" or (m.get("msg") or {}).get("success") is False))
        status = answer.get("status")
        if status in (4010, 4030):
            raise SessionExpired
        if answer.get("name") == "result" or isinstance(status, int) and status not in (0, 2000):
            raise RequestRefused(name)
        return answer.get("msg")

    def real_account(self) -> dict:
        msg = self.query("balances.get-available-balances", "1.0", {"types_ids": [REAL]})
        rows = list(msg.values()) if isinstance(msg, dict) else msg
        if not isinstance(rows, list):
            raise UnexpectedFormat("saldos")
        real = [b for b in rows if isinstance(b, dict) and b.get("type") == REAL]
        if not real:
            raise NoRealAccount
        if any(b.get(k) is None for b in real for k in ("id", "amount", "currency")):
            raise UnexpectedFormat("saldo")
        # Mais de uma conta real: a de menor id, para escolher sempre a mesma (igual ao conector).
        return min(real, key=lambda b: int(b["id"]))

    def asset_names(self) -> dict[int, str]:
        """Catálogo id → nome. Se falhar, o ativo aparece pelo número."""
        try:
            msg = self.query("binary-options.get-initialization-data", "4.0", {})
        except (RequestRefused, BrokerError):
            return {}
        names: dict[int, str] = {}
        for section in msg.values() if isinstance(msg, dict) else ():
            actives = section.get("actives") if isinstance(section, dict) else None
            for key, info in actives.items() if isinstance(actives, dict) else ():
                if isinstance(info, dict) and info.get("name") and str(key).isdigit():
                    names[int(key)] = str(info["name"]).removeprefix("front.")
        return names

    def _positions(self, name: str, version: str, balance_id: int, instrument: str,
                   offset: int) -> list[dict]:
        msg = self.query(name, version, {"instrument_types": [instrument], "limit": PAGE, "offset": offset,
                                         "user_balance_id": balance_id})
        rows = msg.get("positions") if isinstance(msg, dict) else None
        if not isinstance(rows, list) or not all(isinstance(p, dict) for p in rows):
            raise UnexpectedFormat(name)
        return rows

    def history(self, balance_id: int, instrument: str):
        for page in range(MAX_PAGES):
            rows = self._positions("portfolio.get-history-positions", "2.0", balance_id, instrument,
                                   page * PAGE)
            if rows:
                yield rows
            if len(rows) < PAGE:
                return

    def open_positions(self, balance_id: int, instrument: str) -> list[dict]:
        out: list[dict] = []
        for page in range(MAX_PAGES):
            rows = self._positions("portfolio.get-positions", "4.0", balance_id, instrument, page * PAGE)
            out += rows
            if len(rows) < PAGE:
                break
        return out
