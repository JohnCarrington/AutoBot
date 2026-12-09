"""Slow trend recognition, ST-1 and ST-2 (owner, 9 December 2026; behind ANALYSER_SLOW_TREND, off if left out; design
slow_trend_recognition_design_20261209.md). Made-up features; never contacts IG. Checks:

  1. the switch: off if left out of .env; read as on/off;
  2. the feature: which side of the 100 EMA each close is on, and for how many candles in a row;
  3. ST-1: the proof accepts persistence (each of the last ema100_flat_candles closes beyond the 100 EMA on the
     trend's side) in place of the band's speed; every other part of the proof is still needed; off: as before;
  4. ST-2: the consolidation and ranging readings do not end an emerging trend or trend while its last pullback holds;
     once a close breaks it, they apply as before; the 100 EMA exit is unchanged; off: as before."""

import dataclasses
from decimal import Decimal as D

import pytest

from analyser.features import compute
from analyser.states import CONSOLIDATION, DOWN, EMERGING, RANGING, SLOW_GRIND, TREND
from config.settings_loader import load_settings
from prices.model import Candle
from tests.technical.test_market_states import (FIVE, OPEN, RANGING_OK, F, downtrend, machine, proof_candles, run,
                                                st)  # noqa: F401
from tests.technical.test_regime_corrections import With

ST = "analyser_slow_trend"


def on(st):
    return With(st, **{ST: True})


def off(st):
    return With(st, **{ST: False})


# ---- 1. the switch -----------------------------------------------------------------------------------------------

def test_the_switch_is_off_if_left_out_and_reads_on(tmp_path, pretend_switches):
    text = "".join(l + "\n" for l in pretend_switches.read_text().splitlines() if not l.startswith("ANALYSER_SLOW_"))
    p = tmp_path / "s.env"
    p.write_text(text)
    assert load_settings(switches_from=p).switches.analyser_slow_trend is False
    p.write_text(text + "ANALYSER_SLOW_TREND=on\n")
    assert load_settings(switches_from=p).switches.analyser_slow_trend is True


# ---- 2. the feature ----------------------------------------------------------------------------------------------

def test_the_feature_counts_closes_in_a_row_on_one_side_of_the_100_ema(st):
    """Flat at 11650 (close = the 100 EMA: no side), then rising 0.2 a candle (above it on every candle), then one
    close back under it: the count starts again on the other side."""
    closes = [D(11650)] * 150 + [D(11650) + D("0.2") * k for k in range(1, 31)] + [D(11640)]
    cs = []
    for i, c in enumerate(closes):
        t = OPEN + i * FIVE
        cs.append(Candle("5m", t, t + FIVE, c + 1, c + 2, c, c + 1, c, c + 1, c - 1, c))
    fs = compute(cs, st)
    assert (fs[149].ema100_side, fs[149].ema100_side_for) == (None, 0)
    assert [(f.ema100_side, f.ema100_side_for) for f in fs[150:153]] == [("up", 1), ("up", 2), ("up", 3)]
    assert (fs[179].ema100_side, fs[179].ema100_side_for) == ("up", 30)
    assert (fs[180].ema100_side, fs[180].ema100_side_for) == ("down", 1)


# ---- 3. ST-1: persistence in place of speed ----------------------------------------------------------------------

def flat_band_proof(low, side="down", side_for=12, **spoil):
    """The proof's candles with the lower band flat (fails the speed test), and the close beyond the 100 EMA on
    `side` for `side_for` candles."""
    (b, bounce), (d, drop) = proof_candles(1, low)
    return [(b, bounce), (d, dataclasses.replace(drop, lower_slope=D(0), ema100_side=side, ema100_side_for=side_for,
                                                 **spoil))]


def test_st1_off_a_flat_band_still_fails_the_proof(st):
    m = downtrend(off(st), 11650)
    assert run(m, flat_band_proof(11649)) == [] and m.now.state == EMERGING


def test_st1_on_persistence_proves_the_trend_and_says_so(st):
    m = downtrend(on(st), 11650)
    (ch,) = run(m, flat_band_proof(11649))
    assert (ch.state, ch.direction, ch.trend_type) == (TREND, DOWN, SLOW_GRIND)
    assert ch.reason.endswith("band sloping 0.0 pips/candle; held below the 100 EMA for 12 candles "
                              "(ANALYSER_SLOW_TREND)")


@pytest.mark.parametrize("side, side_for", [("down", 11), ("up", 40), (None, 0)])
def test_st1_on_not_enough_persistence_or_the_wrong_side_does_not_prove(st, side, side_for):
    m = downtrend(on(st), 11650)
    assert run(m, flat_band_proof(11649, side, side_for)) == [] and m.now.state == EMERGING


@pytest.mark.parametrize("spoil", [
    {"stack": None},                         # EMAs not stacked
    {"stacked_for": 2},                      # not stacked for 3 candles yet
    {"ema100": D(11630)},                    # price above the 100 EMA
    {"reached_lower": False},                # not on the lower band
])
def test_st1_on_every_other_part_of_the_proof_is_still_needed(st, spoil):
    m = downtrend(on(st), 11650)
    assert run(m, flat_band_proof(11649, **spoil)) == [] and m.now.state == EMERGING


def test_st1_on_persistence_never_replaces_the_failed_bounce_first(st):
    m = downtrend(on(st), 11650)
    _, drop = flat_band_proof(11649)
    assert run(m, [drop]) == [] and m.now.state == EMERGING


def test_st1_on_the_speed_route_is_unchanged(st):
    m = downtrend(on(st), 11650)
    (ch,) = run(m, proof_candles(1, 11649))
    assert ch.state == TREND and "ANALYSER_SLOW_TREND" not in ch.reason


# ---- 4. ST-2: the last pullback holds ----------------------------------------------------------------------------

# the consolidation reading passes (bands 10 wide, flat middle band, quiet, small even bodies); the ranging reading
# does not (the bands' default slope 1 a candle)
CONSOL = dict(width=10, mid_slope="0.1", no_close_outside=True, avg_body=2, colour_ratio="1.5")


def down_trend_with_pullback(settings):
    """A trend down whose last pullback's high is 11653 (the failed bounce before the new low 11646)."""
    m = downtrend(settings, 11650)
    (ch,) = run(m, proof_candles(1, 11649))
    assert ch.state == TREND and m.pullback == D(11653)
    return m


def quiet(i, c, **kw):
    """A candle under the 100 EMA, no new low (the trend's low is 11646)."""
    return F(i, c=c, l=c - 1, h=c + 1, ema100=11670, **kw)


def test_st2_off_the_consolidation_reading_ends_the_trend(st):
    m = down_trend_with_pullback(off(st))
    (ch,) = run(m, [(i, quiet(i, 11650, **CONSOL)) for i in range(3, 6)])
    assert ch.state == CONSOLIDATION and "ran out of steam" in ch.reason


def test_st2_on_the_consolidation_reading_waits_while_the_pullback_holds_then_applies(st):
    m = down_trend_with_pullback(on(st))
    assert run(m, [(i, quiet(i, 11650, **CONSOL)) for i in range(3, 9)]) == []
    assert m.now.state == TREND
    notes = [e for e in m.now.evidence if "ANALYSER_SLOW_TREND" in e]
    assert len(notes) == 1 and "the consolidation reading does not end the down trend: the last pullback's high " \
                               "11653.0 holds" in notes[0]
    # closes above the pullback's high (still under the 100 EMA): the reading applies again, with its 2 candles
    (ch,) = run(m, [(i, quiet(i, 11655, **CONSOL)) for i in range(9, 12)])
    assert ch.state == CONSOLIDATION and "ran out of steam" in ch.reason


def test_st2_the_ranging_reading_off_ends_the_trend_and_on_waits(st):
    rng = dict(RANGING_OK)
    m = down_trend_with_pullback(off(st))
    (ch,) = run(m, [(i, quiet(i, 11650, **rng)) for i in range(3, 6)])
    assert ch.state == RANGING
    m = down_trend_with_pullback(on(st))
    assert run(m, [(i, quiet(i, 11650, **rng)) for i in range(3, 9)]) == [] and m.now.state == TREND
    (ch,) = run(m, [(i, quiet(i, 11655, **rng)) for i in range(9, 12)])
    assert ch.state == RANGING


def test_st2_on_the_100_ema_exit_is_unchanged(st):
    """2 closes back above the 100 EMA end the trend even while the pullback's high holds."""
    m = down_trend_with_pullback(on(st))
    (ch,) = run(m, [(i, F(i, c=11650, l=11649, h=11651, ema100=11640)) for i in range(3, 6)])
    assert ch.state in (CONSOLIDATION, RANGING) and "back above the 100 EMA" in ch.reason
    assert m.pullback is None                                   # forgotten once out of the trend


def test_st2_on_an_emerging_trend_with_a_pullback_does_not_settle_into_consolidation(st):
    """A failed bounce then a new low that does not prove the trend (EMAs not stacked): the emerging trend has a
    pullback; the consolidation reading waits while it holds. Off: it settles into consolidation."""
    for settings, settles in ((off(st), True), (on(st), False)):
        m = downtrend(settings, 11650)
        (b, bounce), (d, drop) = proof_candles(1, 11649)
        assert run(m, [(b, bounce), (d, dataclasses.replace(drop, stack=None))]) == []
        assert m.pullback == D(11653)
        out = run(m, [(i, quiet(i, 11650, **CONSOL)) for i in range(3, 7)])
        assert (len(out) == 1 and out[0].state == CONSOLIDATION) if settles else (out == [] and
                                                                                    m.now.state == EMERGING)


def test_st2_on_an_emerging_trend_without_a_pullback_settles_as_before(st):
    m = downtrend(on(st), 11650)
    (ch,) = run(m, [(i, quiet(i, 11650, **CONSOL)) for i in range(1, 4)])
    assert ch.state == CONSOLIDATION and m.pullback is None


def test_st2_a_new_emerging_trend_starts_with_no_pullback(st):
    m = down_trend_with_pullback(on(st))
    m._start_emerging(F(5), DOWN, "test", None)
    assert m.pullback is None and m.pull is None


def test_off_the_pullback_is_tracked_but_never_used(st):
    m = down_trend_with_pullback(off(st))
    assert not m._pullback_holds(quiet(3, 11650), DOWN, "consolidation")
