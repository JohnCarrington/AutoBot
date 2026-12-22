"""Trade management by structure: the functional acceptance criteria of Phase 5 (owner's approval, 8 December 2026:
P5-D1 to P5-D6; phase5_trade_management_design_20261208.md sections 4 and 6), on the REAL stored GBPUSD candles of
Friday 4 to Tuesday 8 December 2026, with the Market Context stepped as the live engine does. Reads the store only;
never contacts the broker. Sell price; times UTC (= UK in December). Classification only: no results.

P5-FAC-2 to P5-FAC-7 here, and P5-FAC-1 through the engine (tests/stp/harness.py replay_day); P5-FAC-8 and P5-FAC-9
are technical: tests/technical/test_regime_management.py."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from analyser.context import ContextBefore
from analyser.regime import (ARRIVAL, CONTINUATION, EDGE, INVALIDATION, JOURNEY, PROTECT, REJECTION, REJECTION_EVENT,
                             management_event, premise)
from prices.store import CandleStore
from tests.functional.test_regime_admission_real_candles import BASE, ON

UTC = timezone.utc
pytestmark = pytest.mark.skipif(not (BASE.candles.folder / "5m").is_dir(),
                                reason="the real candle store is only on the server")
FIVE = timedelta(minutes=5)


def T(d, h, mi=0):
    return datetime(2026, 12, d, h, mi, tzinfo=UTC)


@pytest.fixture(scope="module")
def store():
    return CandleStore(BASE.candles.folder, BASE.candles.compress_after_days)


# (the start of the candle the trade opened in, group, side, until) -> premise kind and the events (candle start, event)
CASES = {
    "Tue 11:06 level reversal buy": (T(8, 11, 5), REJECTION, "buy", T(8, 11, 45), JOURNEY,
                                     [(T(8, 11, 15), REJECTION_EVENT)]),
    "Fri 07:40 EMA pullback sell": (T(4, 7, 40), CONTINUATION, "sell", T(4, 8, 20), JOURNEY,
                                    [(T(4, 8, 15), ARRIVAL)]),
    "Fri 07:45 slow grind sell": (T(4, 7, 45), CONTINUATION, "sell", T(4, 8, 20), JOURNEY, [(T(4, 8, 15), ARRIVAL)]),
    "Tue 07:45 level reversal sell": (T(8, 7, 45), REJECTION, "sell", T(8, 10, 15), EDGE,
                                      [(T(8, 8, 35), ARRIVAL), (T(8, 8, 55), REJECTION_EVENT)]),
    # decision E (owner, 22 December 2026): the journey turning RANGING protects the trade and hands it to the range's
    # edges (before: M-4 closed it at that candle); on 7 Dec it is then rejected at the range top (M-3)
    "Fri 12:55 buy with the journey": (T(4, 12, 55), CONTINUATION, "buy", T(4, 13, 30), JOURNEY,
                                       [(T(4, 13, 5), PROTECT)]),
    "Mon 08:45 buy with the journey": (T(7, 8, 45), CONTINUATION, "buy", T(7, 9, 40), JOURNEY,
                                       [(T(7, 9, 20), PROTECT), (T(7, 9, 40), REJECTION_EVENT)]),
    # P5-FAC-7: no structural event before their own exits
    "Fri 07:10 Asian range breakout sell": (T(4, 7, 10), CONTINUATION, "sell", T(4, 7, 30), JOURNEY, []),
    "Fri 09:29 slow grind sell": (T(4, 9, 25), CONTINUATION, "sell", T(4, 11, 20), JOURNEY, []),
    "Mon 09:40 bounce 5m sell": (T(7, 9, 40), REJECTION, "sell", T(7, 11, 5), EDGE, []),
    "Mon 11:35 range trade sell": (T(7, 11, 35), REJECTION, "sell", T(7, 12, 20), EDGE, []),
    "Mon 13:15 bounce 5m buy": (T(7, 13, 15), REJECTION, "buy", T(7, 14, 0), EDGE, []),
}


def walk(store, start, group, side, until):
    """The premise from the context the trade's admission read, then each finished candle's context to `until`."""
    b = ContextBefore(ON(), store)
    p = premise(b(start), group, side)
    first = p
    got = []
    t = start + FIVE
    while p is not None and t <= until + FIVE:
        c = [x for x in store.read_range("5m", t - FIVE, t) if x.end == t]
        hi, lo = (c[0].sell_high, c[0].sell_low) if c else (None, None)
        ev, why, p = management_event(p, b(t), hi, lo, BASE.rejection.near_level_within_pips)
        if ev:
            got.append((t - FIVE, ev, why))
        t += FIVE
    return first, got


@pytest.fixture(scope="module")
def walked(store):
    return {k: walk(store, *v[:4]) for k, v in CASES.items()}


@pytest.mark.parametrize("name", list(CASES))
def test_p5_fac2_and_fac4_to_fac7_each_example_gets_the_designs_premise_and_events(walked, name):
    kind, events = CASES[name][4], CASES[name][5]
    p, got = walked[name]
    assert p is not None and p["kind"] == kind, (name, p)
    assert [(t, e) for t, e, _ in got] == events, (name, got)


def test_p5_fac2_the_premises_destinations(walked):
    assert walked["Tue 11:06 level reversal buy"][0]["destination"]["low"] == "13010.5"
    assert walked["Tue 11:06 level reversal buy"][0]["arrived_before_entry"]
    tue = walked["Tue 07:45 level reversal sell"][0]
    assert tue["edge"] == "top" and tue["from_zone"]["low"] == "12999.1" and tue["destination"]["low"] == "12972.8"
    assert walked["Mon 13:15 bounce 5m buy"][0]["edge"] == "bottom"


def test_p5_fac3_tuesday_11_06_closed_by_the_trade_manager_at_the_11_15_candle(store, tmp_path):
    from tests.technical.test_trade_manager import Over, PretendSender, trade
    from trade_manager.manager import CLOSE, TradeManager
    from strategies.common import LEVEL_REVERSAL, trade_premise
    s = Over(ON(), trade_manager={"folder": tmp_path / "tm"},
             switches={**vars(ON().switches), "regime_management": True})
    b = ContextBefore(s, store)
    sender = PretendSender()
    m = TradeManager(s, sender, now=lambda: T(8, 11, 20))
    t = trade(s, LEVEL_REVERSAL, "buy", t=T(8, 11, 6), entry="13009", stop="18")
    t.premise = trade_premise(s, LEVEL_REVERSAL, "buy", b(T(8, 11, 5)))
    m.add(t)
    for end in (T(8, 11, 10), T(8, 11, 15), T(8, 11, 20)):
        m.on_structure(b(end), None, None, lambda tr: D("13004"), end)
        if not t.open:
            break
    assert not t.open and t.state == CLOSE and end == T(8, 11, 20)            # at the close of the 11:15 candle
    assert "the up journey was rejected at Major 13010.5-13020.5" in t.decisions[-1].why
    assert sender.closes and not sender.closes[0][1]


def test_p5_fac1_through_the_engine_off_changes_nothing_on_only_adds_structural_decisions(tmp_path):
    """Tuesday 8 December to 12:00 through the real engine (paper mode): with REGIME_MANAGEMENT off no trade has a
    premise and no structural decision is made; with it on, every trade has its premise recorded (or none), and the
    only new decisions are the structural ones."""
    from tests.stp.harness import Over as HOver
    from tests.stp.harness import live_settings, live_store, read_records, replay_day
    end = T(8, 12)
    runs = {}
    for on in (False, True):
        s = HOver(live_settings(tmp_path / f"env{on}", market_context=True, regime_management=on), tmp_path / f"run{on}")
        store = live_store(s)
        if not store.read_range("5m", end - timedelta(hours=1), end):
            pytest.skip("the recorded candles are not in this candle store")
        r = replay_day(s, store, end)
        runs[on] = (r["engine"], read_records(s))
    off, on = runs[False][0], runs[True][0]
    assert all(t.premise is None for t in off.manager.trades.values())
    off_why = [d.why for t in off.manager.trades.values() for d in t.decisions]
    assert not any(w.startswith("structure:") for w in off_why)
    assert [(i.strategy, i.direction, mt.opened_at) for i, mt in off.opened][:1] == \
        [(i.strategy, i.direction, mt.opened_at) for i, mt in on.opened][:1]
    for t in on.manager.trades.values():
        mine = [d for d in t.decisions if d.why.startswith("structure:")]
        if not mine:
            continue
        first = t.decisions.index(mine[0])
        twin = off.manager.trades.get(t.reference)
        if twin is not None:                                     # before its first structural action, the same
            assert [(d.kind, d.price) for d in twin.decisions[:first]] == [(d.kind, d.price) for d in t.decisions[:first]]
    assert any(t.premise is not None for t in on.manager.trades.values()) or not on.manager.trades
