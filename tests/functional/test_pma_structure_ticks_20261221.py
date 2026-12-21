"""P2 (owner, 21 December 2026: "PMA should monitor tick-level developments with completed candle structural
confirmation ... Use the existing shared market-structure and swing-recognition machinery"): the shared structure given
each broker price as it comes (FiveScaleObserver.quote / Live.tick), then the bar's close without its price again
(quoted=True), traces EXACTLY what the same prices given at the close trace (five_minute_close(c, ticks)). Nothing is
counted twice; the bar's own close is unchanged when no price came. Made-up candles and prices; the store is empty."""

from datetime import timedelta
from decimal import Decimal as D

import pytest

from market_structure import htf as H
from tests.functional.test_market_structure_htf_20261220 import S, T, candle  # noqa: F401


def _bars():
    t0 = T(2026, 12, 14, 10)
    out, px = [], 13000
    for i in range(30):                                  # an up leg, a pull back, a push beyond, a breach and back
        step = (3, 3, -2, 4, 4, -3, 5, -6, -6, 7)[i % 10]
        o, c = px, px + step
        out.append((candle("5m", t0 + timedelta(minutes=5 * i), t0 + timedelta(minutes=5 * (i + 1)),
                           o=o, h=max(o, c) + 1, lo=min(o, c) - 1, c=c), o, c))
        px = c
    return out


def _ticks(c, o, cl):
    mid = (o + cl) // 2
    return [(c.start + timedelta(seconds=s), D(p), D(p) + D("1.5"))
            for s, p in ((10, o), (100, max(o, cl) + 1), (170, min(o, cl) - 1), (230, mid), (290, cl))]


class _Hourly:
    """The hourly layer held still (the store is empty): the same unknown hourly reading at every close, for both."""

    def step(self, c):
        pass

    def structure(self, t):
        from market_structure.movement import Structure
        return Structure("1h", t, "unknown", "held still for this test")

    def range_published(self):
        return None


@pytest.fixture
def pair(S, tmp_path):  # noqa: F811
    obs = (H.FiveScaleObserver(S, H.ReadOnlyStore(tmp_path, 10 ** 6), [], []),
           H.FiveScaleObserver(S, H.ReadOnlyStore(tmp_path, 10 ** 6), [], []))
    for ob in obs:
        ob.h1p = _Hourly()
    return obs


def _strip(trace):
    return [{k: v for k, v in e.items()} for e in trace]


def test_ticks_one_by_one_then_the_close_trace_exactly_as_ticks_at_the_close(pair):
    at_close, one_by_one = pair
    for c, o, cl in _bars():
        ts = _ticks(c, o, cl)
        at_close.five_minute_close(c, ts)
        one_by_one.gap_check(c.start)
        for t, b, a in ts:
            one_by_one.quote(t, b, a)
        one_by_one.five_minute_close(c, [], quoted=True)
    assert _strip(one_by_one.trace) == _strip(at_close.trace)
    assert one_by_one.ctx.snapshot() == at_close.ctx.snapshot()


def test_a_bar_without_prices_is_still_its_own_close(pair):
    a, b = pair
    for c, o, cl in _bars()[:12]:
        a.five_minute_close(c, [])
        b.five_minute_close(c, [], quoted=False)
    assert _strip(a.trace) == _strip(b.trace)


def test_a_gap_is_recorded_once_before_the_first_price(pair):
    a, b = pair
    bars = _bars()
    gapped = bars[:5] + bars[7:9]
    for c, o, cl in gapped:
        ts = _ticks(c, o, cl)
        a.five_minute_close(c, ts)
        b.gap_check(c.start)
        b.gap_check(c.start)                              # asked again: still once
        for t, bid, ask in ts:
            b.quote(t, bid, ask)
        b.five_minute_close(c, [], quoted=True)
    gaps = [e for e in b.trace if e["kind"] == "gap"]
    assert len(gaps) == 1 and _strip(a.trace) == _strip(b.trace)
