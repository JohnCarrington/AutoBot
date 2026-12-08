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
