"""STP_ZONE_ENTRY_BOLLINGER_EXCEPTION (proposed for the owner's approval, 14 December 2026; off if left out):
strategies/stp_structural/extremes.py on deterministic synthetic 5-minute candles. A BUY at the upper band (a SELL at
the lower) is refused for the tick when exhaustion is evident by STP's own EXHAUSTION recipe on the 5-minute chart,
and enters when continuation is credible; the refusal is temporary; off, nothing is refused."""

from __future__ import annotations

import itertools
import math
from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace

from prices.model import Candle
from strategies.stp_structural import extremes as ex
from tests.functional.test_stp_zone_entry_20261214 import U, make_settings, opp, trades, world, zone_events  # noqa: F401
from tests.stp.harness import live_settings
from trading import stp_zone_entry as ze

END = U(10)
BASE = [D(13000) + D(str(round(2 * math.sin(i / 3), 1))) for i in range(400)]     # quiet, warmed-up history


def candles(tail, sign=1, spread=D("1.5")):
    closes = BASE + [D(13000) + sign * x for x in tail]
    out, t, prev = [], END - timedelta(minutes=5 * len(closes)), closes[0]
    for c in closes:
        h, lo = max(prev, c) + D("0.5"), min(prev, c) - D("0.5")
        out.append(Candle("5m", t, t + timedelta(minutes=5), prev + spread, h + spread, lo + spread, c + spread,
                          prev, h, lo, c))
        prev, t = c, t + timedelta(minutes=5)
    return out


def path(steps):
    return list(itertools.accumulate(D(str(x)) for x in steps))


STALLED = path([3] * 15 + [0.3] * 10 + [0])      # a 45-pip rally, then ten candles of 0.3: momentum fading
RUNNING = path(range(1, 11))                     # an accelerating rally: momentum still growing


class Five:
    def __init__(self, cs):
        self.c = {"5m": cs}

    def days(self, tf):
        return sorted({x.start.date() for x in self.c[tf]})

    def read_day(self, tf, day):
        return [x for x in self.c[tf] if x.start.date() == day]


def s_on(**kw):
    return live_settings(None, stp_zone_entry_bollinger_exception=True, **kw)


def band(store, s):
    r = ex.reading(s, store, END)
    return r["bands"][r["candles"][-1].start]


def test_buy_at_the_upper_band_with_momentum_fading_and_the_close_back_inside_is_exhaustion():
    st, s = Five(candles(STALLED)), s_on()
    b = band(st, s)
    a = ex.assess(s, st, "buy", b.upper, END)
    assert a["extreme"] is True and a["exhausted"] is True
    assert "towards zero" in a["why"] and "close back inside the band" in a["why"] and "EXHAUSTION EVIDENT" in a["why"]


def test_buy_at_the_upper_band_with_momentum_still_growing_is_continuation():
    st, s = Five(candles(RUNNING)), s_on()
    b = band(st, s)
    a = ex.assess(s, st, "buy", b.upper, END)
    assert a["extreme"] is True and a["exhausted"] is False and "continuation credible" in a["why"]


def test_just_below_the_upper_band_is_not_the_extreme():
    st, s = Five(candles(STALLED)), s_on()
    b = band(st, s)
    a = ex.assess(s, st, "buy", b.upper - D("0.1"), END)
    assert a["extreme"] is False and a["exhausted"] is False


def test_sell_at_the_lower_band_mirror():
    st, s = Five(candles(STALLED, sign=-1)), s_on()
    b = band(st, s)
    assert ex.assess(s, st, "sell", b.lower, END)["exhausted"] is True
    assert ex.assess(s, st, "sell", b.lower + D("0.1"), END)["extreme"] is False
    st2 = Five(candles(RUNNING, sign=-1))
    assert ex.assess(s, st2, "sell", band(st2, s).lower, END)["exhausted"] is False


def test_the_owner_names_only_buy_at_the_upper_and_sell_at_the_lower_band():
    """A SELL at the upper band (or a BUY at the lower) is not this exception."""
    st, s = Five(candles(STALLED)), s_on()
    b = band(st, s)
    assert ex.assess(s, st, "sell", b.upper, END)["extreme"] is False


def test_not_warmed_up_is_not_checked():
    st, s = Five(candles(STALLED)[-60:]), s_on()
    a = ex.assess(s, st, "buy", D(13200), END)
    assert a["extreme"] is None and a["exhausted"] is False and "not warmed up" in a["why"]


def test_the_rule_uses_only_existing_settings():
    """macd_weakening_candles is the planner's; with 2 the same stall still reads as exhaustion, with a count the stall
    cannot meet it reads as continuation: the number is the setting, not the module's."""
    st = Five(candles(STALLED))
    s = s_on()
    b = band(st, s)
    def with_count(n):
        return SimpleNamespace(indicators=s.indicators, chart=s.chart, switches=s.switches,
                               planner=SimpleNamespace(macd_weakening_candles=n))
    assert s.planner.macd_weakening_candles == 3
    assert ex.assess(with_count(2), st, "buy", b.upper, END)["exhausted"] is True
    assert ex.assess(with_count(20), st, "buy", b.upper, END)["exhausted"] is False


def test_switch_off_refuses_nothing():
    st, s = Five(candles(STALLED)), live_settings(None)
    b = band(st, s_on())
    tick = type("T", (), {"sell": b.upper + 5, "buy": b.upper + D("6.5")})()
    assert ex.extreme_exception(s, st, "buy", tick, END) is None
    assert ex.extreme_exception(s_on(), st, "buy", tick, END) is not None


def _engine(w):
    w.store.c["5m"] = candles(STALLED)
    return w.engine()


def test_through_the_executor_exhaustion_is_a_temporary_refusal_then_the_zone_entry_proceeds(world):
    """BUY zone 13055-13065, the upper band about 13057.8. Bid 13058 / ask 13059.5: exhaustion at the extreme, refused
    and recorded; bid 13054 / ask 13055.5 (the ask still in the zone, the chart below the band): it enters, on the same
    visit."""
    w = world(stp_zone_entry_bollinger_exception=True)
    w.src.opps = [opp("STP-B", "BUY", 13055, 13065, U(9))]
    e = _engine(w)
    upper = band(w.store, w.s).upper
    assert D(13057) < upper < D(13058)
    e.tick(U(10, 0, 1), "13058", "13059.5")
    assert trades(e) == []
    ref = [d for d in zone_events(w.s, "STP-B") if d["event"] == ze.REFUSED]
    assert ref and "Bollinger extreme exception" in ref[-1]["why"] and "EXHAUSTION EVIDENT" in ref[-1]["why"]
    e.tick(U(10, 0, 2), "13054", "13055.5")
    [t] = trades(e)
    assert t.direction == "buy" and t.recovery["stp_plan"]["opportunity"] == "STP-B"


def test_through_the_executor_with_the_switch_off_the_same_tick_enters(world):
    w = world()
    w.src.opps = [opp("STP-B", "BUY", 13055, 13065, U(9))]
    e = _engine(w)
    e.tick(U(10, 0, 1), "13058", "13059.5")
    assert len(trades(e)) == 1
