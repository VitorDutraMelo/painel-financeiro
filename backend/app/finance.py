"""Motor de cálculos financeiros. Funções puras, em Decimal, sem banco nem HTTP.

Definições adotadas (documentadas em docs/BIBLIA.md):
- Só operações ENCERRADAS entram nos resultados. Abertas são "não realizadas".
- Depósitos e retiradas nunca entram no resultado; só na evolução da banca.
- Taxa de acerto = ganhos / (ganhos + perdas). Empates ficam de fora.
- Empates não quebram nem aumentam sequências.
"""
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class T:
    """Operação encerrada, com horários já no fuso do usuário."""
    closed_at: datetime
    opened_at: datetime
    net: Decimal
    invested: Decimal
    asset: str = ""
    instrument_type: str = ""
    is_otc: bool | None = None
    broker: str = ""


def num(value: Decimal | None, places: int = 2) -> float | None:
    return None if value is None else round(float(value), places)


def _ratio(a: Decimal, b: Decimal) -> Decimal | None:
    return a / b if b else None


def drawdown(nets: Iterable[Decimal], opening: Decimal | None) -> tuple[Decimal, Decimal | None]:
    """Maior queda do pico ao vale, em valor e em % do pico da banca."""
    cum = peak = worst = ZERO
    worst_pct = ZERO
    base = opening if opening is not None and opening > 0 else None
    for net in nets:
        cum += net
        peak = max(peak, cum)
        worst = max(worst, peak - cum)
        if base is not None:
            worst_pct = max(worst_pct, (peak - cum) / (base + peak))
    return worst, (worst_pct * 100 if base is not None else None)


def streaks(nets: Iterable[Decimal]) -> tuple[int, int, int]:
    """(maior sequência de ganhos, maior de perdas, perdas consecutivas até agora)."""
    best_w = best_l = w = l = 0
    for net in nets:
        if net > 0:
            w, l = w + 1, 0
        elif net < 0:
            w, l = 0, l + 1
        best_w, best_l = max(best_w, w), max(best_l, l)
    return best_w, best_l, l


def summarize(trades: list[T], opening: Decimal | None = None,
              deposits: Decimal = ZERO) -> dict:
    """`trades` deve vir em ordem de encerramento."""
    nets = [t.net for t in trades]
    wins = [n for n in nets if n > 0]
    losses = [-n for n in nets if n < 0]
    gross_profit, gross_loss = sum(wins, ZERO), sum(losses, ZERO)
    net, invested = gross_profit - gross_loss, sum((t.invested for t in trades), ZERO)
    n = len(nets)
    dd, dd_pct = drawdown(nets, opening)
    win_streak, loss_streak, _ = streaks(nets)
    avg_win = _ratio(gross_profit, Decimal(len(wins)))
    avg_loss = _ratio(gross_loss, Decimal(len(losses)))
    base = opening + deposits if opening is not None else None
    win_rate = _ratio(Decimal(len(wins)) * 100, Decimal(len(wins) + len(losses)))
    return {
        "trades": n, "wins": len(wins), "losses": len(losses),
        "draws": n - len(wins) - len(losses),
        "net": num(net), "gross_profit": num(gross_profit), "gross_loss": num(gross_loss),
        "invested": num(invested),
        "return_pct": num(net * 100 / base) if base is not None and base > 0 else None,
        "win_rate": num(win_rate),
        "profit_factor": num(_ratio(gross_profit, gross_loss)),
        "payoff_ratio": num(avg_win / avg_loss) if avg_win and avg_loss else None,
        "expectancy": num(_ratio(net, Decimal(n))),
        "avg_invested": num(_ratio(invested, Decimal(n))),
        "avg_win": num(avg_win), "avg_loss": num(avg_loss),
        "max_drawdown": num(dd), "max_drawdown_pct": num(dd_pct),
        "win_streak": win_streak, "loss_streak": loss_streak,
    }


def group(trades: list[T], key: Callable[[T], object]) -> dict:
    out = defaultdict(list)
    for t in trades:
        out[key(t)].append(t)
    return out


def breakdown(trades: list[T], key: Callable[[T], object]) -> list[dict]:
    rows = []
    for k, items in group(trades, key).items():
        s = summarize(items)
        rows.append({"key": k, **{f: s[f] for f in (
            "trades", "wins", "losses", "draws", "net", "win_rate", "avg_invested", "profit_factor")}})
    return rows


def daily(trades: list[T]) -> dict[date, dict]:
    return {r.pop("key"): r for r in breakdown(trades, lambda t: t.closed_at.date())}


# ---------- períodos ----------

PERIODS = ("today", "yesterday", "7d", "30d", "month", "last_month", "year", "all", "custom")


def month_bounds(day: date) -> tuple[date, date]:
    first = day.replace(day=1)
    return first, (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())  # segunda-feira


def resolve_period(name: str, today: date, start: date | None = None,
                   end: date | None = None) -> tuple[date | None, date | None]:
    """Datas inclusivas no fuso do usuário. None = sem limite."""
    if name == "today":
        return today, today
    if name == "yesterday":
        return today - timedelta(days=1), today - timedelta(days=1)
    if name == "7d":
        return today - timedelta(days=6), today
    if name == "30d":
        return today - timedelta(days=29), today
    if name == "month":
        return month_bounds(today)[0], today
    if name == "last_month":
        return month_bounds(today.replace(day=1) - timedelta(days=1))
    if name == "year":
        return date(today.year, 1, 1), today
    if name == "all":
        return None, None
    if name == "custom":
        if not start or not end or start > end:
            raise ValueError("Informe um período personalizado válido.")
        return start, end
    raise ValueError("Período desconhecido.")


def day_start(day: date, tz: ZoneInfo) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=tz)


# ---------- evolução da banca ----------

def bank_series(days: list[date], pnl: dict[date, Decimal], flows: dict[date, Decimal],
                measured: dict[date, Decimal]) -> dict[date, tuple[Decimal, bool]]:
    """Saldo ao fim de cada dia → (valor, medido?).

    Dias com medição usam o saldo lido na corretora. Os demais são reconstruídos a partir da
    medição mais próxima, somando ou subtraindo resultados e movimentações registradas.
    `days` precisa ser contínuo e incluir ao menos um dia medido.
    """
    if not days or not any(d in measured for d in days):
        return {}
    out: dict[date, tuple[Decimal, bool]] = {}
    first = next(i for i, d in enumerate(days) if d in measured)
    value = measured[days[first]]
    out[days[first]] = (value, True)
    back = value
    for i in range(first, 0, -1):
        d = days[i]
        back -= pnl.get(d, ZERO) + flows.get(d, ZERO)
        out[days[i - 1]] = (back, False)
    for d in days[first + 1:]:
        if d in measured:
            value = measured[d]
        else:
            value += pnl.get(d, ZERO) + flows.get(d, ZERO)
        out[d] = (value, d in measured)
    return out
