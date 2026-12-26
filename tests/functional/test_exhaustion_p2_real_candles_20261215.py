"""Exhaustion P-2 (owner, 15 December 2026; ANALYSER_SLOW_TREND_FAILED_EXTENSION) on the REAL stored GBPUSD candles,
through the analyser's own start-up replay, with production's switches of 15 December 2026 (5b5019e:
ANALYSER_SLOW_TREND on). States only: no trades, no results. Reads the store only; never contacts IG. Times UTC (= UK in
November and December).

These record what the approved rule DOES on the reference days of
exhaustion_continuation_reversal_investigation_20261215.md section 11; they are not tuned to them.

  a. the switch off: exactly production (the switch left out of the file gives the same states);
  b. 14 December, P-2: the emerging trend down settles into consolidation at 19:15 after the 18:00 low (the failed
     extension), where production keeps it to 21:00; no possible reversal comes from it;
  d. 14 December: the 08:46, 08:47, 08:51, 11:21 and 14:30 entries' states are unchanged;
  e. 8 December (ST-2's own case): P-2 keeps the slow trend up from 17:20 to 21:55;
  f. 23 November: P-2 changes nothing;
  g. 15 December 00:48 slow grind: trend down.

Split on 16 December 2026 (owner, option (a)) from test_exhaustion_p1_p2_real_candles_20261215.py: the P-2 cases and
assertions unchanged (lettering kept); the P-1 cases (c, and the P-1 parts of b, d, e, f, g) are kept with P-1 on branch
analyser-p1-structural-restart-retained-20261216."""

import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from analyser.market_state import StateTracker
from analyser.states import CONSOLIDATION, DOWN, EMERGING, POSSIBLE_REVERSAL, TREND, UP
from config.settings_loader import load_settings
from prices.store import CandleStore

UTC = timezone.utc
P2 = "ANALYSER_SLOW_TREND_FAILED_EXTENSION"
PROD_20261215 = {
    # Required v1.15 .env values; previously held in settings.toml.
    "SIZE_GBP_PER_PIP": "10",
    "CLOSE_ALL_TRADES_AT": "20:30",
    "TAKE_PROFIT_PIPS_EMA_PULLBACK": "30",
    "STOP_LOSS_PIPS_SLOW_GRIND": "15",
    "TAKE_PROFIT_PIPS_SLOW_GRIND": "20",
    "STOP_LOSS_PIPS_BREAKOUT": "12",
    "TAKE_PROFIT_PIPS_BREAKOUT": "50",
    "STOP_LOSS_PIPS_ASIAN_RANGE_BREAKOUT": "12",
    "STOP_LOSS_PIPS_NEW_YORK_OPEN_REVERSAL": "12",
    "MIN_STOP_PIPS_SESSION_SWEEP": "12",
    "STOP_BEYOND_FURTHEST_PIPS_SESSION_SWEEP": "1",
    "STOP_BEYOND_FURTHEST_PIPS_LEVEL_REVERSAL": "6",
    "TAKE_PROFIT_PIPS_LEVEL_REVERSAL": "20",
    "STOP_LOSS_PIPS_LSR": "18",
    "INITIAL_TRAIL_PIPS_MOMENTUM": "30",

    "TRADING": "on",
    "PAIRS_ON": "GBPUSD",
    "NEW_TRADES_FROM": "06:00",
    "NEW_TRADES_UNTIL": "20:30",
    "STRATEGY_SLOW_GRIND": "on",
    "STRATEGY_BREAKOUT": "on",
    "STRATEGY_EMA_PULLBACK": "on",
    "STRATEGY_BOLLINGER_BOUNCE": "off",
    "STRATEGY_LEVEL_REVERSAL": "on",
    "STRATEGY_RANGE_TRADE": "on",
    "STRATEGY_ASIAN_RANGE_BREAKOUT": "off",
    "STRATEGY_SESSION_SWEEP": "off",
    "STRATEGY_NEW_YORK_OPEN_REVERSAL": "off",
    "STOP_LOSS_PIPS": "12",
    "STOP_LOSS_PIPS_EMA_PULLBACK": "12",
    "TAKE_PROFIT_PIPS": "100",
    "PLANNER_OBSERVE": "on",
    "STP_OPPORTUNITIES": "on",
    "STP_BIDIRECTIONAL": "on",
    "STP_AUTHORISES_ENTRIES": "off",
    "ONE_SIGNAL_ONE_TRADE": "off",
    "STRATEGY_BOLLINGER_BOUNCE_5M": "off",
    "STRATEGY_LSR": "on",
    "STRATEGY_MOMENTUM": "on",
    "EMA_PULLBACK_TRADING_HOURS": "off",
    "EMA_PULLBACK_ONE_AT_A_TIME": "off",
    "HOURLY_CONTEXT": "off",
    "RSI_STRETCH": "off",
    "TREND_DAY_RSI_OFF": "off",
    "EMERGING_LADDER": "on",
    "ENTRY_NEAR_EMA8": "off",
    "PULLBACK_ENTRY": "off",
    "COUNTER_TREND_TIRING": "on",
    "COUNTER_TREND_EMERGING": "on",
    "COUNTER_TREND_HOURLY_CONFIRMED": "on",
    "TREND_ENDS_IN_CONSOLIDATION": "off",
    "EMA_PULLBACK_TREND_ONLY": "off",
    "EMA_PULLBACK_SLOPE_DIRECTION": "off",
    "EMA_PULLBACK_RECHECK_AT_OPEN": "off",
    "EMA_PULLBACK_NO_R3_S3": "off",
    "EMA_PULLBACK_ENTRY_PULLBACK_CANDLE": "off",
    "EMA_PULLBACK_NO_HOURLY_GAP_MIN": "off",
    "ANALYSER_TREND_HOLDS_TO_100EMA": "off",
    "ANALYSER_CONSOLIDATION_FIRST": "off",
    "ANALYSER_CONSOLIDATION_ENDS_ON_BREAKOUT": "off",
    "STP_KEEPS_CONSOLIDATION": "off",
    "OPPOSITE_POSITION_RULE": "all",
    "BOUNCE_ONLY_NEAR_TIMES": "off",
    "EMA_PULLBACK_TP100_LOCK": "on",
    "STRUCTURE_OBSERVE": "on",
    "STRATEGY_STP_STRUCTURAL": "on",
    "MARKET_CONTEXT": "on",
    "REGIME_ADMISSION": "on",
    "REGIME_MANAGEMENT": "on",
    "REGIME_EXHAUSTION": "on",
    "RANGE_REGIME_TIMING": "on",
    "EDGE_ENTRY": "on",
    "EDGE_REACH": "on",
    "TREND_STRATEGIES_INDEPENDENT": "on",
    "STP_SPREAD_AWARE_EXITS": "on",
    "STP_SINGLE_TARGET_PROTECTION": "on",
    "STP_BREAK_EVEN_STEPPING": "on",
    "STP_STRUCTURAL_ZONE_ENTRY": "on",
    "STP_EXACT_DESTINATION": "on",
    "STP_ZONE_ENTRY_VISIT_DEPARTURE": "on",
    "STP_ZONE_ENTRY_BOLLINGER_EXCEPTION": "on",
    "STP_MINIMUM_ZONE_WIDTH": "off",
    "ANALYSER_SLOW_TREND": "on",
    "MOMENTUM_NEWS_NO_OPENS": "on"
}


def settings(**sw):
    p = Path(tempfile.mkdtemp()) / "switches.env"
    p.write_text("".join(f"{k}={v}\n" for k, v in (PROD_20261215 | sw).items()))
    return load_settings(switches_from=p).for_pair("GBPUSD")


OFF = settings()
pytestmark = pytest.mark.skipif(not (OFF.candles.folder / "5m").is_dir(),
                                reason="the real candle store is only on the server")
VARIANTS = {"off": {}, "absent": None, "p2": {P2: "on"}}


def T(m, d, h, mi=0):
    return datetime(2026, m, d, h, mi, tzinfo=UTC)


_RUNS: dict = {}


def changes(variant, end):
    key = (variant, end)
    if key not in _RUNS:
        if VARIANTS[variant] is None:
            p = Path(tempfile.mkdtemp()) / "switches.env"
            p.write_text("".join(f"{k}={v}\n" for k, v in PROD_20261215.items() if k != P2))
            s = load_settings(switches_from=p).for_pair("GBPUSD")
        else:
            s = settings(**VARIANTS[variant])
        t = StateTracker(s, CandleStore(s.candles.folder, s.candles.compress_after_days))
        t.replay(end)
        _RUNS[key] = list(t.changes)
    return _RUNS[key]


def at(variant, end, when):
    """(state, direction) of the last finished candle before `when` (a trade's decision)."""
    b = [c for c in changes(variant, end) if c.time <= when - timedelta(minutes=5)]
    return (b[-1].state, b[-1].direction) if b else (CONSOLIDATION, "none")


def between(variant, end, a, b):
    return [(c.time, c.state, c.direction, c.reason) for c in changes(variant, end) if a <= c.time <= b]


D14, D8, D23, D15 = T(12, 14, 21, 5), T(12, 8, 22, 0), T(11, 23, 17, 0), T(12, 15, 1, 0)


def test_a_both_off_is_production():
    for end in (D14, D8, D23):
        assert [c.as_dict() for c in changes("off", end)] == [c.as_dict() for c in changes("absent", end)]


def test_b_14_december_the_failed_extension_settles_into_consolidation_at_19_15():
    variant = "p2"
    off = between("off", D14, T(12, 14, 17, 30), T(12, 14, 21))
    assert off == []                                            # production: emerging trend down throughout
    got = between(variant, D14, T(12, 14, 17, 30), T(12, 14, 21))
    assert got[0][:3] == (T(12, 14, 19, 15), CONSOLIDATION, "none") and "settled into consolidation" in got[0][3]
    assert not [g for g in got if g[1] == POSSIBLE_REVERSAL or (g[1] == EMERGING and g[2] == UP)]


@pytest.mark.parametrize("hh, mm", [(8, 46), (8, 47), (8, 51), (11, 21), (14, 30)])
def test_d_14_december_the_morning_and_14_30_entries_are_unchanged(hh, mm):
    for v in ("p2",):
        assert at(v, D14, T(12, 14, hh, mm)) == at("off", D14, T(12, 14, hh, mm))


def test_e_8_december_p2_keeps_the_slow_trend():
    for v in ("off", "p2"):
        got = between(v, D8, T(12, 8, 16), T(12, 8, 22))
        assert (T(12, 8, 17, 20), TREND, UP) in [g[:3] for g in got]
        assert at(v, D8, T(12, 8, 19, 15)) == (TREND, UP)


def test_f_23_november_p2_changes_nothing():
    assert [c.as_dict() for c in changes("p2", D23)] == [c.as_dict() for c in changes("off", D23)]
    assert at("off", D23, T(11, 23, 10, 57)) == (TREND, DOWN)


def test_g_15_december_00_48_slow_grind_state_is_trend_down_everywhere():
    for v in ("off", "p2"):
        assert at(v, D15, T(12, 15, 0, 48)) == (TREND, DOWN)
