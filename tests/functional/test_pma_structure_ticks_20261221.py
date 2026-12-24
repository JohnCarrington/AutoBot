"""P2 (owner, 21 December 2026: "PMA should monitor tick-level developments with completed candle structural
confirmation ... Use the existing shared market-structure and swing-recognition machinery"): the shared structure given
each broker price as it comes (FiveScaleObserver.quote / Live.tick), then the bar's close without its price again
(quoted=True), traces EXACTLY what the same prices given at the close trace (five_minute_close(c, ticks)). Nothing is
counted twice; the bar's own close is unchanged when no price came. Made-up candles and prices; the store is empty."""

from datetime import timedelta
from decimal import Decimal as D

from types import SimpleNamespace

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


# ---- the 5-minute warm-up (owner, 21 December 2026: "initialise the shared 5-minute structure from existing completed
# historical candles at startup") --------------------------------------------------------------------------------------

def test_warmed_starts_at_the_hourly_layers_anchor_and_steps_every_completed_stored_candle(S, monkeypatch):  # noqa: F811
    from analyser.context import ContextEngine
    clock = T(2026, 12, 21, 12, 25)
    anchor = ContextEngine(S, None).anchor_for(clock)
    assert anchor == T(2026, 12, 13, 21) or anchor.weekday() == 6          # the open of the previous trading week
    built, stepped = [], []

    class Store:
        def read_range(self, tf, a, b):
            assert tf == "5m" and a == anchor and b == clock
            return [candle("5m", clock - timedelta(minutes=10), clock - timedelta(minutes=5)),
                    candle("5m", anchor - timedelta(minutes=5), anchor),              # before the anchor: not stepped
                    candle("5m", clock - timedelta(minutes=5), clock),
                    candle("5m", clock, clock + timedelta(minutes=5))]                # still forming: not stepped

    def init(self, start, **k):
        built.append(start)
        self.clock, self.past, self.ob = start, [], None

    monkeypatch.setattr(H.Live, "__init__", init)
    monkeypatch.setattr(H.Live, "step", lambda self, c, *a, **k: (stepped.append(c.start), setattr(self, "clock", c.end)))
    monkeypatch.setattr(H, "raw_fact", lambda ob, c, side: c.start)                   # what the lifecycle is given of each
    live = H.Live.warmed(clock, settings=S, store=Store())
    assert built == [anchor] and live.warmed_from == anchor and live.clock == clock
    assert stepped == [clock - timedelta(minutes=10), clock - timedelta(minutes=5)]   # in order, completed only
    assert live.past == stepped


class _MS:
    def __init__(self, clock, name):
        self.clock, self.name, self.closed, self.stepped = clock, name, [], []
        self.st, self.past, self.ob = self, [], None

    def read_range(self, tf, a, b):
        return [candle("5m", a + timedelta(minutes=5 * i), a + timedelta(minutes=5 * (i + 1)))
                for i in range(int((b - a).total_seconds() // 300))]

    def step(self, c, *a, **k):
        self.stepped.append(c.start)
        self.clock = c.end

    def close(self, c, ticks=(), quoted=False):
        self.closed.append((c.start, quoted))
        self.clock = c.end
        return []


def _recorder(cold, warm=None, error=None):
    from trading.prospective_recording import ProspectiveRecorder
    rec = ProspectiveRecorder.__new__(ProspectiveRecorder)
    rec._ms, rec._ms_off, rec._quoted_start, rec.directional = cold, False, None, True
    rec._warm, rec._warm_state, rec._warm_error = warm, "warming", error
    rec.s = SimpleNamespace(chart=SimpleNamespace(price="sell"))
    return rec


def test_the_warmed_structure_is_caught_up_and_takes_over_at_a_finished_candle(monkeypatch):
    import trading.prospective_recording as pr
    monkeypatch.setattr(pr, "raw_fact", lambda ob, c, side: c.start)
    t0 = T(2026, 12, 21, 12, 25)
    cold, warm = _MS(t0, "cold"), _MS(t0, "warm")
    rec = _recorder(cold)
    c1 = candle("5m", t0, t0 + timedelta(minutes=5))
    rec._quoted_start = c1.start
    rec.structure_events(c1)                                   # still warming: the start-up structure closes c1
    assert cold.closed == [(c1.start, True)] and rec._warm_state == "warming"
    rec._warm = warm                                           # the thread finished
    c3 = candle("5m", t0 + timedelta(minutes=10), t0 + timedelta(minutes=15))
    rec._quoted_start = c3.start
    rec.structure_events(c3)
    assert warm.stepped == [t0, t0 + timedelta(minutes=5)]     # the candles finished since its clock, before c3
    assert warm.past == warm.stepped                           # the lifecycle hears of them too
    assert warm.closed == [(c3.start, False)]                  # c3's prices went to the start-up one: a bar here
    assert rec._ms is warm and rec.warm_status()["state"] == "ready"


def test_a_failed_warm_up_keeps_the_start_up_structure():
    t0 = T(2026, 12, 21, 12, 25)
    cold = _MS(t0, "cold")
    rec = _recorder(cold, error=RuntimeError("x"))
    c1 = candle("5m", t0, t0 + timedelta(minutes=5))
    rec.structure_events(c1)
    assert rec._ms is cold and cold.closed == [(c1.start, False)] and rec.warm_status()["state"] == "failed"


def test_the_warm_up_is_only_built_with_the_directional_assessment_and_synchronously_in_a_replay(monkeypatch):
    from trading import prospective_recording as R
    src = __import__("inspect").getsource(R.ProspectiveRecorder._build_structure)
    assert 'if getattr(self, "directional", False):\n            self._start_warm(t, store)' in src
    rec = _recorder(None)
    rec.replay, rec.s = True, None
    took = []
    monkeypatch.setattr(H.Live, "warmed", classmethod(lambda cls, t, **k: _MS(t, "warm") if not took.append(t) else None))
    monkeypatch.setattr(_MS, "prime", lambda self: None, raising=False)
    monkeypatch.setattr(H, "StatMemoStore", lambda store: store)
    rec._start_warm(T(2026, 12, 21, 12, 25), object())
    assert took == [T(2026, 12, 21, 12, 25)] and rec._ms.name == "warm" and rec.warm_status()["state"] == "ready"
