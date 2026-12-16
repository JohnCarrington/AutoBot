"""Post-exhaustion consolidation, PEC (owner, 15 December 2026; ANALYSER_POST_EXHAUSTION_CONSOLIDATION) on the REAL
stored GBPUSD candles, through the analyser's own start-up replay, with production's switches of 15 December 2026
(5b5019e). States only: no trades, no results. Reads the store only; never contacts IG. Times UTC.

Variants: production ("off"), P-2 alone ("p2"), P-2 with PEC ("p2pec"), PEC alone ("pec"). These record what the
approved design does; they are not tuned to the reference days.

  a. PEC off is production (the switch left out gives the same states);
  b. 14 December, P-2 with PEC: consolidation at 19:15 after the failed extension (extreme 12839.6); no emerging-trend
     restart down at 19:25, 19:45, 20:10 or 20:45 (rejections closing above the extreme); the state at the 19:38
     EMA pullback sell is consolidation (refused by the state table); the next restart is the 21:55 breakout down;
     no possible reversal or emerging trend up from the exhaustion;
  c. 14 December: the 08:46, 08:47, 08:51, 11:21 and 14:30 entries' states are unchanged; 15 December 00:48 slow
     grind: trend down;
  d. 8 December (ST-2's case) and 23 November: P-2 with PEC gives exactly P-2's states (no failed-extension
     consolidation there);
  e. the two breakout sells P-2 re-admits (10 November 09:10, 10 December 11:25): still emerging down with PEC (an
     opposite-direction breakout is not touched by PEC);
  f. PEC without P-2 (slow trend on): 14 December evening exactly production (ST-2 keeps the emerging trend, so no
     failed-extension consolidation begins)."""

import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from analyser.market_state import StateTracker
from analyser.states import CONSOLIDATION, DOWN, EMERGING, POSSIBLE_REVERSAL, TREND, UP
from config.settings_loader import load_settings
from prices.store import CandleStore
from tests.functional.test_exhaustion_p2_real_candles_20261215 import P2, PROD_20261215

UTC = timezone.utc
PEC = "ANALYSER_POST_EXHAUSTION_CONSOLIDATION"


def settings(**sw):
    p = Path(tempfile.mkdtemp()) / "switches.env"
    p.write_text("".join(f"{k}={v}\n" for k, v in (PROD_20261215 | sw).items()))
    return load_settings(switches_from=p).for_pair("GBPUSD")


OFF = settings()
pytestmark = pytest.mark.skipif(not (OFF.candles.folder / "5m").is_dir(),
                                reason="the real candle store is only on the server")
VARIANTS = {"off": {PEC: "off"}, "absent": {}, "p2": {P2: "on"}, "p2pec": {P2: "on", PEC: "on"}, "pec": {PEC: "on"}}
_RUNS: dict = {}


def T(m, d, h, mi=0):
    return datetime(2026, m, d, h, mi, tzinfo=UTC)


def changes(variant, end):
    if (variant, end) not in _RUNS:
        s = settings(**VARIANTS[variant])
        t = StateTracker(s, CandleStore(s.candles.folder, s.candles.compress_after_days))
        t.replay(end)
        _RUNS[(variant, end)] = list(t.changes)
    return _RUNS[(variant, end)]


def at(variant, end, when):
    """(state, direction) of the last finished candle before `when` (a trade's decision)."""
    b = [c for c in changes(variant, end) if c.time <= when - timedelta(minutes=5)]
    return (b[-1].state, b[-1].direction) if b else (CONSOLIDATION, "none")


def between(variant, end, a, b):
    return [(c.time, c.state, c.direction, c.reason) for c in changes(variant, end) if a <= c.time <= b]


D14, D15, D8, D23 = T(12, 14, 22, 30), T(12, 15, 1, 0), T(12, 8, 22, 0), T(11, 23, 17, 0)
D10N, D10D = T(11, 10, 10, 0), T(12, 10, 12, 0)


def test_a_pec_off_is_production():
    for end in (D14, D8):
        assert [c.as_dict() for c in changes("off", end)] == [c.as_dict() for c in changes("absent", end)]


def test_b_14_december_post_exhaustion_consolidation_holds_until_the_breakout():
    got = between("p2pec", D14, T(12, 14, 19), T(12, 14, 22, 30))
    assert got[0][:3] == (T(12, 14, 19, 15), CONSOLIDATION, "none")
    restarts = [g for g in got if g[1] == EMERGING]
    assert restarts and restarts[0][:3] == (T(12, 14, 21, 55), EMERGING, DOWN) and "broke out" in restarts[0][3]
    assert not [g for g in got if g[1] == POSSIBLE_REVERSAL or (g[1] == EMERGING and g[2] == UP)]
    assert at("p2pec", D14, T(12, 14, 19, 38)) == (CONSOLIDATION, "none")
    assert at("p2", D14, T(12, 14, 19, 38)) == (EMERGING, DOWN)        # P-2 alone: still admitted


@pytest.mark.parametrize("hh, mm", [(8, 46), (8, 47), (8, 51), (11, 21), (14, 30)])
def test_c_14_december_the_other_entries_are_unchanged(hh, mm):
    assert at("p2pec", D14, T(12, 14, hh, mm)) == at("off", D14, T(12, 14, hh, mm))


def test_c_15_december_00_48_slow_grind_is_trend_down():
    for v in ("off", "p2", "p2pec"):
        assert at(v, D15, T(12, 15, 0, 48)) == (TREND, DOWN)


@pytest.mark.parametrize("end", [D8, D23])
def test_d_8_december_and_23_november_pec_adds_nothing_to_p2(end):
    assert [c.as_dict() for c in changes("p2pec", end)] == [c.as_dict() for c in changes("p2", end)]
    assert at("p2pec", D8, T(12, 8, 19, 15)) == (TREND, UP)


@pytest.mark.parametrize("end, when", [(D10N, T(11, 10, 9, 10)), (D10D, T(12, 10, 11, 25))])
def test_e_the_breakout_sells_p2_readmits_remain_admissible_with_pec(end, when):
    assert at("p2", end, when) == (EMERGING, DOWN)
    assert at("p2pec", end, when) == (EMERGING, DOWN)


def test_f_pec_without_p2_leaves_14_december_evening_as_production():
    assert between("pec", D14, T(12, 14, 17, 30), T(12, 14, 22)) == between("off", D14, T(12, 14, 17, 30), T(12, 14, 22))
