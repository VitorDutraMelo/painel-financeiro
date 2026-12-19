"""Comunicação com o painel. Nunca envia e-mail, senha ou sessão da corretora."""
from urllib.parse import urlsplit

import requests


class PanelError(Exception):
    pass


class Revoked(Exception):
    pass


def check_url(url: str) -> str:
    parts = urlsplit(url.strip().rstrip("/"))
    local = parts.hostname in ("localhost", "127.0.0.1")
    if not parts.hostname or parts.scheme not in ("http", "https") or (
            parts.scheme == "http" and not local):
        raise PanelError("O endereço do painel precisa começar com https://")
    return f"{parts.scheme}://{parts.netloc}"


class Panel:
    def __init__(self, url: str, token: str | None = None):
        self.url, self.token = check_url(url), token

    def _post(self, path: str, body: dict) -> dict:
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        try:
            # Sem redirecionamentos: o token nunca segue para outro endereço.
            r = requests.post(f"{self.url}/api/agent/{path}", json=body, headers=headers,
                              timeout=60, allow_redirects=False)
        except requests.RequestException as exc:
            raise PanelError("O painel não respondeu. Nova tentativa em instantes.") from exc
        if r.status_code == 401:
            raise Revoked
        try:
            data = r.json()
        except ValueError:
            data = {}
        if r.status_code != 200:
            detail = data.get("detail") if isinstance(data, dict) else None
            message = detail.get("message") if isinstance(detail, dict) else None
            raise PanelError(message or f"O painel respondeu com erro {r.status_code}.")
        return data

    def pair(self, code: str, device: str) -> str:
        self.token = self._post("pair", {"code": code.strip(), "device_name": device[:80]})["token"]
        return self.token

    def heartbeat(self, event: str) -> dict:
        return self._post("heartbeat", {"event": event})

    def sync(self, payload: dict) -> dict:
        return self._post("sync", payload)
