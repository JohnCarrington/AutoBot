"""The Market Context's functional acceptance criteria (Phase 1 of the market intelligence roadmap; owner's approval,
8 December 2026; phase1_market_context_timeframes_20261208.md section 8), on the REAL stored GBPUSD candles of Friday
4 to Tuesday 8 December 2026. Stored candles are never overwritten, so these results do not change. Reads the store
only; never contacts the broker. Sell price; times UTC (= UK in December).

FAC-1 determinism, FAC-2 known-at-time, FAC-3 persistence over the weekly open, FAC-7 to FAC-13 the readings of the
price journey. (FAC-4 and FAC-5, no effect on trading or STP, and FAC-6, isolation, are technical tests:
tests/technical/test_market_context.py.)
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

import pytest

from analyser.context import FIVE, ContextEngine, context_at
from config.settings_loader import load_settings
from prices.store import CandleStore

SETTINGS = load_settings().for_pair("GBPUSD")
UTC = timezone.utc

pytestmark = pytest.mark.skipif(not (SETTINGS.candles.folder / "5m").is_dir(),
                                reason="the real candle store is only on the server")


def T(d, h, mi=0):
    return datetime(2026, 12, d, h, mi, tzinfo=UTC)


@pytest.fixture(scope="module")
def store():
    return CandleStore(SETTINGS.candles.folder, SETTINGS.candles.compress_after_days)


@pytest.fixture(scope="module")
def at(store):
    memo = {}

    def get(t):
        if t not in memo:
            memo[t] = context_at(SETTINGS, store, t)
        return memo[t]
    return get


class Upto(CandleStore):
    """The store as it stood at `until`: no candle that had not finished by then (FAC-2)."""

    def __init__(self, store, until):
        super().__init__(store.folder, store.compress_after_days)
        self.until = until

    def read_range(self, tf, start, end):
        return [c for c in super().read_range(tf, start, end) if c.end <= self.until]

    def read_day(self, tf, day):
        return [c for c in super().read_day(tf, day) if c.end <= self.until]


# ---- integrity ---------------------------------------------------------------------------------------------------

def test_fac1_live_steps_a_restart_part_way_and_a_replay_give_the_same_context(store):
    end = T(7, 10)
    live = ContextEngine(SETTINGS, store)
    t = T(7, 7)
    while t <= end:
        c_live = live.advance(t)
        t += FIVE
    restarted = ContextEngine(SETTINGS, store)
    restarted.advance(T(7, 8, 30))                                # stopped, started again at 08:30
    t = T(7, 8, 35)
    while t <= end:
        c_restart = restarted.advance(t)
        t += FIVE
    c_replay = context_at(SETTINGS, store, end)
    assert c_live.as_dict() == c_restart.as_dict() == c_replay.as_dict()


@pytest.mark.parametrize("t", [T(4, 14), T(7, 9, 25)])
def test_fac2_nothing_unfinished_is_used(store, at, t):
    assert context_at(SETTINGS, Upto(store, t), t).as_dict() == at(t).as_dict()


def test_fac3_the_higher_layers_survive_the_weekly_open(at):
    fri, sun = at(T(4, 21, 55)), at(T(6, 21, 0))
    h = lambda c: (c.hourly.state, c.hourly.direction, c.hourly.upper, c.hourly.lower, c.hourly.boundary,  # noqa: E731
                   c.hourly.failed_extremes, c.hourly.since_utc)
    assert h(fri) == h(sun)
    four = lambda c: (c.h4.direction, c.h4.condition, c.h4.invalidation, c.h4.move_start, c.h4.move_extreme)  # noqa
    assert four(fri) == four(sun)
    assert fri.daily.structure == sun.daily.structure
    # (Friday's daily candle finished at midnight: the ADR and the previous day's levels then include it, as they
    # should; that is the daily layer moving on, not a loss of context)


# ---- the price journey, 4 to 8 December ---------------------------------------------------------------------------

def test_fac7_friday_10_00_a_late_leg_of_a_bearish_journey(at):
    c = at(T(4, 10))
    assert c.daily.structure == "down"
    assert c.price < c.daily.previous_day_low                       # below Thursday's low 12951.5
    assert c.h4.direction == "BEARISH" and c.h4.move_start.startswith("4h swing high 13035.6")
    assert c.h4.move_adr >= D("1.4")
    assert c.hourly.direction == "down"


def test_fac8_friday_14_00_a_correction_arriving_at_major_resistance(at):
    c = at(T(4, 14))
    assert (c.h4.direction, c.h4.condition) == ("BEARISH", "CORRECTION_ACTIVE")
    assert (c.hourly.state, c.hourly.direction) == ("emerging trend", "up") and c.hourly.boundary == D("12951.5")
    b = c.nearest_barrier("buy")
    assert b.klass == "Major" and c.room("buy") <= D("15") and b.low <= D("13000") <= b.high
    near = [x for x in c.barriers_above() if x.klass == "Major" and x.low - c.price <= 30 * c.points_per_pip]
    assert any(x.low <= D("13010.1") <= x.high for x in near)       # the broken daily range floor / R3 area


def test_fac9_friday_evening_equal_highs_are_a_range_not_a_down_trend(at):
    for t in (T(4, 21), T(4, 21, 55)):
        c = at(t)
        assert c.hourly.state == "ranging" and c.hourly.upper == D("13012.7")


def test_fac10_monday_asia_the_hourly_layer_holds_through_the_5_minute_noise(store):
    eng = ContextEngine(SETTINGS, store)
    eng.advance(T(7, 0))
    eng.take_hourly_events()
    t, states = T(7, 0, 5), set()
    while t <= T(7, 8):
        c = eng.advance(t)
        states.add((c.hourly.state, c.hourly.direction))
        t += FIVE
    changes = [e for _, e in eng.take_hourly_events() if e["kind"] == "state change"]
    assert states == {("ranging", "none")} and changes == []
    assert (c.h4.direction, c.daily.structure) == ("BEARISH", "down")


def test_fac11_monday_08_40_breakout_into_major_resistance_below_the_4_hour_invalidation(at):
    c = at(T(7, 8, 45))                                             # the 08:40 candle's close
    assert (c.hourly.state, c.hourly.direction, c.hourly.boundary) == ("emerging trend", "up", D("13012.7"))
    near = SETTINGS.rejection.near_level_within_pips * c.points_per_pip
    zone = [b for b in c.barriers if b.klass == "Major" and b.low <= D("13010.1") <= b.high][0]
    assert zone.distance(c.price) <= near                           # at the zone (1.5 pips above its top)
    assert c.h4.direction == "BEARISH" and c.h4.invalidation == D("13038.6")
    assert c.pips(c.h4.invalidation - c.price) <= D("20")


def test_fac12_monday_09_25_false_breakout_back_in_the_range(at):
    c = at(T(7, 9, 25))
    assert c.hourly.state == "ranging" and "FALSE BREAKOUT" in c.hourly.reason
    assert [f["price"] for f in c.hourly.failed_extremes][-1] == 13020.5
    assert (c.h4.direction, c.h4.invalidation) == ("BEARISH", D("13038.6"))


@pytest.mark.parametrize("t", [T(7, 12), T(7, 16), T(8, 6, 35)])
def test_fac13_monday_and_tuesday_ranging_not_an_up_trend(at, t):
    c = at(t)
    assert c.hourly.state == "ranging"
    assert D("12972") <= c.hourly.lower <= D("12976") and D("13006") <= c.hourly.upper <= D("13021")


def test_fac14_every_layer_explains_itself(at):
    c = at(T(7, 9, 25))
    for layer in ("daily", "4-hour", "hourly", "barriers"):
        assert len(c.describe(layer)) > 20
    d = c.as_dict()
    assert d["barriers"]["above"] and d["barriers"]["below"] and d["h4"]["direction_evidence"]


# ---- Phase 2: the price journey (owner's approval, 8 December 2026: P2-D1 to P2-D6; P2-FAC-1 to P2-FAC-8) ----------
# (P2-FAC-1 and P2-FAC-2, determinism and known-at-time, are the FAC-1 and FAC-2 tests above: as_dict() carries the
# journey. P2-FAC-9 and P2-FAC-10 are technical: tests/technical/test_journey.py.)

def journey_events(store, start, end):
    eng = ContextEngine(SETTINGS, store)
    eng.advance(start)
    eng.take_hourly_events()
    out, t = [], start + FIVE
    while t <= end:
        eng.advance(t)
        out += [(w, e["kind"]) for w, e in eng.take_hourly_events() if e.get("layer") == "journey"]
        t += FIVE
    return out


def test_p2_fac2_the_origin_is_known_before_the_hourly_swing_is_confirmed(at):
    j = at(T(4, 12, 55)).journey                                    # the hourly swing low 12917.3 is known at 14:00
    assert (j.direction, j.origin, j.origin_utc) == ("up", D("12917.3"), T(4, 10, 15))


def test_p2_fac3_fridays_bearish_journey_its_pause_and_its_reversal(at, store):
    j = at(T(4, 10, 20)).journey
    assert (j.direction, j.origin, j.extreme) == ("down", D("13035.6"), D("12917.3"))   # origin Wed 2 Dec 11:45
    assert (j.travelled_pips, j.travelled_adr) == (D("118.3"), D("1.53"))
    assert at(T(4, 12, 20)).journey.status == "PAUSED"
    ev = journey_events(store, T(4, 12, 30), T(4, 12, 55))
    assert (T(4, 12, 50), "journey reversed") in ev and (T(4, 12, 50), "journey started") in ev


def test_p2_fac4_fridays_reversal_rally_through_one_major_zone_and_rejected_at_the_next(at):
    c = at(T(4, 12, 55))
    j = c.journey
    assert (j.relation_to_h4, j.structural_limit) == ("against", D("13038.6"))
    assert (j.destination.low, j.destination.high, j.remaining_near_pips, j.remaining_limit_pips) == \
        (D("12989.9"), D("13000"), D("35.7"), D("84.4"))
    j = at(T(4, 13, 40)).journey                                    # the 13:35 candle
    assert [z.low for z in j.passed] == [D("12989.9")]
    assert (j.status, j.destination.low, j.destination.high, j.destination_tests) == ("ARRIVED", D("13003.8"), D("13014.2"), 1)
    assert (j.extreme, j.travelled_pips, j.travelled_adr, j.remaining_limit_pips) == \
        (D("13012.7"), D("95.4"), D("1.23"), D("31.7"))
    j = at(T(4, 13, 55)).journey
    assert j.status == "REJECTED" and (j.rejected_at["low"], j.rejected_at["test"]) == (13003.8, 1)
    assert j.rejected_at["time_utc"] == "2026-12-04T13:50:00Z"


def test_p2_fac5_the_journey_holds_over_the_weekend(at):
    fri, sun = at(T(4, 21, 55)).journey, at(T(6, 21, 0)).journey
    assert (fri.direction, fri.origin, fri.extreme, fri.status, fri.destination_tests) == \
        (sun.direction, sun.origin, sun.extreme, sun.status, sun.destination_tests) == ("up", D("12917.3"), D("13012.7"), "REJECTED", 5)
    assert sun.live and sun.destination.overlap(fri.destination.low, fri.destination.high) >= 0   # redrawn, same zone


def test_p2_fac6_mondays_continuation_back_to_the_same_resistance_and_its_rejection(at):
    j = at(T(7, 8, 0)).journey                                      # the 07:55 close 12993.2
    assert (j.destination.low, j.destination.high) == (D("13007.6"), D("13018"))
    assert (j.remaining_near_pips, j.remaining_far_pips, j.remaining_limit_pips) == (D("14.4"), D("24.8"), D("45.4"))
    j = at(T(7, 8, 10)).journey
    assert (j.status, j.destination_tests) == ("ARRIVED", 6)        # tests 2-5: Friday afternoon's touches
    c = at(T(7, 8, 45))
    j = c.journey
    assert (j.status, j.origin, j.resumed_utc) == ("ARRIVED", D("12917.3"), T(7, 8, 40))
    assert [z.low for z in j.passed] == [D("12989.9")]               # Friday's; 13007.6-13018 is not passed
    assert (j.extreme, j.travelled_pips, j.travelled_adr, j.remaining_limit_pips) == \
        (D("13020.5"), D("103.2"), D("1.36"), D("19.1"))
    assert c.at_destination() and c.remaining("buy") == D("0") and c.journey_for("sell") is None
    j = at(T(7, 9, 45)).journey
    assert j.status == "REJECTED" and (j.rejected_at["low"], j.rejected_at["test"]) == (13007.6, 6)
    assert j.rejected_at["time_utc"] == "2026-12-07T09:40:00Z"


def test_p2_fac7_the_4_hour_journey_and_the_lower_high_on_tuesday(at):
    c = at(T(7, 12))
    assert (c.h4_journey.direction, c.h4_journey.origin, c.h4_journey.condition) == ("down", D("13035.6"), "CORRECTION_ACTIVE")
    c = at(T(8, 0, 5))
    assert (c.h4_journey.origin, c.h4_journey.invalidation) == (D("13020.5"), D("13023.5"))
    assert c.journey.structural_limit == D("13023.5")


def test_p2_fac8_every_journey_change_explains_itself(at):
    c = at(T(7, 9, 45))
    assert "rejected at Major 13007.6-13018" in c.journey.reason
    assert "up journey REJECTED from 12917.3" in c.describe("journey")
    d = c.as_dict()
    assert d["journey"]["origin"] == 12917.3 and d["h4_journey"]["direction"] == "down"


# ---- Phase 3: the market regime (owner's approval, 8 December 2026: P3-D1 to P3-D5 with P3-FAC-9 to P3-FAC-12; the
# ranging-market requirements PD-09). P3-FAC-1 (determinism, known-at-time) is FAC-1 and FAC-2 above: as_dict()
# carries the regime. P3-FAC-8 is technical: tests/technical/test_regime.py.

@pytest.fixture(scope="module")
def regime_rows(store):
    from analyser.context_report import timeline
    rows = timeline(SETTINGS, store, T(4, 0), T(8, 7, 50))
    return [r for r in rows if r["layer"] == "regime"]


def changes(rows):
    return [(r["time_utc"], r["to"], r["detail"].split(": ")[1]) for r in rows if r["kind"] == "regime change"]


@pytest.fixture(scope="module")
def with_timing(store):
    """The context at a time with the analyser's recorded 5-minute state beside it (R-5)."""
    from analyser.context_report import _M5, analyser_states
    journal = analyser_states(SETTINGS)

    def get(t):
        rows = [r for r in journal if r[0] + FIVE <= t]
        return context_at(SETTINGS, store, t, m5=_M5(rows[-1]) if rows else None)
    return get


def test_p3_fac2_and_fac3_friday_breakout_down_arrival_stall_rally_rejection_and_range(regime_rows):
    fri = [c for c in changes(regime_rows) if c[0] < T(5, 0)]
    assert fri == [
        (T(4, 5, 35), "EMERGING down", "breakout"),
        (T(4, 6, 5), "RANGING", "false breakout"),
        (T(4, 6, 20), "EMERGING down", "breakout"),
        (T(4, 8, 15), "AT BARRIER down", "arrival"),
        (T(4, 8, 55), "EMERGING down", "destination re-planned"),
        (T(4, 12, 15), "RANGING", "stall"),
        (T(4, 12, 50), "EMERGING up", "breakout"),
        (T(4, 13, 5), "RANGING", "false breakout"),
        (T(4, 13, 35), "AT BARRIER up", "breakout"),
        (T(4, 13, 50), "REVERSAL RISK up", "rejection"),
        (T(4, 15, 0), "AT BARRIER up", "arrival"),
        (T(4, 15, 5), "REVERSAL RISK up", "rejection"),
        (T(4, 15, 35), "RANGING", "stall"),
    ]


def test_p3_fac3_against_the_4_hour_journey_and_the_range_held_over_the_weekend(at):
    r = at(T(4, 12, 55)).regime
    assert (r.regime, r.direction, r.relation_to_h4) == ("EMERGING", "up", "against")
    r = at(T(4, 13, 40)).regime
    assert (r.regime, r.five_state, r.five_direction) == ("AT BARRIER", "possible reversal", "down")
    for t in (T(4, 21, 55), T(6, 21, 0)):
        r = at(t).regime
        assert (r.regime, r.range_low, r.range_high, r.since_utc) == ("RANGING", D("12917.3"), D("13012.7"),
                                                                       T(4, 15, 35))


def test_p3_fac4_monday_one_range_except_the_breakout_into_resistance(regime_rows):
    mon = [c for c in changes(regime_rows) if c[0] >= T(5, 0)]
    assert mon == [(T(7, 8, 40), "AT BARRIER up", "breakout"), (T(7, 9, 20), "RANGING", "false breakout")]


def test_p3_fac5_fifteen_changes_from_the_friday_range_each_with_its_cause(regime_rows):
    ch = [r for r in regime_rows if r["kind"] == "regime change"]
    assert len(ch) == 15
    assert all(r["detail"].split(": ")[1] not in ("", "structure") for r in ch)


def test_p3_fac6_tests_and_rejections_at_the_range_top_do_not_change_the_regime(regime_rows):
    edges = [(r["time_utc"], r["kind"]) for r in regime_rows if r["kind"] != "regime change"]
    for e in [(T(7, 9, 40), "rejected at the top"), (T(7, 11, 15), "testing the top"),
              (T(7, 11, 30), "rejected at the top"), (T(7, 13, 10), "rejected at the bottom")]:
        assert e in edges
    assert not [c for c in changes(regime_rows) if T(7, 9, 25) <= c[0] <= T(8, 7, 50)]


def test_p3_fac7_and_fac10_mondays_5_minute_trend_calls_are_timing_inside_the_range(with_timing):
    for t, state, direction in [(T(7, 10, 50), "emerging trend", "down"), (T(7, 11, 25), "emerging trend", "up")]:
        r = with_timing(t).regime
        assert (r.regime, r.five_state, r.timing_state, r.timing_direction) == ("RANGING", "ranging", state, direction)
        assert "inside RANGING" in r.disagreement and "not a new trend" in r.disagreement


def test_p3_fac9_tuesday_07_45_mid_range_inside_a_major_zone_after_the_rejection_at_the_top(with_timing):
    c = with_timing(T(8, 7, 45))
    r = c.regime
    assert (r.regime, r.range_low, r.range_high, r.position, r.since_utc) == ("RANGING", D("12975.3"), D("13007.0"),
                                                                              51, T(7, 9, 20))
    assert (r.top_zone.low, r.top_zone.high, r.bottom_zone.low, r.bottom_zone.high) == (
        D("12999.1"), D("13010.1"), D("12972.8"), D("12979.8"))
    e = r.last_edge
    assert (e.edge, e.kind, e.time_utc, e.test, e.extreme) == ("top", "rejected", T(8, 7, 30), 2, D("12998.1"))
    assert [(b.low, b.high, b.klass) for b in c.barriers_inside()] == [(D("12987.9"), D("12997.9"), "Major")]
    assert (r.timing_state, r.timing_direction) == ("emerging trend", "down") and "position 51" in r.disagreement


def test_p3_fac11_genuine_breakouts_change_the_regime_and_false_ones_return_it(regime_rows):
    ch = changes(regime_rows)
    for t in (T(4, 5, 35), T(4, 6, 20), T(4, 12, 50), T(4, 13, 35), T(7, 8, 40)):
        assert any(c[0] == t and c[2] == "breakout" for c in ch)
    for t in (T(4, 6, 5), T(4, 13, 5), T(7, 9, 20)):
        assert (t, "RANGING", "false breakout") in ch


@pytest.mark.parametrize("t, position", [
    (T(7, 6, 20), 74), (T(7, 8, 0), 79), (T(7, 8, 20), 94), (T(7, 9, 40), 78), (T(7, 10, 45), 57),
    (T(7, 11, 20), 83), (T(7, 11, 35), 71), (T(7, 12, 50), 30), (T(7, 13, 15), 29), (T(7, 15, 55), 41),
    (T(7, 17, 10), 58), (T(8, 7, 45), 51)])
def test_p3_fac12_what_phase_4_needs_at_each_acceptance_example(at, t, position):
    r = at(t).regime
    assert (r.regime, r.position) == ("RANGING", position)
    assert r.range_low is not None and r.top_zone is not None and r.bottom_zone is not None
    assert r.last_edge is not None
