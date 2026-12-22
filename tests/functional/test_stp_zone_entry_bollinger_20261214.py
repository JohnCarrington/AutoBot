"""STP_ZONE_ENTRY_BOLLINGER_EXCEPTION (owner, 14 December 2026: OD-Z4, with the new-extreme correction; off if left
out): strategies/stp_structural/extremes.py on deterministic synthetic candles with real hourly structure. A BUY at the
upper band (a SELL at the lower) is refused for the tick only when exhaustion is evident by STP's own EXHAUSTION recipe:
a NEW EXTREME beyond the previous hourly swing of its kind, momentum (5-minute MACD histogram) fading, and RSI 3 or the
close back inside. At the band without a new extreme, or with momentum growing, the entry proceeds; the refusal is
temporary; off, nothing is refused."""

from __future__ import annotations

import math
from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace

from prices.model import Candle
from strategies.stp_structural import extremes as ex
from tests.functional.test_stp_zone_entry_20261214 import U, opp, trades, world, zone_events  # noqa: F401
from tests.stp.harness import live_settings
from trading import stp_zone_entry as ze

END = U(10)


def path(prior_high=40, rally=15, stall=0.3, sign=1):
    """30 quiet hours at 13000, an up leg of `prior_high` pips (the previous hourly swing high), down to 10 pips
    below the start (the hourly swing low), then 24 candles of 1 pip, `rally` candles of 3 pips and 10 candles of
    `stall` (0.3: momentum fading; 3: still running). `sign` -1 mirrors it all for a SELL."""
    c = [D(2 * math.sin(i / 3)).quantize(D("0.1")) for i in range(360)]

    def go(n, step):
        for _ in range(n):
            c.append(c[-1] + D(str(step)))
    go(48, prior_high / 48)
    go(48, -(prior_high + 10) / 48)
    go(24, 1)
    go(rally, 3)
    go(10, stall)
    go(1, 0)
    return [D(13000) + sign * x for x in c]


def build(closes, spread=D("1.5")):
    five, t, prev = [], END - timedelta(minutes=5 * len(closes)), closes[0]
    for c in closes:
        h, lo = max(prev, c) + D("0.5"), min(prev, c) - D("0.5")
        five.append(Candle("5m", t, t + timedelta(minutes=5), prev + spread, h + spread, lo + spread, c + spread,
                           prev, h, lo, c))
        prev, t = c, t + timedelta(minutes=5)
    g: dict = {}
    for x in five:
        g.setdefault(x.start.replace(minute=0), []).append(x)
    hour = [Candle("1h", k, k + timedelta(hours=1), v[0].buy_open, max(y.buy_high for y in v),
                   min(y.buy_low for y in v), v[-1].buy_close, v[0].sell_open, max(y.sell_high for y in v),
                   min(y.sell_low for y in v), v[-1].sell_close) for k, v in sorted(g.items()) if len(v) == 12]
    return {"5m": five, "1h": hour}


class Store:
    def __init__(self, c):
        self.c = c

    def days(self, tf):
        return sorted({x.start.date() for x in self.c[tf]})

    def read_day(self, tf, day):
        return [x for x in self.c[tf] if x.start.date() == day]

    def read_range(self, tf, a, b):
        return [x for x in self.c[tf] if a <= x.start < b]


def s_on():
    return live_settings(None, stp_zone_entry_bollinger_exception=True)


def band(store, s):
    r = ex.reading(s, store, END)
    return r["bands"][r["candles"][-1].start]


def test_buy_new_high_with_momentum_fading_at_the_upper_band_is_exhaustion():
    st, s = Store(build(path())), s_on()
    a = ex.assess(s, st, "buy", band(st, s).upper, END)
    assert a["extreme"] is True and a["new_extreme"] is True and a["exhausted"] is True
    assert "a new high" in a["why"] and "towards zero" in a["why"] and "EXHAUSTION EVIDENT" in a["why"]


def test_at_the_band_without_a_new_extreme_is_not_exhaustion():
    """The owner's correction: the previous hourly swing high is 80 pips up; the rally stalls at the band below it.
    Momentum fading and the close back inside, but no new high: continuation credible, the entry proceeds."""
    st, s = Store(build(path(prior_high=80))), s_on()
    b = band(st, s)
    assert b.upper < D(13080)
    a = ex.assess(s, st, "buy", b.upper, END)
    assert a["extreme"] is True and a["new_extreme"] is False and a["exhausted"] is False
    assert "no new high" in a["why"] and "towards zero" in a["why"] and "continuation credible" in a["why"]


def test_the_tick_itself_can_make_the_new_extreme():
    """Finished candles stay below the previous swing high 13080 (flat stall at ~13079); the tick at the band
    above it is the new high."""
    st, s = Store(build(path(prior_high=80, rally=19))), s_on()
    b = band(st, s)
    hi_done = max(c.sell_high for c in st.c["5m"][-60:])
    assert hi_done < D("13081.1") < b.upper
    assert ex.assess(s, st, "buy", b.upper, END)["new_extreme"] is True
    assert ex.assess(s, st, "buy", D("13079"), END)["extreme"] is False


def test_new_high_with_momentum_still_growing_is_continuation():
    st, s = Store(build(path(stall=3))), s_on()
    a = ex.assess(s, st, "buy", band(st, s).upper, END)
    assert a["new_extreme"] is True and a["exhausted"] is False and "continuation credible" in a["why"]


def test_just_below_the_upper_band_is_not_the_extreme():
    st, s = Store(build(path())), s_on()
    a = ex.assess(s, st, "buy", band(st, s).upper - D("0.1"), END)
    assert a["extreme"] is False and a["exhausted"] is False


def test_sell_mirror():
    st, s = Store(build(path(sign=-1))), s_on()
    b = band(st, s)
    a = ex.assess(s, st, "sell", b.lower, END)
    assert a["new_extreme"] is True and a["exhausted"] is True and "a new low" in a["why"]
    assert ex.assess(s, st, "sell", b.lower + D("0.1"), END)["extreme"] is False
    st2 = Store(build(path(prior_high=80, sign=-1)))
    assert ex.assess(s, st2, "sell", band(st2, s).lower, END)["exhausted"] is False


def test_the_owner_names_only_buy_at_the_upper_and_sell_at_the_lower_band():
    st, s = Store(build(path())), s_on()
    assert ex.assess(s, st, "sell", band(st, s).upper, END)["extreme"] is False


def test_no_hourly_swings_known_is_no_new_extreme_and_no_exception():
    c = build(path())
    c["1h"] = []
    st, s = Store(c), s_on()
    a = ex.assess(s, st, "buy", band(st, s).upper, END)
    assert a["new_extreme"] is None and a["exhausted"] is False and "no confirmed hourly swing" in a["why"]


def test_not_warmed_up_is_not_checked():
    c = build(path())
    c["5m"] = c["5m"][-60:]
    a = ex.assess(s_on(), Store(c), "buy", D(13200), END)
    assert a["extreme"] is None and a["exhausted"] is False and "not warmed up" in a["why"]


def test_the_weakening_count_is_stp_s_setting():
    st, s = Store(build(path())), s_on()
    b = band(st, s)

    def with_count(n):
        return SimpleNamespace(indicators=s.indicators, chart=s.chart, switches=s.switches, levels=s.levels,
                               market=s.market, rejection=s.rejection, planner=SimpleNamespace(macd_weakening_candles=n))
    assert s.planner.macd_weakening_candles == 3
    assert ex.assess(with_count(2), st, "buy", b.upper, END)["exhausted"] is True
    assert ex.assess(with_count(20), st, "buy", b.upper, END)["exhausted"] is False


def test_switch_off_refuses_nothing():
    st = Store(build(path()))
    b = band(st, s_on())
    tick = SimpleNamespace(sell=b.upper + 1, buy=b.upper + D("2.5"))
    assert ex.extreme_exception(live_settings(None), st, "buy", tick, END) is None
    assert ex.extreme_exception(s_on(), st, "buy", tick, END) is not None


def _engine(w, **kw):
    w.store.c.update(build(path(**kw)))
    e = w.engine()
    # These cases exercise exhaustion during an established BUY movement, not selection of
    # its first direction (the preceding rally is intentionally rising into the upper band).
    e.zone_entry._mv_initiate(w.src.opps[0], "test: established movement", {}, U(10))
    return e


def test_through_the_executor_exhaustion_is_a_temporary_refusal_then_the_zone_entry_proceeds(world):
    """BUY zone 13070-13080, the upper band about 13072.4. Bid 13073 / ask 13074.5: a new high, exhaustion evident:
    refused and recorded. Bid 13069 / ask 13070.5 (the ask still in the zone, the chart below the band): it enters on
    the same visit."""
    w = world(stp_zone_entry_bollinger_exception=True)
    w.src.opps = [opp("STP-B", "BUY", 13070, 13080, U(9), primary=13120)]
    e = _engine(w)
    upper = band(w.store, w.s).upper
    assert D(13072) < upper < D(13073)
    e.tick(U(10, 0, 1), "13073", "13074.5")
    assert trades(e) == []
    ref = [d for d in zone_events(w.s, "STP-B") if d["event"] == ze.REFUSED]
    assert ref and "Bollinger extreme exception" in ref[-1]["why"] and "a new high" in ref[-1]["why"]
    e.tick(U(10, 0, 2), "13069", "13070.5")
    [t] = trades(e)
    assert t.direction == "buy" and t.recovery["stp_plan"]["opportunity"] == "STP-B"


def test_through_the_executor_with_the_switch_off_the_same_tick_enters(world):
    w = world()
    w.src.opps = [opp("STP-B", "BUY", 13070, 13080, U(9), primary=13120)]
    e = _engine(w)
    e.tick(U(10, 0, 1), "13073", "13074.5")
    assert len(trades(e)) == 1
