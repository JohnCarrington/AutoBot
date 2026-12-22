"""Boundary behaviour of the permanent immediate EMA21 cancellation.

The intrabar suite covers adverse-first replay, entry-first ticks, gaps,
expiry, order timing and both directions. These checks retain the equality
boundary from the older cancellation suite without its removed candle path.
"""
from decimal import Decimal as D

from strategies.common import SELL
from strategies.ema_pullback.strategy import EmaPullback
from tests.functional.test_ema_pullback_intrabar_20261217 import ON, ready, ticks  # noqa: F401
from tests.technical.test_strategies import BEFORE, FAST, SLOW, C, Hourly


def test_buy_price_exactly_on_ema21_is_not_beyond_it(ON):
    p = ready(ON)
    ticks(p, (20, 103), (30, 98))
    assert len(p.setups) == 1
    ticks(p, (40, "97.9"))
    assert p.setups == []


def test_sell_price_exactly_on_ema21_is_not_beyond_it(ON):
    def m(x):
        return 200 - D(str(x))
    p = EmaPullback(ON, Hourly(SELL))
    for i, c in enumerate(BEFORE):
        p.on_candle(C(i, m(c.sell_open), m(c.sell_low), m(c.sell_high), m(c.sell_close)),
                    m(FAST) if i >= 4 else D(110), m(SLOW))
    p.live = True
    ticks(p, (20, 97), (30, 102))
    assert len(p.setups) == 1
    ticks(p, (40, "102.1"))
    assert p.setups == []
