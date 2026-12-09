"""Slow trend recognition, ST-1 and ST-2 (owner, 9 December 2026; ANALYSER_SLOW_TREND), on the REAL stored GBPUSD
candles, through the analyser's own start-up replay, with production's switches of the consolidated release. The
acceptance examples of slow_trend_recognition_design_20261209.md, section 3. States only: no trades, no results.
Reads the store only; never contacts IG. Times UTC (= UK in November and December).

  a. 8-9 December, the 46-pip rise: off, no trend up at all and a "trend down" at 22:30 (the rollover); on, trend up
     (slow grind) from 17:20 by persistence (held above the 100 EMA for 22 candles), in force for the 18:00 and 19:15
     slow grind buy ideas, ending at 21:55; no trend down at 22:30;
  b. established slow trends, called only with the switch on: up 9 November 06:25, up 7 December 06:10, down
     30 November 12:30, down 3 December 02:15, down 19 November 17:00;
  c. strong trends: every call starts and ends exactly as with the switch off (10 and 11 November, 19 November,
     1 and 4 December); 7 December's strong push is still typed;
  d. genuine ranges: no trend with the switch on (8 December 02:00-08:00, 9 December 01:45-04:15, 1 December
     03:45-06:30);
  e. with the switch on, stopping and restarting gives exactly the states of a run that never stopped;
  f. with the switch off, exactly the states recorded live for 7-9 December."""

import json
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from analyser.market_state import StateTracker
from analyser.states import DOWN, STRONG_PUSH, TREND, UP
from config.settings_loader import load_settings
from prices.store import CandleStore
from tests.functional.test_range_corrections_real_candles import PROD_20261208

UTC = timezone.utc
FIVE = timedelta(minutes=5)


def settings(on: bool):
    p = Path(tempfile.mkdtemp()) / "switches.env"
    sw = dict(PROD_20261208) | {"ANALYSER_SLOW_TREND": "on" if on else "off"}
    p.write_text("".join(f"{k}={v}\n" for k, v in sw.items()))
    return load_settings(switches_from=p).for_pair("GBPUSD")


BASE = settings(False)
pytestmark = pytest.mark.skipif(not (BASE.candles.folder / "5m").is_dir(),
                                reason="the real candle store is only on the server")


def T(m, d, h, mi=0):
    return datetime(2026, m, d, h, mi, tzinfo=UTC)


WEEK_END = {"9 Nov": T(11, 13, 23), "16 Nov": T(11, 20, 23), "30 Nov": T(12, 4, 23), "7 Dec": T(12, 9, 6)}


@pytest.fixture(scope="module")
def store():
    return CandleStore(BASE.candles.folder, BASE.candles.compress_after_days)


_RUNS: dict = {}


@pytest.fixture(scope="module")
def changes(store):
    def get(week, on):
        if (week, on) not in _RUNS:
            t = StateTracker(settings(on), store)
            t.replay(WEEK_END[week])
            _RUNS[(week, on)] = t.changes
        return _RUNS[(week, on)]
    return get


def state_at(chs, t):
    """(state, direction, trend type, reason) after the 5-minute candle starting at t."""
    last = [ch for ch in chs if ch.time <= t]
    return (last[-1].state, last[-1].direction, last[-1].trend_type, last[-1].reason) if last else None


def change_at(chs, t):
    return next((ch for ch in chs if ch.time == t), None)


def trend_spans(chs):
    """(start, end, direction) of each trend: from the change into "trend" to the change out of it."""
    out, cur = [], None
    for ch in chs:
        if ch.state == TREND and cur is None:
            cur = (ch.time, ch.direction)
        elif ch.state != TREND and cur is not None:
            out.append((cur[0], ch.time, cur[1]))
            cur = None
    return out


def trends_between(chs, a, b):
    return [ch for ch in chs if a <= ch.time <= b and ch.state == TREND]


# ---- a. 8-9 December -------------------------------------------------------------------------------------------

def test_a_off_no_trend_up_and_the_rollover_trend_down(changes):
    off = changes("7 Dec", False)
    assert not [ch for ch in trends_between(off, T(12, 8, 15), T(12, 9, 6)) if ch.direction == UP]
    ch = change_at(off, T(12, 8, 22, 30))
    assert (ch.state, ch.direction) == (TREND, DOWN)


def test_a_on_trend_up_from_17_20_by_persistence_until_21_55(changes):
    on = changes("7 Dec", True)
    ch = change_at(on, T(12, 8, 17, 20))
    assert (ch.state, ch.direction, ch.trend_type) == (TREND, UP, "slow grind")
    assert ch.reason.endswith("held above the 100 EMA for 22 candles (ANALYSER_SLOW_TREND)")
    assert "band sloping -1.0 pips/candle" in ch.reason            # the speed test failed: the bands contracting
    # the slow grind buy ideas of 18:00 and 19:15 read the state after the candle before
    for idea in (T(12, 8, 18, 0), T(12, 8, 19, 15)):
        assert state_at(on, idea - FIVE)[:2] == (TREND, UP)
    end = next(c for c in on if c.time > T(12, 8, 17, 20) and c.state != TREND)
    assert end.time == T(12, 8, 21, 55) and "ran out of steam" in end.reason
    assert not [c for c in trends_between(on, T(12, 8, 21, 55), T(12, 9, 6)) if c.direction == DOWN]


# ---- b. established slow trends ----------------------------------------------------------------------------------

SLOW = [("9 Nov", T(11, 9, 6, 25), UP), ("7 Dec", T(12, 7, 6, 10), UP), ("30 Nov", T(11, 30, 12, 30), DOWN),
        ("30 Nov", T(12, 3, 2, 15), DOWN), ("16 Nov", T(11, 19, 17, 0), DOWN)]


@pytest.mark.parametrize("week, t, d", SLOW)
def test_b_slow_trends_are_called_on_by_persistence_and_not_off(changes, week, t, d):
    ch = change_at(changes(week, True), t)
    assert ch is not None and (ch.state, ch.direction) == (TREND, d), ch
    assert "(ANALYSER_SLOW_TREND)" in ch.reason
    assert state_at(changes(week, False), t)[0] != TREND


# ---- c. strong trends --------------------------------------------------------------------------------------------

STRONG = [("9 Nov", T(11, 10, 13, 10)), ("9 Nov", T(11, 11, 14, 10)), ("16 Nov", T(11, 19, 7, 30)),
          ("30 Nov", T(12, 1, 13, 25)), ("30 Nov", T(12, 4, 11, 30))]


@pytest.mark.parametrize("week, start", STRONG)
def test_c_strong_trends_start_and_end_as_with_the_switch_off(changes, week, start):
    off = [s for s in trend_spans(changes(week, False)) if s[0] == start]
    on = [s for s in trend_spans(changes(week, True)) if s[0] == start]
    assert len(off) == 1 and on == off


def test_c_the_7_december_strong_push_is_still_typed(changes):
    on = changes("7 Dec", True)
    push = [ch for ch in on if T(12, 7, 8, 0) <= ch.time <= T(12, 7, 8, 40) and ch.trend_type == STRONG_PUSH]
    assert push and push[0].direction == UP


# ---- d. genuine ranges -------------------------------------------------------------------------------------------

RANGES = [("7 Dec", T(12, 8, 2, 0), T(12, 8, 8, 0)), ("7 Dec", T(12, 9, 1, 45), T(12, 9, 4, 15)),
          ("30 Nov", T(12, 1, 3, 45), T(12, 1, 6, 30))]


@pytest.mark.parametrize("week, a, b", RANGES)
def test_d_no_trend_in_a_genuine_range(changes, week, a, b):
    on = changes(week, True)
    assert state_at(on, a)[0] != TREND and trends_between(on, a, b) == []


# ---- e. replay = a run that never stopped ------------------------------------------------------------------------

def test_e_on_a_restart_gives_the_same_states(store):
    s = settings(True)
    full = StateTracker(s, store)
    full.replay(T(12, 8, 23))
    live = StateTracker(s, store)
    live.replay(T(12, 8, 17))
    for k in range(72):                                            # then candle by candle, as a running bot
        live.advance(T(12, 8, 17) + (k + 1) * FIVE)
    assert [c.as_dict() for c in live.changes] == [c.as_dict() for c in full.changes]


# ---- f. off = what production recorded ---------------------------------------------------------------------------

def test_f_off_matches_the_live_records_of_7_to_9_december(changes):
    rec = Path(BASE.market_states.folder) / "GBPUSD" / "state_changes.jsonl"
    if not rec.is_file():
        pytest.skip("no live records here")
    live = [json.loads(l) for l in rec.read_text().splitlines() if l.strip()]
    live = [(r["time_utc"], r["state"], r["direction"]) for r in live
            if "2026-12-07T00:00:00Z" <= r["time_utc"] <= "2026-12-09T05:05:00Z"]
    off = [(c.time.strftime("%Y-%m-%dT%H:%M:%SZ"), c.state, c.direction) for c in changes("7 Dec", False)
           if T(12, 7, 0) <= c.time <= T(12, 9, 5, 5)]
    assert off == live
