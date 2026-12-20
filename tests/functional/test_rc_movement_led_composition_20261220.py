"""Release candidate rc/movement-led-20261220: the strategy-recovery switches composed (owner, 20 December 2026:
"Combine completed builds into an isolated integrated release candidate"; unified-architecture session's condition:
each bypass touches only its own strategy, and RT-1's range_regime_decides keeps its place).

BREAKOUT_HOURLY_RANGE_SETUP and the level reversal's recovery switches on: each strategy reads its own branch of
allowed()'s chain, every other strategy reads exactly what it reads with them off, and in RANGING RT-1 still decides
first. The superseded SLOW_GRIND_HOURLY_STRUCTURE gate was removed from the release candidate (owner, 20 December 2026:
"Remove the superseded Slow Grind hourly admission gate at the next material integration"): the slow grind reads the
analyser's table exactly as before."""

from decimal import Decimal as D
from types import SimpleNamespace

import pytest

import structure_watch.classify as K
from strategies.common import (BOLLINGER_BOUNCE, BREAKOUT, EMA_PULLBACK, LEVEL_REVERSAL, RANGE_TRADE, SLOW_GRIND,
                               allowed)
from tests.technical.test_admission_corrections_20261218 import in_range, sw, trend_up
from tests.technical.test_range_corrections import S  # noqa: F401

TABLE = "the analyser's state is"


def hourly(state, direction, trend=None):
    return SimpleNamespace(state=state, direction=direction, trend=trend, upper=None, lower=None, boundary=None,
                           since_utc=None, reason="", consolidation=False, failed_extremes=())


def with_hourly(c, h):
    c.hourly = h
    return c


def an(state="emerging trend", direction="down"):
    return SimpleNamespace(state=state, direction=direction, trend_type=None, since=None)


def reasons(s, strategy, direction, state, context, price="13008"):
    return allowed(s, strategy, direction, D(price), state, None, None, None, context)[0]


STATES = (an("emerging trend", "down"), an("trend", "down"), an("trend", "up"), an("consolidation", "none"),
          an("ranging", "none"))
LR = ("level_reversal_hourly_structure", "level_reversal_side_check", "level_reversal_own_level_in_range",
      "level_reversal_own_level_reach")


def every(S, breakout=True, lr=True):
    s = sw(S)
    s.sections["switches"] = SimpleNamespace(**(vars(s.sections["switches"]) | {"breakout_hourly_range_setup": breakout}
                                                | {k: lr for k in LR}))
    return s


def contexts():
    return (with_hourly(trend_up(), hourly(K.EST_UP, K.UP)), with_hourly(trend_up(), hourly(K.EST_DOWN, K.DOWN)),
            with_hourly(in_range(), hourly(K.RANGING, K.NONE)))


def test_the_slow_grind_gate_is_gone():
    import strategies.common as common
    from config.switches import OPTIONAL, SWITCHES
    assert not hasattr(common, "slow_grind_hourly_decides")
    assert "SLOW_GRIND_HOURLY_STRUCTURE" not in SWITCHES and "SLOW_GRIND_HOURLY_STRUCTURE" not in OPTIONAL


def test_the_breakout_never_reads_the_table(S):
    for c in contexts():
        for state in STATES:
            for d in ("buy", "sell"):
                assert not any(TABLE in r for r in reasons(every(S, lr=False), BREAKOUT, d, state, c))


@pytest.mark.parametrize("strategy", [SLOW_GRIND, EMA_PULLBACK, RANGE_TRADE, BOLLINGER_BOUNCE])
def test_the_switches_touch_no_other_strategy(S, strategy):
    for c in contexts():
        for state in STATES:
            for d in ("buy", "sell"):
                assert reasons(every(S), strategy, d, state, c) == \
                    reasons(every(S, breakout=False, lr=False), strategy, d, state, c)


def test_the_level_reversal_switches_do_not_change_the_breakout(S):
    for c in contexts():
        for state in STATES:
            for d in ("buy", "sell"):
                assert reasons(every(S), BREAKOUT, d, state, c) == reasons(every(S, lr=False), BREAKOUT, d, state, c)


def test_the_level_reversal_reads_no_table_and_ignores_the_breakout_switch(S):
    for c in contexts():
        for state in STATES:
            for d in ("buy", "sell"):
                got = reasons(every(S), LEVEL_REVERSAL, d, state, c, price="12990")
                assert not any(TABLE in r for r in got)
                assert got == reasons(every(S, breakout=False), LEVEL_REVERSAL, d, state, c, price="12990")


def test_rt1_keeps_its_place_in_ranging_with_every_switch_on(S):
    c = with_hourly(in_range(), hourly(K.RANGING, K.NONE))
    for state in STATES:
        for strategy in (RANGE_TRADE, LEVEL_REVERSAL, BOLLINGER_BOUNCE):
            for d in ("buy", "sell"):
                assert not any(TABLE in r for r in reasons(every(S), strategy, d, state, c, price="12990"))
