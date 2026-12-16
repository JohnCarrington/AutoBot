"""The one-way trend proof's minimum run and option B (owner, 16 December 2026): the setting
[market_states] one_way_min_candles (3) and the switch ANALYSER_TREND_PROOF_ONE_WAY_PROVISIONAL (off if left out; matters
only with ANALYSER_TREND_PROOF_ONE_WAY on). Made-up features; never contacts IG. Checks:

  1. the setting loads as 3; the switch is off if left out, reads on, is in .env.example as off and in the "off if
     left out" list;
  2. the minimum: with 3, a 2-candle one-way run does not prove the trend and a 3-candle run does; with 1 (ND-01 as
     built) the 2-candle run does; with the one-way switch off the 3-candle run does not;
  3. option B: a trend proved by the one-way route is cancelled by the emerging trend's cancel rule until it passes
     the normal proof; a cancel completing on the candle that would prove it wins; a later normal proof ends the
     provisional status; a trend proved the normal way is never provisional; off: the one-way trend is kept as built;
     on with the one-way proof off: nothing changes."""

from decimal import Decimal as D

import pytest

from analyser.states import CONSOLIDATION, DOWN, EMERGING, TREND
from config.settings_loader import load_settings
from config.switches import OPTIONAL
from rejection.watch import CONFIRMATION, SELL
from tests.technical.test_market_states import OPEN, PIVOT, F, downtrend, ev, machine, proof_candles, run, setups  # noqa: F401
from tests.technical.test_market_states import st  # noqa: F401
from tests.technical.test_pivot_trend import MinCandles
from tests.technical.test_regime_corrections import With

W, B = "analyser_trend_proof_one_way", "analyser_trend_proof_one_way_provisional"
NAME = "ANALYSER_TREND_PROOF_ONE_WAY_PROVISIONAL"


def sw(st, n=None, **on):
    s = With(st, **{"analyser_pivot_trend": False, W: False, B: False, "analyser_trend_holds_to_100ema": False} | on)
    return s if n is None else MinCandles(s, n)


# ---- 1. the setting and the switch ---------------------------------------------------------------------------------

def test_the_minimum_loads_as_the_owners_3():
    assert load_settings().market_states.one_way_min_candles == 3


def test_the_switch_is_off_if_left_out_and_reads_on(tmp_path, pretend_switches):
    text = "".join(l + "\n" for l in pretend_switches.read_text().splitlines() if not l.startswith(NAME + "="))
    p = tmp_path / "s.env"
    p.write_text(text)
    assert getattr(load_settings(switches_from=p).switches, B) is False
    p.write_text(text + f"{NAME}=on\n")
    assert getattr(load_settings(switches_from=p).switches, B) is True


def test_the_switch_is_in_env_example_as_off_and_optional():
    from pathlib import Path
    assert f"{NAME}=off" in (Path(__file__).resolve().parents[2] / ".env.example").read_text().splitlines()
    assert OPTIONAL[NAME] == "off"


# ---- 2. the minimum run --------------------------------------------------------------------------------------------

LEVEL = 11660        # the pivot the emerging trend was rejected at (PIVOT): its cancel is 2 closes back above it


def started_red(settings):
    """An emerging trend down started by a red candle (low 11649): one-way run 1."""
    m = machine(settings)
    run(m, [(0, F(0, o=11652, c=11650))], {0: [ev(1, CONFIRMATION, SELL, OPEN)]}, setups(**{"1": PIVOT}))
    assert (m.now.state, m.now.direction, m.one_way_n) == (EMERGING, DOWN, 1)
    return m


def red_no_new_low(i):
    """A red candle that makes no new low (low 11649.5, the extreme is 11649) and is no failed bounce."""
    return F(i, o=11651, c=11650, h=11652, l=D("11649.5"), ema100=11700)


def drop(i):
    """A red new-low candle (11646) passing every other part of the proof, with no failed bounce before it."""
    return proof_candles(i - 1, 11649)[1][1]


def test_minimum_3_a_two_candle_run_does_not_prove_the_trend(st):
    m = started_red(sw(st, **{W: True}))
    assert run(m, [(1, drop(1))]) == [] and m.now.state == EMERGING


def test_minimum_3_a_three_candle_run_proves_the_trend(st):
    m = started_red(sw(st, **{W: True}))
    assert run(m, [(1, red_no_new_low(1))]) == [] and m.one_way_n == 2
    (ch,) = run(m, [(2, drop(2))])
    assert (ch.state, ch.direction) == (TREND, DOWN)
    assert "every candle since the emerging trend started was red (no pullback; ANALYSER_TREND_PROOF_ONE_WAY)" \
           in ch.reason


def test_minimum_1_a_two_candle_run_proves_the_trend_as_built(st):
    m = started_red(sw(st, n=1, **{W: True}))
    (ch,) = run(m, [(1, drop(1))])
    assert (ch.state, ch.direction) == (TREND, DOWN)


def test_one_way_off_the_three_candle_run_does_not_prove_the_trend(st):
    m = started_red(sw(st))
    run(m, [(1, red_no_new_low(1))])
    assert run(m, [(2, drop(2))]) == [] and m.now.state == EMERGING


# ---- 3. option B ---------------------------------------------------------------------------------------------------

def one_way_trend(settings):
    m = started_red(settings)
    run(m, [(1, red_no_new_low(1))])
    (ch,) = run(m, [(2, drop(2))])
    assert ch.state == TREND and "ANALYSER_TREND_PROOF_ONE_WAY" in ch.reason
    return m


def back_above(i):
    """A close back above the rejected pivot 11660 that ends nothing else (no new low, 100 EMA above)."""
    return F(i, o=11661, c=11662, h=11663, l=11660, ema100=11700)


def test_b_on_the_one_way_trend_is_provisional_and_the_cancel_rule_ends_it(st):
    m = one_way_trend(sw(st, **{W: True, B: True}))
    assert m.ow_prov is True
    assert run(m, [(3, back_above(3))]) == []
    (ch,) = run(m, [(4, back_above(4))])
    assert ch.state != TREND and ch.reason.startswith("the emerging down trend was cancelled: 2 closes in a row back "
                                                      "above the pivot 11660.0")
    assert m.ow_prov is False


def test_b_off_the_one_way_trend_is_kept_as_built(st):
    m = one_way_trend(sw(st, **{W: True}))
    assert m.ow_prov is False
    assert run(m, [(3, back_above(3)), (4, back_above(4))]) == [] and m.now.state == TREND


def test_b_on_the_cancel_wins_on_the_candle_that_would_prove_the_trend(st):
    """Candle 1 closes back above the pivot (a red candle, so the run holds); candle 2 is a red new low that passes the
    one-way proof and is also the second close in a row above the pivot: the cancel wins."""
    def run_it(settings):
        m = started_red(settings)
        assert run(m, [(1, F(1, o=11664, c=11662, h=11665, l=11650, ema100=11700))]) == [] and m.one_way_n == 2
        tail = F(2, o=11665, c=11661, h=11666, l=11640, lower=11640, reached_lower=True, lower_slope=-1,
                 stack="down", stacked_for=4, ema7=11662, ema13=11663, ema21=11664, ema100=11690)
        return run(m, [(2, tail)])
    (ch,) = run_it(sw(st, **{W: True, B: True}))
    assert ch.state != TREND and ch.reason.startswith("the emerging down trend was cancelled")
    (ch,) = run_it(sw(st, **{W: True}))              # option B off: the one-way proof makes the trend, as built
    assert ch.state == TREND and "ANALYSER_TREND_PROOF_ONE_WAY" in ch.reason


def test_b_on_a_later_normal_proof_ends_the_provisional_status(st):
    m = one_way_trend(sw(st, **{W: True, B: True}))
    assert run(m, proof_candles(3, 11646)) == [] and m.now.state == TREND     # failed bounce, then a new low 11643
    assert m.ow_prov is False
    assert run(m, [(5, back_above(5)), (6, back_above(6))]) == [] and m.now.state == TREND


def test_b_on_a_new_low_that_fails_the_normal_proof_keeps_it_provisional(st):
    m = one_way_trend(sw(st, **{W: True, B: True}))
    red = F(3, o=11648, c=11647, h=11649, l=D("11646.5"), ema100=11700)       # red, no new low: no failed bounce
    assert run(m, [(3, red), (4, proof_candles(3, 11646)[1][1])]) == []      # a new low 11643 without a failed bounce
    assert m.now.state == TREND and m.ow_prov is True


def test_b_on_a_trend_proved_the_normal_way_is_never_provisional(st):
    m = downtrend(sw(st, **{W: True, B: True}), 11650)
    (ch,) = run(m, proof_candles(1, 11649))
    assert ch.state == TREND and "ANALYSER_TREND_PROOF_ONE_WAY" not in ch.reason and m.ow_prov is False
    assert run(m, [(3, back_above(3)), (4, back_above(4))]) == [] and m.now.state == TREND


def test_b_on_with_the_one_way_proof_off_changes_nothing(st):
    for b in (False, True):
        m = started_red(sw(st, **{B: b}))
        run(m, [(1, red_no_new_low(1))])
        assert run(m, [(2, drop(2))]) == [] and m.now.state == EMERGING and m.ow_prov is False
