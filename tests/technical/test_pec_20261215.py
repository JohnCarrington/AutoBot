"""Post-exhaustion consolidation, PEC (owner, 15 December 2026; exhaustion_post_exhaustion_consolidation_design_20261215.md).
Switch ANALYSER_POST_EXHAUSTION_CONSOLIDATION, off if left out. Made-up features; never contacts IG. Checks:

  1. the switch: off if left out, reads on, in .env.example as off;
  2. begins: only when an emerging trend with a failed extension (a recorded pullback) settles into consolidation; it
     keeps the exhausted direction and the extension's extreme; never from a proved trend's pause, a cancelled emerging
     trend, an emerging trend without an extension, or the week's start (ordinary consolidation unchanged);
  3. during it: a level rejection in the exhausted direction that closes inside the extreme does not restart (noted
     once); one that closes beyond it does; a breakout restarts as before; the opposite direction (rejection or
     breakout) as before, and no reversal comes from exhaustion;
  4. persists through consolidation <-> ranging; ends on any exit from consolidation / ranging;
  5. switch off: identical to before.

16 December 2026 (owner, option (a)): the case "with P-1 on a qualifying rejection inside the extreme is held" is kept
with P-1 on branch analyser-p1-structural-restart-retained-20261216."""

import dataclasses
from decimal import Decimal as D

import pytest

from analyser.states import CONSOLIDATION, DOWN, EMERGING, POSSIBLE_REVERSAL, RANGING, UP
from config.settings_loader import load_settings
from rejection.watch import BUY, CONFIRMATION, SELL
from tests.technical.test_exhaustion_p2_20261215 import (P2, ST, emerging_with_failed_extension,  # noqa: F401
                                                        rejected, started, sw)
from tests.technical.test_market_states import (OPEN, RANGING_OK, F, at_level, ev, machine, proof_candles,  # noqa: F401
                                                run, setups, st)
from tests.technical.test_slow_trend import CONSOL, down_trend_with_pullback, quiet

PEC = "analyser_post_exhaustion_consolidation"
NAME = "ANALYSER_POST_EXHAUSTION_CONSOLIDATION"


def pec_on(st, pec=True, **more):
    return sw(st, **{ST: True, P2: True, PEC: pec} | more)


def in_pec(settings):
    """Consolidation after a failed extension: emerging down, pullback high 11653, extreme (the failed new low) 11646."""
    m = emerging_with_failed_extension(settings)
    out = run(m, [(i, quiet(i, 11650, **CONSOL)) for i in range(3, 6)])
    assert [c.state for c in out] == [CONSOLIDATION]
    return m


# ---- 1. the switch ------------------------------------------------------------------------------------------------

def test_the_switch_is_off_if_left_out_and_reads_on(tmp_path, pretend_switches):
    text = "".join(l + "\n" for l in pretend_switches.read_text().splitlines() if not l.startswith(NAME + "="))
    p = tmp_path / "s.env"
    p.write_text(text)
    assert getattr(load_settings(switches_from=p).switches, PEC) is False
    p.write_text(text + f"{NAME}=on\n")
    assert getattr(load_settings(switches_from=p).switches, PEC) is True


def test_the_switch_is_in_env_example_as_off():
    from tests.technical.test_exhaustion_p2_20261215 import ROOT
    assert f"{NAME}=off" in (ROOT / ".env.example").read_text()


# ---- 2. begins ------------------------------------------------------------------------------------------------------

def test_begins_after_a_failed_extension_and_keeps_direction_and_extreme(st):
    m = in_pec(pec_on(st))
    assert m.pec == (DOWN, D(11646))
    (note,) = [e for e in m.now.evidence if NAME in e]
    assert "consolidation after a failed extension" in note and "closes below the extreme 11646.0" in note


def test_switch_off_nothing_is_kept(st):
    assert in_pec(pec_on(st, pec=False)).pec is None


def test_does_not_begin_from_a_proved_trends_pause(st):
    m = down_trend_with_pullback(pec_on(st))
    run(m, [(i, quiet(i, 11655, **CONSOL)) for i in range(3, 12)])
    assert m.now.state == CONSOLIDATION and m.pec is None


def test_does_not_begin_from_an_emerging_trend_without_an_extension(st):
    m = started(pec_on(st))
    run(m, [(i, quiet(i, 11650, **CONSOL)) for i in range(1, 5)])
    assert m.now.state == CONSOLIDATION and m.pec is None


def test_does_not_begin_from_a_cancelled_emerging_trend(st):
    m = emerging_with_failed_extension(pec_on(st))
    out = run(m, [(i, F(i, c=11662, ema100=11670)) for i in range(3, 6)])     # 2 closes back above the pivot 11660
    assert out and out[0].state in (CONSOLIDATION, RANGING) and "cancelled" in out[0].reason and m.pec is None


def test_does_not_exist_at_the_weeks_start(st):
    m = machine(pec_on(st))
    assert m.now.state == CONSOLIDATION and m.pec is None
    (ch,) = rejected(m, at_level("round_number", 11650, 11650), i=0, c=11650)   # restarts as before
    assert (ch.state, ch.direction) == (EMERGING, DOWN)


# ---- 3. during it ---------------------------------------------------------------------------------------------------

def test_exhausted_direction_rejection_closing_inside_the_extreme_does_not_restart_and_says_why(st):
    m = in_pec(pec_on(st))
    assert rejected(m, at_level("round_number", 11650, 11650), i=6, c=11648) == []
    assert m.now.state == CONSOLIDATION and m.pec == (DOWN, D(11646))
    rejected(m, at_level("round_number", 11650, 11650), i=7, c=11648)            # the same setup again: one note
    (note,) = [e for e in m.now.evidence if "no renewed progress" in e]
    assert "round_number 11650 closed 11648.0, not below the failed extension's extreme 11646.0" in note


def test_switch_off_the_same_rejection_restarts_as_before(st):
    m = in_pec(pec_on(st, pec=False))
    (ch,) = rejected(m, at_level("round_number", 11650, 11650), i=6, c=11648)
    assert (ch.state, ch.direction) == (EMERGING, DOWN)


def test_exhausted_direction_rejection_closing_beyond_the_extreme_restarts(st):
    m = in_pec(pec_on(st))
    (ch,) = rejected(m, at_level("round_number", 11650, 11650), i=6, c=11645)
    assert (ch.state, ch.direction) == (EMERGING, DOWN) and m.pec is None


def test_exactly_at_the_extreme_is_not_beyond(st):
    m = in_pec(pec_on(st))
    assert rejected(m, at_level("round_number", 11650, 11650), i=6, c=11646) == []


def test_exhausted_direction_breakout_restarts_as_before(st):
    m = in_pec(pec_on(st))
    (ch,) = run(m, [(6, F(6, c=11648, lower=11649, upper=11656))])   # inside the extreme, but below the band
    assert (ch.state, ch.direction) == (EMERGING, DOWN) and "broke out" in ch.reason


def test_a_held_rejection_on_a_breakout_candle_still_restarts_by_the_breakout(st):
    m = in_pec(pec_on(st))
    (ch,) = rejected(m, at_level("round_number", 11650, 11650), i=6, c=11648, lower=11649, upper=11656)
    assert (ch.state, ch.direction) == (EMERGING, DOWN) and "broke out" in ch.reason


def test_opposite_direction_rejection_restarts_as_before_without_any_reversal_state(st):
    m = in_pec(pec_on(st))
    (ch,) = rejected(m, at_level("round_number", 11650, 11650), i=6, direction=BUY, c=11651)
    assert (ch.state, ch.direction) == (EMERGING, UP) and "rejected at a level" in ch.reason
    assert ch.state != POSSIBLE_REVERSAL


def test_opposite_direction_breakout_as_before(st):
    m = in_pec(pec_on(st))
    (ch,) = run(m, [(6, F(6, c=11660, lower=11645, upper=11657))])
    assert (ch.state, ch.direction) == (EMERGING, UP)


def test_exhaustion_alone_creates_no_opposite_state(st):
    m = in_pec(pec_on(st))
    assert run(m, [(i, quiet(i, 11650, **CONSOL)) for i in range(6, 40)]) == []
    assert m.now.state == CONSOLIDATION


# ---- 4. persists and ends -------------------------------------------------------------------------------------------

def test_persists_into_ranging_and_holds_there(st):
    m = in_pec(pec_on(st))
    (ch,) = run(m, [(i, F(i, ema100=11670, **RANGING_OK)) for i in range(6, 9)])
    assert ch.state == RANGING and m.pec == (DOWN, D(11646))
    assert rejected(m, at_level("round_number", 11650, 11650), i=9, c=11648) == [] and m.now.state == RANGING


def test_ends_when_the_state_leaves_consolidation(st):
    m = in_pec(pec_on(st))
    rejected(m, at_level("round_number", 11650, 11650), i=6, direction=BUY, c=11651)
    assert m.now.state == EMERGING and m.pec is None
