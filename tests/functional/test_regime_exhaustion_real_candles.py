"""Exhaustion and reversal by confirmed structure: the functional acceptance criteria of Phase 6 (owner's approval,
8 December 2026: P6-D1 to P6-D6; phase6_exhaustion_reversal_design_20261208.md sections 5 and 8), on the REAL stored
GBPUSD candles of Friday 4 to Tuesday 8 December 2026, with the Market Context stepped as the live engine does. Reads
the store only; never contacts the broker. Sell price; times UTC. Classification only: no results.

P6-FAC-1 to P6-FAC-3 here; P6-FAC-4 to P6-FAC-7 are technical: tests/technical/test_regime_exhaustion.py."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

import pytest

from analyser.context import ContextBefore, ContextEngine
from analyser.journey import ARRIVED
from analyser.regime import CONTINUATION, exhaustion_admission
from prices.store import CandleStore
from strategies.common import regime_admission
from tests.functional.test_regime_admission_real_candles import BASE, ENTRIES, ON, floor5
from tests.technical.test_trade_manager import Over

UTC = timezone.utc
pytestmark = pytest.mark.skipif(not (BASE.candles.folder / "5m").is_dir(),
                                reason="the real candle store is only on the server")


def T(d, h, mi=0):
    return datetime(2026, 12, d, h, mi, tzinfo=UTC)


def X(value=True):
    return Over(ON(), switches={**vars(ON().switches), "regime_exhaustion": value})


@pytest.fixture(scope="module")
def store():
    return CandleStore(BASE.candles.folder, BASE.candles.compress_after_days)


@pytest.fixture(scope="module")
def friday(store):
    """The context engine with the switch on, stepped candle by candle on Friday 05:00 to 10:00: the 4-hour journey's
    events and the context at each candle."""
    e = ContextEngine(X(), store)
    e.advance(T(4, 5))
    e.take_hourly_events()
    events, ctxs = [], {}
    t = T(4, 5, 5)
    while t <= T(4, 10):
        ctxs[t] = e.advance(t)
        events += [(when, ev) for when, ev in e.take_hourly_events() if ev.get("layer") == "4-hour journey"]
        t += timedelta(minutes=5)
    return events, ctxs


def test_p6_fac2_one_confirmed_arrival_then_the_continuation_instead_of_the_flickering_flag(friday, store):
    events, ctxs = friday
    arrivals = [(w, ev["detail"]) for w, ev in events if ev["kind"] == "arrived"]
    assert [w for w, _ in arrivals] == [T(4, 8, 15)] and "Major 12938.7-12950" in arrivals[0][1]
    cont = [w for w, ev in events if ev["kind"] == "continued through"]
    assert cont == [T(4, 8, 55)]
    for t in (T(4, 8, 25), T(4, 8, 30), T(4, 8, 35), T(4, 8, 40)):          # steady while at the zone
        assert ctxs[t].h4_journey.status == ARRIVED and ctxs[t].h4_journey.destination_tests == 1
    after = ctxs[T(4, 9, 30)].h4_journey
    assert after.status == "UNDER WAY" and after.destination is None
    # the switch off: the per-candle reading, unchanged from Phase 2 (it flickers: arrived at 08:25, not at 08:30, again at 08:35)
    off = ContextBefore(X(False), store)
    assert off(T(4, 8, 25)).h4_journey.arrived and not off(T(4, 8, 30)).h4_journey.arrived
    assert off(T(4, 8, 35)).h4_journey.arrived and off(T(4, 8, 35)).h4_journey.status == ""


def test_p6_fac3_x1_admission_refuses_continuation_at_the_4_hour_destination_and_admits_after_it(friday):
    _, ctxs = friday
    for t in (T(4, 8, 20), T(4, 8, 50)):
        c = ctxs[t]
        why, _ = exhaustion_admission(c, CONTINUATION, "sell", c.price, BASE.rejection.near_level_within_pips)
        assert "continuation into the 4-hour journey's destination waits" in why, (t, why)
    c = ctxs[T(4, 9, 25)]                                    # the 09:29 slow grind sell stays admitted (RB-6)
    assert regime_admission(X(), "slow grind", "sell", D("12925.3"), c)[0] is None


def test_p6_fac1_and_rb6_the_23_entries_get_the_same_result_with_and_without_phase_6(store):
    """X-1 changes none of the 4-8 December entries (design section 5): Friday's trend sells stay admitted, the
    stale Thursday-night 4-hour rejection (zone behind price) included."""
    on, off = ContextBefore(X(True), store), ContextBefore(X(False), store)
    for t, strategy, side, price, _ in ENTRIES:
        a = regime_admission(X(False), strategy, side, D(price), off(floor5(t)))[0]
        b = regime_admission(X(True), strategy, side, D(price), on(floor5(t)))[0]
        assert a == b, (t, strategy, a, b)
