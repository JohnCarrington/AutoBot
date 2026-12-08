"""The price journey (analyser/journey.py; owner's approval, 8 December 2026: Phase 2 of the market intelligence roadmap,
decisions P2-D1 to P2-D6). Technical tests on made-up candles: rules J-1 to J-9 (P2-FAC-10) and that nothing in
trading reads the journey yet (P2-FAC-9). The real 4-8 December journey is tested in
tests/functional/test_market_context_real_candles.py."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

from analyser.journey import (ARRIVED, INVALIDATED, PAUSED, REJECTED, REVERSED, UNDER_WAY, JourneyTracker,
                              creation_index, journey_layer)
from config.settings_loader import load_settings

U = timezone.utc
T0 = datetime(2026, 12, 7, 8, 0, tzinfo=U)
ROOT = Path(__file__).resolve().parents[2]
RANGE, EMERGING = ("ranging", "none"), ("emerging trend", "up")
EMERGING_DOWN = ("emerging trend", "down")


@pytest.fixture
def S(pretend_switches):
    return load_settings(switches_from=pretend_switches).for_pair("GBPUSD")


def zone(low, high, klass="Major", ref="R1"):
    return SimpleNamespace(low=D(str(low)), high=D(str(high)), klass=klass, reference=ref)


def higher(at, *zones, direction="BEARISH", invalidation="13038.6", adr="76.1"):
    return SimpleNamespace(at=at, barriers=list(zones), daily=SimpleNamespace(adr=D(adr)),
                           h4=SimpleNamespace(direction=direction, invalidation=D(invalidation)))


class Run:
    """Feeds candles to a tracker: n is the candle number (5 minutes each from T0)."""

    def __init__(self, S, hi):
        self.t, self.n, self.state, self.hi = JourneyTracker(S), 0, RANGE, hi

    def candle(self, high, low, close, state=None, reason="", hour_close=False, hi=None):
        t = T0 + timedelta(minutes=5 * self.n)
        before, after = self.state, state or self.state
        self.t.step(t, t + timedelta(minutes=5), D(str(high)), D(str(low)), D(str(close)), before, after, reason,
                    hour_close, higher=hi or self.hi)
        self.state, self.n = after, self.n + 1
        return self.t.journey


def test_a_confirmed_breakout_starts_a_journey_from_the_lowest_price_since_the_last_down_move(S):
    r = Run(S, higher(T0, zone("13007.6", "13018")))
    r.candle("12990", "12972.8", "12985")
    r.candle("13000", "12984", "12998")
    j = r.candle("13004", "12997", "13003", state=EMERGING, reason="breakout confirmed")
    assert (j.direction, j.status, j.origin) == ("up", UNDER_WAY, D("12972.8"))
    assert j.destination.low == D("13007.6")


def test_arrival_by_the_3_pip_touch_rule_and_rejection_outside_the_arrival_distance(S):
    r = Run(S, higher(T0, zone("13007.6", "13018")))
    r.candle("13000", "12972.8", "12998", state=EMERGING)
    j = r.candle("13005.0", "12999", "13004")            # 13005.0 is within 3 pips of 13007.6
    assert (j.status, j.tests) == (ARRIVED, 1)
    j = r.candle("13006", "13003", "13005")              # still within the arrival distance: not rejected
    j = r.candle("13006", "13003", "13005")
    assert j.status == ARRIVED
    r.candle("13004", "13001", "13003")                  # 2 closes more than 3 pips below 13007.6
    j = r.candle("13003", "13000", "13002")
    assert j.status == REJECTED and j.rejected_at["test"] == 1 and j.live


def test_continuation_through_the_destination_then_arrival_at_the_next(S):
    r = Run(S, higher(T0, zone("12989.9", "13000"), zone("13003.8", "13014.2")))
    r.candle("12955", "12917.3", "12954", state=EMERGING)
    r.candle("13005.9", "12944", "13004.4")              # through 12989.9-13000 in one candle
    j = r.candle("13012.7", "12995.9", "13006.9")        # second close beyond 13000
    assert [p.low for p, _ in j.passed] == [D("12989.9")]
    assert (j.destination.low, j.status, j.tests) == (D("13003.8"), ARRIVED, 1)


def test_price_crossing_a_destination_without_a_touch_still_passes_it(S):
    r = Run(S, higher(T0, zone("13010", "13015"), zone("13040", "13050")))
    r.candle("13000", "12980", "12998", state=EMERGING)
    r.candle("13030", "13016", "13025")                  # the whole candle beyond the zone
    j = r.candle("13032", "13020", "13030")
    assert [p.low for p, _ in j.passed] == [D("13010")] and j.destination.low == D("13040")


def test_a_redrawn_zone_keeps_its_identity_while_it_overlaps(S):
    r = Run(S, higher(T0, zone("13003.8", "13014.2")))
    r.candle("12990", "12972.8", "12985", state=EMERGING)
    j = r.candle("12992", "12984", "12990", hi=higher(T0 + timedelta(hours=1), zone("13007.6", "13018")))
    assert (j.destination.low, j.destination.high) == (D("13007.6"), D("13018"))
    j = r.candle("12992", "12984", "12990", hi=higher(T0 + timedelta(hours=2), zone("13040", "13050")))
    assert j.destination.low == D("13040")               # no overlap: chosen again


def test_no_major_zone_ahead_gives_no_destination(S):
    r = Run(S, higher(T0, zone("13007.6", "13018", "Moderate")))
    j = r.candle("13000", "12972.8", "12998", state=EMERGING)
    assert j.destination is None
    lay = journey_layer(S, j, r.hi, D("12998"))
    assert "no Major destination in the map" in lay.describe() and lay.intermediate.low == D("13007.6")


def test_an_hourly_close_3_pips_beyond_the_origin_invalidates_it(S):
    r = Run(S, higher(T0))
    r.candle("13000", "12972.8", "12998", state=EMERGING)
    j = r.candle("12975", "12968", "12970.0", hour_close=False)     # not an hourly close
    assert j.live
    j = r.candle("12972", "12968", "12969.8", hour_close=True)      # 12969.8 <= 12972.8 - 3
    assert j.status == INVALIDATED and not j.live


def test_same_direction_resumes_opposite_direction_reverses(S):
    r = Run(S, higher(T0))
    j1 = r.candle("13000", "12972.8", "12998", state=EMERGING)
    r.candle("13001", "12990", "12995", state=RANGE, reason="the emerging trend up stalled: no new high")
    assert j1.status == PAUSED
    j = r.candle("13010", "12994", "13008", state=EMERGING, reason="breakout confirmed")
    assert j is j1 and j.status == UNDER_WAY and j.origin == D("12972.8") and j.resumed_utc is not None
    r.candle("13008", "12990", "12992", state=RANGE, reason="FALSE BREAKOUT: 2 closes back below")
    assert j1.status == REJECTED
    j2 = r.candle("12990", "12950", "12955", state=EMERGING_DOWN, reason="breakout confirmed")
    assert j1.status == REVERSED and j2.direction == "down" and j2.origin == D("13010")


def test_against_the_4_hour_direction_the_limit_is_its_invalidation(S):
    h = higher(T0, zone("13007.6", "13018"), direction="BEARISH", invalidation="13038.6")
    r = Run(S, h)
    j = r.candle("13000", "12972.8", "12998", state=EMERGING)
    lay = journey_layer(S, j, h, D("12998"))
    assert (lay.relation_to_h4, lay.structural_limit, lay.remaining_limit_pips) == ("against", D("13038.6"), D("40.6"))
    assert (lay.remaining_near_pips, lay.remaining_far_pips) == (D("9.6"), D("20.0"))
    lay = journey_layer(S, j, higher(T0, direction="BULLISH"), D("12998"))
    assert (lay.relation_to_h4, lay.structural_limit) == ("with", None)


def test_the_replay_tracks_destinations_from_the_creation_of_the_live_journey(S):
    t = JourneyTracker(S)
    steps = []
    for i, (st, hi, lo) in enumerate([(EMERGING_DOWN, "13010", "13000"), (RANGE, "13005", "12995"),
                                      (EMERGING, "13020", "13004"), (EMERGING, "13025", "13015")]):
        a = T0 + timedelta(minutes=5 * i)
        before = steps[-1][6] if steps else RANGE
        steps.append((a, a + timedelta(minutes=5), D(hi), D(lo), D(lo) + 2, before, st, "breakout confirmed", False))
    assert creation_index(t, steps) == 2                 # the up journey, created on the third candle, is live after
    assert t.journey is None                             # worked out on a copy


def test_nothing_in_trading_reads_the_journey_yet():
    for folder in ("strategies", "trading", "orders", "trade_manager", "safety", "stp", "planner"):
        for f in (ROOT / folder).rglob("*.py"):
            src = f.read_text()
            assert "analyser.journey" not in src and "journey_for(" not in src, f"{f} reads the journey"


def test_the_journey_never_imports_stp_authority_or_the_broker():
    src = (ROOT / "analyser" / "journey.py").read_text()
    for bad in ("stp.authorise", "stp.alignment", "planner.keeper", "planner.opportunities", "ig."):
        assert f"import {bad}" not in src and f"from {bad}" not in src
