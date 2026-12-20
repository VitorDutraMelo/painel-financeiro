"""Conversão apenas para exibição. Os dados gravados ficam sempre na moeda original."""
import httpx

from . import net
from .config import get_settings
from .models import now

SOURCE = "Banco Central Europeu (via Frankfurter)"
CURRENCIES = ["AUD", "BRL", "CAD", "CHF", "EUR", "GBP", "IDR", "INR", "JPY", "MXN", "MYR", "THB",
              "TRY", "USD"]
_cache: dict[tuple[str, str], tuple[float, dict]] = {}


def rate(base: str, target: str) -> dict | None:
    if base == target or not get_settings().fx_enabled:
        return None
    key, t = (base, target), now().timestamp()
    if key in _cache and t - _cache[key][0] < 6 * 3600:
        return _cache[key][1]
    try:
        r = net.get("https://api.frankfurter.dev/v1/latest",
                    params={"base": base, "symbols": target}, timeout=6)
        r.raise_for_status()
        data = r.json()
        value = {"from": base, "to": target, "rate": float(data["rates"][target]),
                 "date": data["date"], "source": SOURCE}
    except (httpx.HTTPError, KeyError, ValueError):
        return _cache[key][1] if key in _cache else None
    _cache[key] = (t, value)
    return value
