"""Cliente SOMENTE LEITURA da IQ Option.

A IQ Option não publica uma API oficial. Este cliente usa a mesma interface do site, a partir
do que os projetos abertos iqoptionapi documentam. Garantias deste arquivo:
- só envia mensagens da lista READ_ONLY; qualquer outra gera erro antes de sair;
- só pede e aceita saldo do tipo 1 (conta real);
- sempre valida o certificado TLS;
- não contorna CAPTCHA, 2FA nem bloqueios: se a corretora exigir algo, para e avisa.
"""
import itertools
import json
import time

import requests
import websocket

AUTH_URL = "https://auth.iqoption.com/api/v2"
WS_URL = "wss://ws.iqoption.com/echo/websocket"
USER_AGENT = "ConectorPainelFinanceiro/1.0 (somente leitura)"
REAL = 1
READ_ONLY = frozenset({
    "internal-billing.get-balances",
    "portfolio.get-history-positions",
    "portfolio.get-positions",
    "get-initialization-data",
})
INSTRUMENTS = ("binary-option", "turbo-option", "blitz-option", "digital-option", "fx-option",
               "forex", "cfd", "crypto", "marginal-forex", "marginal-cfd", "marginal-crypto")


class BrokerError(Exception):
    """Falha temporária: rede ou corretora fora do ar."""


class LoginRejected(Exception):
    """A corretora recusou o login. A mensagem pode ser mostrada ao usuário."""


class SessionExpired(Exception):
    pass


class UnexpectedFormat(Exception):
    pass


class NoRealAccount(Exception):
    pass


class RequestRefused(Exception):
    """A corretora respondeu com erro a uma consulta específica."""


class CodeRequired(Exception):
    def __init__(self, token: str):
        super().__init__("verificação em duas etapas")
        self.token = token


# ---------- autenticação (no computador do usuário) ----------

def _post(path: str, payload: dict) -> tuple[int, dict, str | None]:
    try:
        r = requests.post(f"{AUTH_URL}/{path}", json=payload, timeout=20,
                          headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    except requests.RequestException as exc:
        raise BrokerError("Sem resposta da IQ Option.") from exc
    try:
        body = r.json()
    except ValueError:
        body = {}
    return r.status_code, body if isinstance(body, dict) else {}, r.cookies.get("ssid")


def login(email: str, password: str, token: str | None = None) -> str:
    """Devolve o identificador de sessão. A senha não é guardada em lugar nenhum."""
    payload = {"identifier": email, "password": password}
    if token:
        payload["token"] = token
    status, body, ssid = _post("login", payload)
    if ssid:
        return ssid
    if body.get("code") == "verify" and body.get("token"):
        raise CodeRequired(str(body["token"]))
    if status == 429:
        raise LoginRejected("A IQ Option limitou as tentativas. Aguarde alguns minutos.")
    if status == 401 or body.get("code") == "invalid_credentials":
        raise LoginRejected("E-mail ou senha da IQ Option incorretos.")
    if status >= 500:
        raise BrokerError("A IQ Option está indisponível.")
    if status == 200:
        raise UnexpectedFormat("login sem sessão")
    raise LoginRejected("A IQ Option não autorizou este acesso (por exemplo, por CAPTCHA, região ou "
                        "bloqueio de segurança). O conector não contorna essas verificações.")


def send_code(token: str) -> str:
    _, body, _ = _post("verify/2fa", {"method": "sms", "token": token})
    if body.get("code") != "success" or not body.get("token"):
        raise LoginRejected("A IQ Option não enviou o código de verificação.")
    return str(body["token"])


def confirm_code(token: str, code: str) -> str:
    _, body, _ = _post("verify/2fa", {"code": code.strip(), "token": token})
    if body.get("code") != "success" or not body.get("token"):
        raise LoginRejected("Código de verificação incorreto ou expirado.")
    return str(body["token"])


# ---------- consultas ----------

class Broker:
    def __init__(self, ssid: str, url: str = WS_URL, timeout: float = 25):
        self._ids = itertools.count(1)
        self._timeout = timeout
        try:
            self._ws = websocket.create_connection(url, timeout=timeout, header=[f"User-Agent: {USER_AGENT}"])
            self._ws.send(json.dumps({"name": "ssid", "msg": ssid, "request_id": ""}))
            profile = self._wait(lambda m: m.get("name") == "profile")
        except (websocket.WebSocketException, OSError) as exc:
            self.close()
            raise BrokerError("Não foi possível conectar à IQ Option.") from exc
        except BrokerError:
            self.close()
            raise
        if not isinstance(profile.get("msg"), dict):
            self.close()
            raise SessionExpired

    def close(self) -> None:
        ws = getattr(self, "_ws", None)
        if ws:
            try:
                ws.close()
            except (websocket.WebSocketException, OSError):
                pass

    def _wait(self, match) -> dict:
        deadline = time.monotonic() + self._timeout
        while time.monotonic() < deadline:
            raw = self._ws.recv()
            if not raw:
                raise BrokerError("Conexão encerrada pela IQ Option.")
            try:
                message = json.loads(raw)
            except ValueError:
                continue
            if isinstance(message, dict) and match(message):
                return message
        raise BrokerError("A IQ Option demorou demais para responder.")

    def query(self, name: str, version: str, body: dict):
        if name not in READ_ONLY:
            raise PermissionError(f"Mensagem não permitida: {name}")
        request_id = f"r{next(self._ids)}"
        try:
            self._ws.send(json.dumps({
                "name": "sendMessage", "request_id": request_id,
                "msg": {"name": name, "version": version, "body": body}}))
            # A corretora pode mandar antes um aviso "result" de recebimento.
            answer = self._wait(lambda m: m.get("request_id") == request_id and m.get("name") != "result")
        except (websocket.WebSocketException, OSError) as exc:
            raise BrokerError("A conexão com a IQ Option caiu.") from exc
        status = answer.get("status")
        if isinstance(status, int) and status not in (0, 2000):
            if status in (4010, 4030):
                raise SessionExpired
            raise RequestRefused(name)
        return answer.get("msg")

    def real_account(self) -> dict:
        msg = self.query("internal-billing.get-balances", "1.0", {"types_ids": [REAL]})
        if not isinstance(msg, list):
            raise UnexpectedFormat("saldos")
        real = [b for b in msg if isinstance(b, dict) and b.get("type") == REAL]
        if not real:
            raise NoRealAccount
        if len(real) > 1:
            # Mais de uma conta real: usa a de menor id, para escolher sempre a mesma.
            real.sort(key=lambda b: int(b["id"]))
        b = real[0]
        if not all(k in b for k in ("id", "amount", "currency")):
            raise UnexpectedFormat("saldo")
        return b

    def _positions(self, name: str, versions: tuple[str, ...], body: dict) -> list[dict]:
        for i, version in enumerate(versions):
            try:
                msg = self.query(name, version, body)
            except RequestRefused:
                if i == len(versions) - 1:
                    raise
                continue
            rows = msg.get("positions") if isinstance(msg, dict) else None
            if not isinstance(rows, list):
                raise UnexpectedFormat(name)
            return rows
        raise UnexpectedFormat(name)

    def history(self, balance_id: int, instrument: str, page: int = 100):
        """Páginas do histórico, da operação mais recente para a mais antiga."""
        for offset in range(0, page * 5000, page):
            rows = self._positions("portfolio.get-history-positions", ("2.0",), {
                "instrument_types": [instrument], "limit": page, "offset": offset,
                "user_balance_id": balance_id})
            if rows:
                yield rows
            if len(rows) < page:
                return

    def open_positions(self, balance_id: int, instrument: str) -> list[dict]:
        out, page = [], 100
        while True:
            rows = self._positions("portfolio.get-positions", ("4.0", "3.0"), {
                "instrument_types": [instrument], "limit": page, "offset": len(out),
                "user_balance_id": balance_id})
            out += rows
            if len(rows) < page:
                return out

    def asset_names(self) -> dict[int, str]:
        """Catálogo id → nome das opções. Se falhar, o ativo aparece pelo número."""
        try:
            msg = self.query("get-initialization-data", "4.0", {})
        except (RequestRefused, BrokerError):
            return {}
        names: dict[int, str] = {}
        for section in (msg or {}).values() if isinstance(msg, dict) else ():
            actives = section.get("actives") if isinstance(section, dict) else None
            for key, info in actives.items() if isinstance(actives, dict) else ():
                if isinstance(info, dict) and info.get("name") and str(key).isdigit():
                    names[int(key)] = str(info["name"]).removeprefix("front.")
        return names
