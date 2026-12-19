from datetime import UTC, date, datetime, timedelta
from decimal import Decimal as D

import pytest

from app import finance as f


def ts(*nets, invested="10"):
    base = datetime(2026, 12, 1, 12, tzinfo=UTC)
    return [f.T(base + timedelta(hours=i), base, D(str(n)), D(invested)) for i, n in enumerate(nets)]


def test_known_result():
    """Conferido à mão: +8 +8 -10 -10 -10 +8 0, banca inicial 100."""
    s = f.summarize(ts(8, 8, -10, -10, -10, 8, 0), D(100))
    assert (s["trades"], s["wins"], s["losses"], s["draws"]) == (7, 3, 3, 1)
    assert (s["gross_profit"], s["gross_loss"], s["net"]) == (24, 30, -6)
    assert s["win_rate"] == 50  # empate fora do denominador
    assert s["profit_factor"] == 0.8 and s["payoff_ratio"] == 0.8
    assert s["expectancy"] == -0.86 and s["avg_invested"] == 10
    assert (s["avg_win"], s["avg_loss"]) == (8, 10)
    assert s["max_drawdown"] == 30 and s["max_drawdown_pct"] == 25.86  # 30 / 116
    assert (s["win_streak"], s["loss_streak"]) == (2, 3)
    assert s["return_pct"] == -6


def test_empty_and_one_sided():
    s = f.summarize([])
    assert s["net"] == 0 and s["win_rate"] is None and s["profit_factor"] is None
    s = f.summarize(ts(5, 5))
    assert s["profit_factor"] is None and s["win_rate"] == 100 and s["return_pct"] is None


def test_deposit_enters_the_base_but_never_the_profit():
    s = f.summarize(ts(10), D(100), D(100))
    assert s["net"] == 10 and s["return_pct"] == 5


def test_drawdown_from_start_and_draws_in_streaks():
    assert f.drawdown([D(-10), D(5)], D(50)) == (D(10), D(20))
    assert f.streaks([D(-1), D(0), D(-1)]) == (0, 2, 2)


def test_decimal_sum_is_exact():
    assert f.summarize(ts(*["0.1"] * 10, "-1"))["net"] == 0


@pytest.mark.parametrize("name,expected", [
    ("today", (date(2026, 3, 1), date(2026, 3, 1))),
    ("yesterday", (date(2026, 2, 28), date(2026, 2, 28))),
    ("7d", (date(2026, 2, 23), date(2026, 3, 1))),
    ("30d", (date(2026, 1, 31), date(2026, 3, 1))),
    ("month", (date(2026, 3, 1), date(2026, 3, 1))),
    ("last_month", (date(2026, 2, 1), date(2026, 2, 28))),
    ("year", (date(2026, 1, 1), date(2026, 3, 1))),
    ("all", (None, None)),
])
def test_periods(name, expected):
    assert f.resolve_period(name, date(2026, 3, 1)) == expected


def test_custom_period_validation():
    with pytest.raises(ValueError):
        f.resolve_period("custom", date(2026, 1, 1), date(2026, 2, 1), date(2026, 1, 1))


def test_bank_series_rebuilds_around_measurements():
    d = [date(2026, 1, i) for i in range(1, 6)]
    out = f.bank_series(d, {d[1]: D(10), d[2]: D(-5), d[3]: D(7)}, {d[1]: D(100)}, {d[2]: D(205)})
    assert [out[x] for x in d] == [(D(100), False), (D(210), False), (D(205), True),
                                   (D(212), False), (D(212), False)]
