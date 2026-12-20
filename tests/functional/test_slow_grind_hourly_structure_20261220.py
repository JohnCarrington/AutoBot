"""SLOW_GRIND_HOURLY_STRUCTURE (off if left out; owner's programme, 20 December 2026: Market Intelligence structure
replaces the analyser as the slow grind's admission; trace ~/research/slow_grind_trace_20261220).

While on, for the slow grind only, the analyser's state table (ALLOWED_IN[SLOW_GRIND] = {TREND: "trend"}, with its "in
the trend's direction") is replaced by the Market Context hourly layer's movement direction:
  established up / down trend -> up / down; temporary correction -> the corrected trend (its `trend`, not the
  correction's `direction`); emerging trend and developing reversal -> their `direction`; ranging and not enough
  structure -> none (refused).
No context or no hourly layer: the state table decides, as before. range_admission() and everything after the table
still run, so admission correction A (SLOW_GRIND_RANGING_REFUSAL) still refuses RANGING with A-1's own text. Every other
strategy keeps the state table. Off: exactly as before."""

import tempfile
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

import structure_watch.classify as K
from config.settings_loader import load_settings
from strategies.common import (BREAKOUT, EMA_PULLBACK, SLOW_GRIND, Candidate, allowed, check, hourly_movement)
from tests.technical.test_admission_corrections_20261218 import in_range, sw, trend_up
from tests.technical.test_range_corrections import S  # noqa: F401

UTC = timezone.utc
A1 = "moves within the range are not a trend (continuation waits for a confirmed breakout)"
TABLE = "the analyser's state is"
SWITCH = "SLOW_GRIND_HOURLY_STRUCTURE"


def hourly(state, direction, trend=None):
    return SimpleNamespace(state=state, direction=direction, trend=trend, upper=None, lower=None, boundary=None,
                           since_utc=None, reason="", consolidation=False, failed_extremes=())


def with_hourly(c, h):
    c.hourly = h
    return c


def an(state="emerging trend", direction="down"):
    return SimpleNamespace(state=state, direction=direction, trend_type=None, since=None)


def on(S, flag=True, a=False):
    """The admission-correction tests' switches (TREND_STRATEGIES_INDEPENDENT and the programme on), A as given, and
    SLOW_GRIND_HOURLY_STRUCTURE as given."""
    s = sw(S, slow_grind_ranging_refusal=a)
    s.sections["switches"] = SimpleNamespace(**(vars(s.sections["switches"]) | {"slow_grind_hourly_structure": flag}))
    return s


def reasons(s, strategy, direction, state, context, price="13008"):
    return allowed(s, strategy, direction, D(price), state, None, None, None, context)[0]


# hourly state -> movement; correction reads `trend`, never the correction's `direction`
CASES = [(hourly(K.EST_UP, K.UP), "up"), (hourly(K.EST_DOWN, K.DOWN), "down"),
         (hourly(K.CORRECTION, K.DOWN, trend=K.UP), "up"), (hourly(K.CORRECTION, K.UP, trend=K.DOWN), "down"),
         (hourly(K.EMERGING, K.UP), "up"), (hourly(K.EMERGING, K.DOWN), "down"),
         (hourly(K.REVERSAL, K.DOWN, trend=K.UP), "down"), (hourly(K.REVERSAL, K.UP, trend=K.DOWN), "up"),
         (hourly(K.RANGING, K.NONE), None), (hourly(K.NOT_YET, K.NONE), None)]


def test_the_switch_is_off_if_left_out_and_reads_on(pretend_switches, tmp_path):
    assert load_settings(switches_from=pretend_switches).switches.slow_grind_hourly_structure is False
    p = tmp_path / "s.env"
    p.write_text(pretend_switches.read_text() + f"{SWITCH}=on\n")
    assert load_settings(switches_from=p).switches.slow_grind_hourly_structure is True


def test_the_state_names_are_the_classifiers():
    from strategies import common
    assert (common.HOURLY_EST_UP, common.HOURLY_EST_DOWN, common.HOURLY_CORRECTION, common.HOURLY_EMERGING,
            common.HOURLY_REVERSAL) == (K.EST_UP, K.EST_DOWN, K.CORRECTION, K.EMERGING, K.REVERSAL)


@pytest.mark.parametrize("h,moving", CASES)
def test_each_hourly_state_maps_to_its_movement_direction(h, moving):
    assert hourly_movement(h) == moving


@pytest.mark.parametrize("h,moving", CASES)
@pytest.mark.parametrize("state", [an("emerging trend", "down"), an("trend", "up"), an("trend", "down"),
                                   an("consolidation", "none"), an("ranging", "none")])
def test_switch_off_is_exactly_as_before(S, h, moving, state):
    c = with_hourly(trend_up(), h)
    for d in ("buy", "sell"):
        assert reasons(on(S, False), SLOW_GRIND, d, state, c) == reasons(sw(S), SLOW_GRIND, d, state, c)
        assert reasons(on(S, False), SLOW_GRIND, d, state, c) == reasons(sw(S), SLOW_GRIND, d, state, None)


@pytest.mark.parametrize("h,moving", CASES)
@pytest.mark.parametrize("state", [an("emerging trend", "down"), an("trend", "up"), an("trend", "down"),
                                   an("consolidation", "none")])
def test_switch_on_admits_with_the_movement_and_refuses_against_it_or_without_one(S, h, moving, state):
    c = with_hourly(trend_up(), h)                       # regime TREND up: nothing of A applies
    for d in ("buy", "sell"):
        why = reasons(on(S), SLOW_GRIND, d, state, c)
        assert not any(TABLE in w or "only in the trend's direction" in w for w in why)   # the table is not applied
        if moving is not None and d == ("buy" if moving == "up" else "sell"):
            assert why == []
        else:
            assert len(why) == 1 and SWITCH in why[0] and f"the hourly structure is {h.state} {h.direction}" in why[0]
            assert ("no movement direction" in why[0]) == (moving is None)


def test_the_correction_reads_the_corrected_trend_and_says_so(S):
    c = with_hourly(trend_up(), hourly(K.CORRECTION, K.DOWN, trend=K.UP))
    assert reasons(on(S), SLOW_GRIND, "buy", an("emerging trend", "down"), c) == []
    (why,) = reasons(on(S), SLOW_GRIND, "sell", an("trend", "down"), c)
    assert why == ("the hourly structure is temporary correction down (correcting the up trend): slow grind only in "
                   "the hourly movement's direction up (SLOW_GRIND_HOURLY_STRUCTURE)")


@pytest.mark.parametrize("c", [None, SimpleNamespace(hourly=None, regime=None)])
def test_no_context_or_no_hourly_layer_the_state_table_decides(S, c):
    for state in (an("emerging trend", "down"), an("trend", "down"), an("trend", "up")):
        for d in ("buy", "sell"):
            assert reasons(on(S), SLOW_GRIND, d, state, c) == reasons(sw(S), SLOW_GRIND, d, state, c)
    cand = Candidate(SLOW_GRIND, "sell", datetime(2026, 12, 8, 9, tzinfo=UTC), D("13008"), [])
    idea = check(on(S), "GBPUSD", cand, an("emerging trend", "down"), None, None, c)
    assert not idea.allowed and TABLE in idea.blocked_by
    assert any("no Market Context hourly layer: the analyser's state table decides" in x for x in idea.steps)


@pytest.mark.parametrize("flag", [False, True])
def test_a_still_refuses_ranging_with_its_own_text(S, flag):
    s = on(S, flag, a=True)
    for d in ("buy", "sell"):
        why = reasons(s, SLOW_GRIND, d, an("trend", "up" if d == "buy" else "down"), in_range(), price="12990")
        assert why and why[-1].endswith(A1)


def test_ranging_regime_with_the_hourly_trend_in_the_ideas_direction_is_still_refused_by_a(S):
    """Owner of admission corrections A-C (20 December 2026): the hourly layer and the regime can disagree; A runs."""
    c = with_hourly(in_range(), hourly(K.EST_UP, K.UP))
    s = on(S, a=True)
    why = reasons(s, SLOW_GRIND, "buy", an("emerging trend", "down"), c, price="12990")
    assert len(why) == 1 and why[0].endswith(A1) and why[0].startswith("regime RANGING")
    cand = Candidate(SLOW_GRIND, "buy", datetime(2026, 12, 8, 9, tzinfo=UTC), D("12990"), [])
    idea = check(s, "GBPUSD", cand, an("emerging trend", "down"), None, None, c)
    assert not idea.allowed and idea.blocked_by.endswith(A1)
    assert any("hourly structure established up trend up" in x and SWITCH in x for x in idea.steps)


@pytest.mark.parametrize("strategy", [BREAKOUT, EMA_PULLBACK])
def test_other_strategies_still_get_the_state_table(S, strategy):
    c = with_hourly(trend_up(), hourly(K.EST_UP, K.UP))
    for state in (an("emerging trend", "down"), an("trend", "down"), an("consolidation", "none")):
        for d in ("buy", "sell"):
            assert reasons(on(S), strategy, d, state, c) == reasons(sw(S), strategy, d, state, c)


# ---- real stored candles ---------------------------------------------------------------------------------------------

from tests.functional.test_range_corrections_real_candles import PROD_20261208, store  # noqa: E402,F401
from tests.functional.test_regime_admission_real_candles import BASE  # noqa: E402

real = pytest.mark.skipif(not (BASE.candles.folder / "5m").is_dir(), reason="the real candle store is only on the server")
PROGRAMME = ("MARKET_CONTEXT", "REGIME_ADMISSION", "REGIME_MANAGEMENT", "REGIME_EXHAUSTION", "RANGE_REGIME_TIMING",
             "EDGE_ENTRY", "EDGE_REACH", "TREND_STRATEGIES_INDEPENDENT", "BREAKOUT_AT_BARRIER_REFUSAL",
             "SLOW_GRIND_RANGING_REFUSAL", "REJECTION_ARRIVED_REFUSAL", "LEVEL_REVERSAL_CHASE_LIMIT_KEPT")


def real_settings(flag):
    s = dict(PROD_20261208) | {k: "on" for k in PROGRAMME} | {SWITCH: "on" if flag else "off"}
    p = Path(tempfile.mkdtemp()) / "switches.env"
    p.write_text("".join(f"{k}={v}\n" for k, v in s.items()))
    return load_settings(switches_from=p).for_pair("GBPUSD")


@real
def test_real_26_october_06_05_sell_refused_by_the_table_is_admitted_by_the_hourly_down_trend(store):
    """Trace idea 7 (~/research/slow_grind_trace_20261220/out/trace.md): sell 13371.1 at 06:05 UTC on 26 October 2026,
    analyser emerging trend up (refused by the state table), hourly layer established down trend, regime AT BARRIER
    down (A refuses RANGING only)."""
    from analyser.context import ContextBefore
    t = datetime(2026, 10, 26, 6, 5, tzinfo=UTC)
    c = ContextBefore(real_settings(False), store)(t)
    assert (c.hourly.state, c.hourly.direction, c.regime.regime) == (K.EST_DOWN, K.DOWN, "AT BARRIER")
    cand = Candidate(SLOW_GRIND, "sell", t, D("13371.1"), [])
    state = an("emerging trend", "up")
    off = check(real_settings(False), "GBPUSD", cand, state, None, None, c)
    assert not off.allowed and off.blocked_by == "the analyser's state is emerging trend, which does not allow slow grind"
    got = check(real_settings(True), "GBPUSD", cand, state, None, None, c)
    assert got.allowed and not got.blocked_by
    assert any("hourly structure established down trend down" in x for x in got.steps)
    assert check(real_settings(True), "GBPUSD", Candidate(SLOW_GRIND, "buy", t, D("13371.1"), []), state, None, None,
                 c).allowed is False


@real
def test_real_18_december_08_20_slow_grind_sell_is_still_refused_both_ways(store):
    """Admission corrections A's live case (tests/functional/test_admission_corrections_real_candles_20261218.py):
    the 08:20 sell in RANGING 12711.6-12803.2; the hourly layer is ranging too."""
    from analyser.context import ContextBefore
    t = datetime(2026, 12, 18, 8, 20, tzinfo=UTC)
    c = ContextBefore(real_settings(False), store)(t)
    cand = Candidate(SLOW_GRIND, "sell", t, D("12782.5"), [])
    for flag in (False, True):
        for state in (an("trend", "down"), an("emerging trend", "down")):
            idea = check(real_settings(flag), "GBPUSD", cand, state, None, None, c)
            assert not idea.allowed
            assert idea.blocked_by.endswith("regime RANGING 12711.6-12803.2: moves within the range are not a trend "
                                            "(continuation waits for a confirmed breakout)")
