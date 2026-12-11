"""Johnny's pivot rule and the one-way trend proof (11 December 2026: fixes 5 and 6; ANALYSER_PIVOT_TREND and
ANALYSER_TREND_PROOF_ONE_WAY, both off if left out). Made-up features; never contacts IG. Checks:

  1. the switches: off if left out of .env; read as on/off;
  2. A/B: an active emerging trend becomes a trend on a later close strictly beyond the daily pivot; not on the candle
     that starts it; not on a close exactly at the pivot; mirror for up; off: nothing;
  3. E: a close beyond the pivot changes nothing in a trend or in consolidation;
  4. D: a trend interrupted by a reversal is restored when the emerging trend the other way is cancelled before a
     pivot close; a pivot close instead confirms the trend the other way; off: the fall back to consolidation;
  5. fix 6: every candle since the emerging trend started in the trend's colour stands in for the failed bounce;
     one counter-coloured candle spoils it; the rest of the proof still needed; off: as before."""

import dataclasses
from decimal import Decimal as D

from analyser.states import (CONSOLIDATION, DOWN, EMERGING, POSSIBLE_REVERSAL, SLOW_GRIND, TREND, UP)
from config.settings_loader import load_settings
from rejection.watch import BUY, CONFIRMATION, SELL, TRIGGER
from tests.technical.test_market_states import (OPEN, PIVOT, F, at_level, downtrend, ev, machine, proof_candles,
                                                run, setups, st)  # noqa: F401
from tests.technical.test_regime_corrections import With

P, W = "analyser_pivot_trend", "analyser_trend_proof_one_way"


def sw(st, **kw):
    return With(st, **{P: False, W: False, **kw})


def step(m, i, f, events=(), setup_of=None, pivot=None):
    return m.step(f, list(events), setup_of or setups(), pivot)


# ---- 1. the switches ------------------------------------------------------------------------------------------------

def test_the_switches_are_off_if_left_out_and_read_on(tmp_path, pretend_switches):
    names = ("ANALYSER_PIVOT_TREND", "ANALYSER_TREND_PROOF_ONE_WAY")
    text = "".join(l + "\n" for l in pretend_switches.read_text().splitlines() if not l.startswith(names))
    p = tmp_path / "s.env"
    p.write_text(text)
    s = load_settings(switches_from=p).switches
    assert (s.analyser_pivot_trend, s.analyser_trend_proof_one_way) == (False, False)
    p.write_text(text + "ANALYSER_PIVOT_TREND=on\nANALYSER_TREND_PROOF_ONE_WAY=on\n")
    s = load_settings(switches_from=p).switches
    assert (s.analyser_pivot_trend, s.analyser_trend_proof_one_way) == (True, True)


# ---- 2. A/B ---------------------------------------------------------------------------------------------------------

def test_a_later_close_below_the_pivot_confirms_an_emerging_trend_down(st):
    m = downtrend(sw(st, **{P: True}), 11650)          # started at 11650, the candle closed below the pivot 11655
    assert m.now.state == EMERGING                      # the starting candle never flips it
    ch = step(m, 1, F(1, c=11654), pivot=D(11655))
    assert (ch.state, ch.direction, ch.trend_type) == (TREND, DOWN, SLOW_GRIND)
    assert ch.reason == ("the emerging down trend was confirmed by the pivot: closed 11654.0 below the daily pivot "
                         "11655.0 in an emerging down trend (ANALYSER_PIVOT_TREND)")


def test_a_close_exactly_at_the_pivot_or_above_it_changes_nothing(st):
    m = downtrend(sw(st, **{P: True}), 11650)
    assert step(m, 1, F(1, c=11655), pivot=D(11655)) is None
    assert step(m, 2, F(2, c=11656), pivot=D(11655)) is None
    assert m.now.state == EMERGING


def test_mirror_a_close_above_the_pivot_confirms_an_emerging_trend_up(st):
    m = machine(sw(st, **{P: True}))
    run(m, [(0, F(0, c=11650))], {0: [ev(1, CONFIRMATION, BUY, OPEN)]}, setups(**{"1": at_level("S1", 11640, 11640)}))
    assert (m.now.state, m.now.direction) == (EMERGING, UP)
    ch = step(m, 1, F(1, c=11646), pivot=D(11645.9))
    assert (ch.state, ch.direction) == (TREND, UP)


def test_off_the_pivot_does_nothing(st):
    m = downtrend(sw(st), 11650)
    assert step(m, 1, F(1, c=11600, l=11649), pivot=D(11655)) is None
    assert m.now.state == EMERGING


# ---- 3. E -----------------------------------------------------------------------------------------------------------

def test_a_close_beyond_the_pivot_in_consolidation_or_a_trend_changes_nothing(st):
    m = machine(sw(st, **{P: True}))
    assert step(m, 0, F(0, c=11600), pivot=D(11655)) is None and m.now.state == CONSOLIDATION
    m = downtrend(sw(st, **{P: True}), 11650)
    run(m, proof_candles(1, 11649))
    assert m.now.state == TREND
    assert step(m, 3, F(3, c=11700, l=11649, ema100=11720), pivot=D(11655)) is None   # above the pivot, in a trend down
    assert (m.now.state, m.now.direction) == (TREND, DOWN)


# ---- 4. D -----------------------------------------------------------------------------------------------------------

S2 = at_level("S2", 11610, 11610)


def reversal_up(st):
    """A trend down that moved 40 pips, a buy confirmation at S2 11610 (possible reversal up), then its trigger: an
    emerging trend up rejected at S2 11610 (cancelled by 2 closes below it)."""
    m = downtrend(st, 11650)
    run(m, proof_candles(1, 11649))
    run(m, [(3, F(3, c=11612, l=11610, ema100=11640))])
    run(m, [(4, F(4, c=11615, ema100=11640))], {4: [ev(7, CONFIRMATION, BUY, OPEN)]}, setups(**{"7": S2}))
    assert m.now.state == POSSIBLE_REVERSAL
    run(m, [(5, F(5, c=11620, ema100=11640))], {5: [ev(7, TRIGGER, BUY, OPEN, "price went above")]},
        setups(**{"7": S2}))
    assert (m.now.state, m.now.direction) == (EMERGING, UP)
    return m


def test_a_cancelled_reversal_restores_the_confirmed_trend(st):
    m = reversal_up(sw(st, **{P: True}))
    assert any("the confirmed down trend is kept" in e for e in m.now.evidence)
    assert step(m, 6, F(6, c=11609, l=11609, ema100=11640), pivot=D(11700)) is None
    ch = step(m, 7, F(7, c=11608, l=11608, ema100=11640), pivot=D(11700))
    assert (ch.state, ch.direction, ch.trend_type) == (TREND, DOWN, SLOW_GRIND)
    assert ch.reason.endswith("the confirmed down trend is restored (ANALYSER_PIVOT_TREND)")
    assert m.extreme == D(11608)                        # the old trend's extreme, carried on by the new low


def test_a_pivot_close_confirms_the_reversal_instead(st):
    m = reversal_up(sw(st, **{P: True}))
    ch = step(m, 6, F(6, c=11622, ema100=11640), pivot=D(11621))
    assert (ch.state, ch.direction) == (TREND, UP)
    assert m.retained is None


def test_off_a_cancelled_reversal_falls_back_to_consolidation(st):
    m = reversal_up(sw(st))
    run(m, [(6, F(6, c=11609, l=11609, ema100=11640))])
    (ch,) = run(m, [(7, F(7, c=11608, l=11608, ema100=11640))])
    assert ch.state == CONSOLIDATION


# ---- 5. fix 6 -------------------------------------------------------------------------------------------------------

def one_way_down(st, start_red=True, spoil=None):
    """An emerging trend down started by a red candle, then a red new-low candle passing every other part of the
    proof (no failed bounce)."""
    m = machine(st)
    o = 11652 if start_red else 11648
    run(m, [(0, F(0, o=o, c=11650))], {0: [ev(1, CONFIRMATION, SELL, OPEN)]}, setups(**{"1": PIVOT}))
    _, (i, drop) = proof_candles(1, 11649)
    if spoil:
        drop = dataclasses.replace(drop, **spoil)
    return m, run(m, [(i, drop)])


def test_a_one_way_move_stands_in_for_the_failed_bounce(st):
    m, chs = one_way_down(sw(st, **{W: True}))
    (ch,) = chs
    assert (ch.state, ch.direction) == (TREND, DOWN)
    assert ch.reason.startswith("the rejection became a trend: every candle since the emerging trend started was red "
                                "(no pullback; ANALYSER_TREND_PROOF_ONE_WAY), then a new low 11646.0")


def test_a_green_starting_candle_or_a_green_candle_since_spoils_it(st):
    _, chs = one_way_down(sw(st, **{W: True}), start_red=False)
    assert chs == []
    m = machine(sw(st, **{W: True}))
    run(m, [(0, F(0, o=11652, c=11650))], {0: [ev(1, CONFIRMATION, SELL, OPEN)]}, setups(**{"1": PIVOT}))
    run(m, [(1, F(1, o=11651, c=11652, h=11660, ema21=11640, middle=11640))])     # green, not a failed bounce
    _, (i, drop) = proof_candles(2, 11649)
    assert run(m, [(i, drop)]) == [] and m.now.state == EMERGING


def test_the_rest_of_the_proof_is_still_needed(st):
    _, chs = one_way_down(sw(st, **{W: True}), spoil={"stacked_for": 2})
    assert chs == []


def test_off_no_trend_without_a_failed_bounce(st):
    _, chs = one_way_down(sw(st))
    assert chs == []
