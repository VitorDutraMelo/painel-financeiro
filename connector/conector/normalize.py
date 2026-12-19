"""Converte posições da IQ Option para o formato do painel.

Regra principal: na dúvida, recusar. Um registro sem conta identificada, com resultado
ausente ou com valores que não fecham levanta Rejected e é contado, nunca "adivinhado".
"""
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

OPTIONS = {"binary-option", "turbo-option", "blitz-option", "digital-option", "fx-option"}
TOLERANCE = Decimal("0.02")
UP, DOWN = {"call", "buy", "long", "up"}, {"put", "sell", "short", "down"}


class Rejected(Exception):
    pass


def _money(value) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        d = Decimal(str(value))
    except InvalidOperation:
        return None
    return d if d.is_finite() else None


def _moment(value) -> str | None:
    d = _money(value)
    if not d or d <= 0:
        return None
    seconds = float(d) / (1000 if d > 10**11 else 1)
    return datetime.fromtimestamp(seconds, UTC).isoformat()


def _deep(raw, *keys):
    """Procura a chave no raw_event, que varia de formato conforme o instrumento."""
    if not isinstance(raw, dict):
        return None
    for k in keys:
        if raw.get(k) not in (None, ""):
            return raw[k]
    for v in raw.values():
        if isinstance(v, dict):
            found = _deep(v, *keys)
            if found is not None:
                return found
    return None


def _net(p: dict, instrument: str, invested: Decimal) -> Decimal:
    pnl_net, realized = _money(p.get("pnl_net")), _money(p.get("pnl_realized"))
    payout = _money(p.get("close_profit"))
    if instrument not in OPTIONS:
        net = pnl_net if pnl_net is not None else realized
        if net is None:
            raise Rejected("sem resultado")
        return net
    sold = p.get("close_reason") == "default"  # vendida antes do vencimento
    from_payout = payout - invested if payout is not None else None
    if pnl_net is not None:
        if from_payout is not None and not sold and abs(pnl_net - from_payout) > TOLERANCE:
            raise Rejected("resultado divergente")
        return pnl_net
    if sold and realized is not None:
        return realized
    if from_payout is None:
        raise Rejected("sem resultado")
    # pnl_realized aparece ora como resultado, ora como retorno total; precisa bater com um deles.
    if realized is not None and min(abs(realized - from_payout), abs(realized - payout)) > TOLERANCE:
        raise Rejected("resultado divergente")
    return from_payout


def position(p: dict, instrument: str, balance_id: str, names: dict[int, str], *, is_open: bool) -> dict:
    if str(p.get("user_balance_id")) != balance_id:
        raise Rejected("conta não confirmada")
    external_id = p.get("id") or p.get("external_id")
    invested, opened_at = _money(p.get("invest")), _moment(p.get("open_time"))
    if not external_id or invested is None or invested < 0 or not opened_at:
        raise Rejected("campos obrigatórios ausentes")
    raw = p.get("raw_event")
    active = p.get("active_id") or _deep(raw, "active_id")
    known = names.get(int(active)) if str(active).isdigit() else None
    name = known or _deep(raw, "instrument_underlying", "underlying", "active")
    if not isinstance(name, str) or name.isdigit():
        name = None
    side = str(_deep(raw, "instrument_dir", "direction", "dir", "side") or p.get("type") or "").lower()
    out = {
        "balance_id": balance_id, "external_id": str(external_id),
        "instrument_type": p.get("instrument_type") or instrument,
        "asset": (name or f"Ativo #{active or '?'}").removeprefix("front.")[:80],
        "direction": "up" if side in UP else "down" if side in DOWN else None,
        "invested": str(invested), "opened_at": opened_at,
        "is_otc": "OTC" in name.upper() if name else None,
    }
    if is_open:
        return {**out, "status": "open"}
    if p.get("status") not in (None, "closed"):
        raise Rejected("não encerrada")
    closed_at = _moment(p.get("close_time"))
    if not closed_at or closed_at < opened_at:
        raise Rejected("sem data de encerramento")
    net = _net(p, instrument, invested)
    fees = [v for v in (_money(p.get(k)) for k in ("commission", "swap")) if v is not None]
    return {**out, "status": "closed", "closed_at": closed_at, "net_pnl": str(net),
            "returned": str(invested + net), "fees": str(sum(fees)) if fees else None}
