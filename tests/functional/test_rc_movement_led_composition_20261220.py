"""Release candidate rc/movement-led-20261220: the strategy-recovery switches composed (owner, 20 December 2026:
"Combine completed builds into an isolated integrated release candidate"; unified-architecture session's condition:
each bypass touches only its own strategy, and RT-1's range_regime_decides keeps its place).

BREAKOUT_HOURLY_RANGE_SETUP and SLOW_GRIND_HOURLY_STRUCTURE both on: each strategy reads its own branch of allowed()'s
chain, every other strategy reads exactly what it reads with both off, and in RANGING RT-1 still decides first."""

from types import SimpleNamespace

import pytest

import structure_watch.classify as K
from strategies.common import (BOLLINGER_BOUNCE, BREAKOUT, EMA_PULLBACK, LEVEL_REVERSAL, RANGE_TRADE, SLOW_GRIND)
from tests.functional.test_slow_grind_hourly_structure_20261220 import an, hourly, reasons, with_hourly
from tests.technical.test_admission_corrections_20261218 import in_range, sw, trend_up
from tests.technical.test_range_corrections import S  # noqa: F401

TABLE = "the analyser's state is"
STATES = (an("emerging trend", "down"), an("trend", "down"), an("trend", "up"), an("consolidation", "none"),
          an("ranging", "none"))


def both(S, breakout=True, slow_grind=True):
    s = sw(S)
    s.sections["switches"] = SimpleNamespace(**(vars(s.sections["switches"]) | {
        "breakout_hourly_range_setup": breakout, "slow_grind_hourly_structure": slow_grind}))
    return s


def test_the_breakout_never_reads_the_table_with_both_on(S):
    c = with_hourly(trend_up(), hourly(K.EST_DOWN, K.DOWN))
    for state in STATES:
        for d in ("buy", "sell"):
            assert not any(TABLE in r for r in reasons(both(S), BREAKOUT, d, state, c))
            # and the slow grind's switch does not change the breakout's answer
            assert reasons(both(S), BREAKOUT, d, state, c) == reasons(both(S, slow_grind=False), BREAKOUT, d, state, c)


def test_the_slow_grind_reads_the_hourly_movement_with_both_on(S):
    c = with_hourly(trend_up(), hourly(K.EST_UP, K.UP))
    for state in STATES:
        assert not any(TABLE in r for r in reasons(both(S), SLOW_GRIND, "buy", state, c))
        assert reasons(both(S), SLOW_GRIND, "sell", state, c)                 # against the hourly movement: refused
        for d in ("buy", "sell"):
            assert reasons(both(S), SLOW_GRIND, d, state, c) == \
                reasons(both(S, breakout=False), SLOW_GRIND, d, state, c)


@pytest.mark.parametrize("strategy", [EMA_PULLBACK, RANGE_TRADE, LEVEL_REVERSAL, BOLLINGER_BOUNCE])
def test_every_other_strategy_is_unchanged_with_both_on(S, strategy):
    for c in (with_hourly(trend_up(), hourly(K.EST_UP, K.UP)), with_hourly(in_range(), hourly(K.RANGING, K.NONE))):
        for state in STATES:
            for d in ("buy", "sell"):
                assert reasons(both(S), strategy, d, state, c) == \
                    reasons(both(S, breakout=False, slow_grind=False), strategy, d, state, c)


def test_rt1_keeps_its_place_in_ranging_with_both_on(S):
    c = with_hourly(in_range(), hourly(K.RANGING, K.NONE))
    for state in STATES:
        for strategy in (RANGE_TRADE, LEVEL_REVERSAL):
            for d in ("buy", "sell"):
                assert not any(TABLE in r for r in reasons(both(S), strategy, d, state, c, price="12990"))
