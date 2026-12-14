"""STP_ZONE_ENTRY_VISIT_DEPARTURE (proposed for the owner's approval, 14 December 2026; off if left out): two or three
genuine visits within one hour, told apart on finished 5-minute candles, and tick fluctuations never making a new one.
Deterministic: SELL 13040-13050 (primary 12900, far away), all inside the 10:00 UK hour, so the planner's D-25 count
is test 1 throughout; the executor's real order sender (paper), trade manager and records."""

from __future__ import annotations

from datetime import timedelta

from tests.functional.test_stp_zone_entry_20261214 import (U, c5, close_all, opp, sent, trades, world,  # noqa: F401
                                                           zone_events)
from trading import stp_zone_entry as ze


def candle(w, minute, price):
    """The finished 5-minute candle from 10:<minute> at `price` (range +-1 pip on the chart price)."""
    w.store.c["5m"].append(c5(U(10, minute), price))


def keys(e):
    return [t.recovery["stp_plan"]["key"] for t in trades(e)]


def setup(world, on=True):
    w = world(stp_zone_entry_visit_departure=True) if on else world()
    w.src.opps = [opp("STP-S", "SELL", 13040, 13050, U(9), primary=12900)]
    return w, w.engine()


def test_three_genuine_visits_within_one_hour_trade_three_times(world):
    w, e = setup(world)
    e.tick(U(10, 0, 1), "13045")                       # visit 1
    close_all(e)
    candle(w, 0, "13045")                              # 10:00-10:05 in the zone
    candle(w, 5, "13030")                              # 10:05-10:10 wholly clear (high 13031 < 13037)
    e.tick(U(10, 10, 5), "13045")                      # back: visit 2
    close_all(e)
    candle(w, 10, "13046")
    candle(w, 15, "13020")                             # clear again
    e.tick(U(10, 20, 2), "13041")                      # visit 3
    assert keys(e) == ["STP-S#t1", "STP-S#t1.v2", "STP-S#t1.v3"]


def test_with_the_switch_off_the_same_hour_is_one_visit(world):
    w, e = setup(world, on=False)
    e.tick(U(10, 0, 1), "13045")
    close_all(e)
    candle(w, 0, "13045")
    candle(w, 5, "13030")
    e.tick(U(10, 10, 5), "13045")
    assert keys(e) == ["STP-S#t1"]
    assert any(d["event"] == ze.CONSUMED for d in zone_events(w.s, "STP-S"))


def test_tick_fluctuation_out_and_back_inside_one_candle_is_the_same_visit(world):
    """Ticks leave the zone by 20 pips and return within the forming candle: no finished candle clear, no new visit."""
    w, e = setup(world)
    e.tick(U(10, 0, 1), "13045")
    close_all(e)
    e.tick(U(10, 1, 0), "13025")
    e.tick(U(10, 2, 0), "13045")
    assert keys(e) == ["STP-S#t1"]


def test_a_finished_candle_within_the_departure_distance_is_not_a_departure(world):
    """10:05-10:10 at 13038: its high 13039 is within 3 pips of the zone bottom 13040: not wholly clear."""
    w, e = setup(world)
    e.tick(U(10, 0, 1), "13045")
    close_all(e)
    candle(w, 0, "13045")
    candle(w, 5, "13038")
    e.tick(U(10, 10, 5), "13045")
    assert keys(e) == ["STP-S#t1"]


def test_continuous_residence_across_several_candles_is_one_visit(world):
    w, e = setup(world)
    for k in range(4):
        for sec in range(0, 300, 15):
            e.tick(U(10, 5 * k) + timedelta(seconds=sec + 1), "13045")
        candle(w, 5 * k, "13045")
        close_all(e)
    assert keys(e) == ["STP-S#t1"]
    assert len(sent(w.s)) == 1


def test_departure_before_the_first_trade_does_not_create_a_second_visit_for_nothing(world):
    """Price visits and departs before the recommendation can trade (a pause), then returns: the return is visit 2 and
    trades once; visit 1 used nothing."""
    w, e = setup(world)
    candle(w, 0, "13045")
    candle(w, 5, "13030")
    e.tick(U(10, 10, 5), "13045")
    assert keys(e) == ["STP-S#t1.v2"]


def test_restart_keeps_the_visit_and_never_repeats_it(world):
    """The visit is worked out from the stored candles: after a restart the same visit is consumed; the next genuine
    visit trades."""
    w, e = setup(world)
    candle(w, 0, "13045")
    candle(w, 5, "13030")
    e.tick(U(10, 10, 5), "13045")
    close_all(e)
    e2 = w.engine()
    e2.tick(U(10, 11, 0), "13045")
    assert keys(e2) == ["STP-S#t1.v2"]                 # the journal's trade, not a second order
    assert len(sent(w.s)) == 1
    close_all(e2)
    candle(w, 10, "13045")
    candle(w, 15, "13030")
    e2.tick(U(10, 20, 1), "13044")
    assert keys(e2) == ["STP-S#t1.v2", "STP-S#t1.v3"]


def test_an_open_trade_still_blocks_the_next_visit_in_its_direction(world):
    """One each way (the sender's account rule) is unchanged: a new visit while visit 1's trade is open is refused,
    temporarily, and trades when it has closed (the visit is still on)."""
    w, e = setup(world)
    e.tick(U(10, 0, 1), "13045")
    candle(w, 0, "13045")
    candle(w, 5, "13030")
    e.tick(U(10, 10, 5), "13045")
    assert keys(e) == ["STP-S#t1"]
    close_all(e)
    e.tick(U(10, 10, 6), "13045")
    assert keys(e) == ["STP-S#t1", "STP-S#t1.v2"]
