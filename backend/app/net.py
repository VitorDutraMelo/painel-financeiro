"""Saída HTTPS. Na Cloudflare não há soquetes: `transport` é trocado pelo `fetch` (ver durable.py)."""
import httpx

transport: httpx.BaseTransport | None = None


def get(url: str, **kw) -> httpx.Response:
    return _send("GET", url, **kw)


def post(url: str, **kw) -> httpx.Response:
    return _send("POST", url, **kw)


def _send(method: str, url: str, timeout: float, **kw) -> httpx.Response:
    with httpx.Client(transport=transport, timeout=timeout, trust_env=transport is None) as client:
        return client.request(method, url, **kw)
