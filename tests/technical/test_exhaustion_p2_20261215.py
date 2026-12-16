"""Exhaustion P-2 (owner, 15 December 2026; exhaustion_continuation_reversal_investigation_20261215.md).
Switch ANALYSER_SLOW_TREND_FAILED_EXTENSION (P-2), off if left out. Made-up features; never contacts IG. Checks:

  1. the switch: off if left out, read as on/off, documented in .env.example;
  2. P-2: an emerging trend's pullback (its extension failed the trend proof) no longer holds off the consolidation
     reading; a proved trend's still does (ST-2 kept); with ANALYSER_SLOW_TREND off P-2 changes nothing; no reversal
     comes from it.

Split on 16 December 2026 (owner, option (a)) from test_exhaustion_p1_p2_20261215.py: the P-2 cases unchanged; the P-1
cases are kept with P-1 on branch analyser-p1-structural-restart-retained-20261216."""

import dataclasses
from decimal import Decimal as D
from pathlib import Path

import pytest

from analyser.states import CONSOLIDATION, DOWN, EMERGING, POSSIBLE_REVERSAL, TREND
from config.settings_loader import load_settings
from rejection.watch import CONFIRMATION, SELL
from tests.technical.test_market_states import (OPEN, RANGING_OK, F, downtrend, ev, machine,  # noqa: F401
                                                proof_candles, run, setups, st)
from tests.technical.test_regime_corrections import With
from tests.technical.test_slow_trend import CONSOL, down_trend_with_pullback, quiet

P2, ST = "analyser_slow_trend_failed_extension", "analyser_slow_trend"
ROOT = Path(__file__).resolve().parents[2]


def sw(st, **on):
    return With(st, **{P2: False, ST: False, "analyser_consolidation_ends_on_breakout": False} | on)


# ---- 1. the switch -----------------------------------------------------------------------------------------------

def test_the_switch_is_off_if_left_out_and_reads_on(tmp_path, pretend_switches):
    name = "ANALYSER_SLOW_TREND_FAILED_EXTENSION"
    text = "".join(l + "\n" for l in pretend_switches.read_text().splitlines() if not l.startswith(name + "="))
    p = tmp_path / "s.env"
    p.write_text(text)
    assert getattr(load_settings(switches_from=p).switches, P2) is False
    p.write_text(text + f"{name}=on\n")
    assert getattr(load_settings(switches_from=p).switches, P2) is True


def test_the_switch_is_in_env_example_as_off():
    assert "ANALYSER_SLOW_TREND_FAILED_EXTENSION=off" in (ROOT / ".env.example").read_text()


def rejected(m, setup, i=0, direction=SELL, **feat):
    """Step one neutral candle that confirms a `direction` rejection whose setup is `setup`."""
    return run(m, [(i, F(i, **feat))], {i: [ev(7, CONFIRMATION, direction, OPEN, "closed below the reversal low")]},
               setups(**{"7": setup}))


# ---- 2. P-2 ------------------------------------------------------------------------------------------------------

def started(settings):
    """An emerging trend down from a pivot rejection, then the given switches."""
    return downtrend(settings, 11650)


def emerging_with_failed_extension(settings):
    """An emerging trend down with a pullback (high 11653): a failed bounce, then a new low that did NOT prove the
    trend (EMAs not stacked)."""
    m = started(settings)
    (b, bounce), (d, drop) = proof_candles(1, 11649)
    assert run(m, [(b, bounce), (d, dataclasses.replace(drop, stack=None))]) == []
    assert m.now.state == EMERGING and m.pullback == D(11653)
    return m


def test_p2_off_st2_keeps_the_emerging_trend_through_the_consolidation_reading(st):
    m = emerging_with_failed_extension(sw(st, **{ST: True}))
    assert run(m, [(i, quiet(i, 11650, **CONSOL)) for i in range(3, 9)]) == [] and m.now.state == EMERGING


def test_p2_on_the_failed_extension_lets_the_consolidation_reading_apply_and_says_why(st):
    m = emerging_with_failed_extension(sw(st, **{ST: True, P2: True}))
    out = run(m, [(i, quiet(i, 11650, **CONSOL)) for i in range(3, 9)])
    assert [c.state for c in out] == [CONSOLIDATION]          # after the usual 2 candles, consolidation only
    assert "settled into consolidation" in out[0].reason
    assert not [c for c in out if c.state in (POSSIBLE_REVERSAL, EMERGING)]   # no reversal from exhaustion


def test_p2_on_the_note_names_the_failed_extension_once(st):
    m = emerging_with_failed_extension(sw(st, **{ST: True, P2: True}))
    assert not m._pullback_holds(quiet(3, 11650), DOWN, "consolidation")
    assert not m._pullback_holds(quiet(4, 11650), DOWN, "consolidation")
    notes = [e for e in m.now.evidence if "ANALYSER_SLOW_TREND_FAILED_EXTENSION" in e]
    assert len(notes) == 1 and "the last pullback's high 11653.0 holds: the extension after it did not prove the " \
                               "trend" in notes[0]


def test_p2_on_a_proved_trend_keeps_st2(st):
    m = down_trend_with_pullback(sw(st, **{ST: True, P2: True}))
    assert run(m, [(i, quiet(i, 11650, **CONSOL)) for i in range(3, 9)]) == [] and m.now.state == TREND
    (ch,) = run(m, [(i, quiet(i, 11655, **CONSOL)) for i in range(9, 12)])    # the pullback breaks: as before
    assert ch.state == CONSOLIDATION


def test_p2_on_a_proved_trend_keeps_st2_through_the_ranging_reading(st):
    m = down_trend_with_pullback(sw(st, **{ST: True, P2: True}))
    assert run(m, [(i, quiet(i, 11650, **RANGING_OK)) for i in range(3, 9)]) == [] and m.now.state == TREND


def test_p2_without_slow_trend_changes_nothing(st):
    for p2 in (False, True):
        m = emerging_with_failed_extension(sw(st, **{P2: p2}))
        (ch,) = run(m, [(i, quiet(i, 11650, **CONSOL)) for i in range(3, 7)])
        assert ch.state == CONSOLIDATION


def test_p2_on_a_healthy_emerging_trend_that_proves_becomes_a_trend_as_before(st):
    m = started(sw(st, **{ST: True, P2: True}))
    (ch,) = run(m, proof_candles(1, 11649))
    assert ch.state == TREND


def test_p2_on_a_temporary_pause_then_continuation_still_continues(st):
    """Consolidation after the failed extension, then a close below the lower band: a breakout down again."""
    m = emerging_with_failed_extension(sw(st, **{ST: True, P2: True}))
    run(m, [(i, quiet(i, 11650, **CONSOL)) for i in range(3, 6)])
    assert m.now.state == CONSOLIDATION
    (ch,) = run(m, [(6, F(6, c=11640, lower=11645))])
    assert (ch.state, ch.direction) == (EMERGING, DOWN)
