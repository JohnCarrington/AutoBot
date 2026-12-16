"""Johnny's pivot rule and the one-way trend proof (11 December 2026: fixes 5 and 6; ANALYSER_PIVOT_TREND and
ANALYSER_TREND_PROOF_ONE_WAY, both off if left out). Made-up features; never contacts IG. Checks:

  1. the switches: off if left out of .env; read as on/off;
  2. A/B: an active emerging trend becomes a trend on a later close strictly beyond the daily pivot; not on the candle
     that starts it; not on a close exactly at the pivot; mirror for up; off: nothing;
  3. E: a close beyond the pivot changes nothing in a trend or in consolidation;
  4. D: a trend interrupted by a reversal is restored when the emerging trend the other way is cancelled before a
     pivot close; a pivot close instead confirms the trend the other way; off: the fall back to consolidation;
  4b. D (12 December 2026): after a restore, a possible reversal needs a fresh 30-pip move from the restoring close
     (both directions, repeated failed reversals); the trend's start and extreme are kept;
  5. fix 6: every candle since the emerging trend started in the trend's colour stands in for the failed bounce;
     one counter-coloured candle spoils it; the rest of the proof still needed; off: as before.

16 December 2026: the setting market_states.one_way_min_candles (owner: 3) was added; these tests check ND-01 as built,
with it at 1 (sw below)."""

import dataclasses
from decimal import Decimal as D
from types import SimpleNamespace

from analyser.states import (CONSOLIDATION, DOWN, EMERGING, POSSIBLE_REVERSAL, SLOW_GRIND, TREND, UP)
from config.settings_loader import load_settings
from rejection.watch import BUY, CONFIRMATION, SELL, TRIGGER
from tests.technical.test_market_states import (OPEN, PIVOT, F, at_level, downtrend, ev, machine, proof_candles,
                                                run, setups, st)  # noqa: F401
from tests.technical.test_regime_corrections import With

P, W = "analyser_pivot_trend", "analyser_trend_proof_one_way"


class MinCandles:
    """The given settings with [market_states] one_way_min_candles set to `n`."""

    def __init__(self, base, n):
        self._base = base
        self.market_states = SimpleNamespace(**{k: v for k, v in vars(base.market_states).items()
                                                if not k.startswith("_")} | {"one_way_min_candles": n})

    def __getattr__(self, name):
        return getattr(self._base, name)


def sw(st, **kw):
    """ND-01 as built (11-12 December 2026): one_way_min_candles 1 (the owner's 3 of 16 December 2026 is tested in
    test_one_way_min_provisional_20261216.py)."""
    return MinCandles(With(st, **{P: False, W: False, **kw}), 1)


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
    assert ch.reason.endswith("the confirmed down trend is restored (ANALYSER_PIVOT_TREND); a possible reversal now "
                              "needs a fresh 30-pip down move from this close")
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


# ---- 4b. D: a fresh 30-pip move after a restore (Johnny, 12 December 2026) -------------------------------------

S3 = at_level("S3", 11570, 11570)


def confirm_buy(m, i, setup_id, c, level=S3, **kw):
    return run(m, [(i, F(i, c=c, ema100=11640, **kw))], {i: [ev(setup_id, CONFIRMATION, BUY, OPEN)]},
               setups(**{str(setup_id): level}))


def test_after_a_restore_the_old_move_does_not_qualify_a_possible_reversal(st):
    m = reversal_up(sw(st, **{P: True}))
    step(m, 6, F(6, c=11609, l=11609, ema100=11640))
    step(m, 7, F(7, c=11608, l=11608, ema100=11640))                    # restored; reference 11608
    assert (m.start_price, m.rev_ref) == (D(11650), D(11608))         # the trend's start kept for everything else
    assert confirm_buy(m, 8, 9, 11600, l=11590) == []                  # 40+ pips since the start, 0 since the restore
    assert (m.now.state, m.now.direction) == (TREND, DOWN)


def test_a_fresh_30_pip_move_qualifies_a_possible_reversal_again(st):
    m = reversal_up(sw(st, **{P: True}))
    step(m, 6, F(6, c=11609, l=11609, ema100=11640))
    step(m, 7, F(7, c=11608, l=11608, ema100=11640))                    # reference 11608
    step(m, 8, F(8, c=11580, l=11579, ema100=11640))                    # 29 pips
    assert confirm_buy(m, 9, 9, 11585) == []                           # 29.0 < 30: no
    step(m, 10, F(10, c=11580, l=11578, ema100=11640))                  # 30 pips
    (ch,) = confirm_buy(m, 11, 10, 11585)
    assert (ch.state, ch.direction) == (POSSIBLE_REVERSAL, UP)
    assert "after a down move of 30.0 pips since the trend was restored at 11608.0 (ANALYSER_PIVOT_TREND)" in ch.reason


def test_repeated_failed_reversals_each_reset_the_reference(st):
    m = reversal_up(sw(st, **{P: True}))
    step(m, 6, F(6, c=11609, l=11609, ema100=11640))
    step(m, 7, F(7, c=11608, l=11608, ema100=11640))                    # first restore, reference 11608
    step(m, 8, F(8, c=11580, l=11570, ema100=11640))                    # 38 pips fresh
    confirm_buy(m, 9, 9, 11575)
    assert m.now.state == POSSIBLE_REVERSAL
    run(m, [(10, F(10, c=11576, l=11572, ema100=11640))], {10: [ev(9, TRIGGER, BUY, OPEN, "price went above")]},
        setups(**{"9": S3}))
    assert (m.now.state, m.now.direction, m.rev_ref) == (EMERGING, UP, None)
    step(m, 11, F(11, c=11569, l=11569, ema100=11640))
    (ch,) = run(m, [(12, F(12, c=11568, l=11568, ema100=11640))])     # second restore, reference 11568
    assert (ch.state, ch.direction, m.rev_ref) == (TREND, DOWN, D(11568))
    assert m.start_price == D(11650)                                    # still the original start
    assert confirm_buy(m, 13, 11, 11565, level=at_level("S3", 11566, 11566)) == []    # 0 pips since 11568


def trend_up(st):
    """An emerging trend up from a buy rejection at S1 11640 (high 11651), then a failed red bounce and a new high
    11654 on the upper band: a trend up started at 11650."""
    m = machine(st)
    run(m, [(0, F(0, c=11650))], {0: [ev(1, CONFIRMATION, BUY, OPEN)]}, setups(**{"1": at_level("S1", 11640, 11640)}))
    bounce = F(1, o=11650, c=11648, h=11651, l=11647, ema21=11646, middle=11645, ema100=11630)
    rise = F(2, o=11650, c=11652, h=11654, l=11650, upper=11654, reached_upper=True, upper_slope=1, stack="up",
             stacked_for=4, ema7=11651, ema13=11650, ema21=11649, ema100=11630)
    run(m, [(1, bounce), (2, rise)])
    assert (m.now.state, m.now.direction) == (TREND, UP)
    return m


R2 = at_level("R2", 11690, 11690)


def confirm_sell(m, i, setup_id, c, level=R2, **kw):
    return run(m, [(i, F(i, c=c, ema100=11660, **kw))], {i: [ev(setup_id, CONFIRMATION, SELL, OPEN)]},
               setups(**{str(setup_id): level}))


def test_mirror_up_a_restored_trend_up_needs_a_fresh_30_pips(st):
    m = trend_up(sw(st, **{P: True}))
    run(m, [(3, F(3, c=11688, h=11690, ema100=11660))])                 # moved 40 pips (from the start 11650)
    confirm_sell(m, 4, 7, 11685)
    assert m.now.state == POSSIBLE_REVERSAL
    run(m, [(5, F(5, c=11682, ema100=11660))], {5: [ev(7, TRIGGER, SELL, OPEN, "price went below")]},
        setups(**{"7": R2}))
    assert (m.now.state, m.now.direction) == (EMERGING, DOWN)
    step(m, 6, F(6, c=11691, h=11691, ema100=11660))
    (ch,) = run(m, [(7, F(7, c=11692, h=11692, ema100=11660))])       # restored, reference 11692
    assert (ch.state, ch.direction, m.rev_ref, m.start_price) == (TREND, UP, D(11692), D(11650))
    assert confirm_sell(m, 8, 8, 11695, h=11700) == []                 # earlier move not reused
    step(m, 9, F(9, c=11715, h=11721, ema100=11660))                    # 29 pips
    assert confirm_sell(m, 10, 9, 11715, level=at_level("R3", 11720, 11720)) == []
    step(m, 11, F(11, c=11715, h=11722, ema100=11660))                  # 30 pips
    (ch,) = confirm_sell(m, 12, 10, 11715, level=at_level("R3", 11720, 11720))
    assert (ch.state, ch.direction) == (POSSIBLE_REVERSAL, DOWN)
    assert "after a up move of 30.0 pips since the trend was restored at 11692.0" in ch.reason


def test_off_or_without_a_restore_the_30_pips_count_from_the_trend_start(st):
    m = trend_up(sw(st, **{P: True}))
    run(m, [(3, F(3, c=11688, h=11690, ema100=11660))])
    (ch,) = confirm_sell(m, 4, 7, 11685)
    assert m.rev_ref is None and "after a up move of 40.0 pips: " in ch.reason
