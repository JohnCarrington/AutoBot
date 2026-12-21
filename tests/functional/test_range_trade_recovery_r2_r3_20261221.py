"""R2 and R3 of range_trade_recovery_design_20261220.md (owner, 21 December 2026: "removing the inappropriate Market
Analyser dependencies"), each off if left out:
- RANGE_TRADE_NO_ANALYSER_LEVEL_CLOSE: the range trade is not closed on the analyser watcher's level rejection;
- RANGE_TRADE_NO_EMERGING_LADDER: the range trade is left out of the emerging-trend ladder.
Every other strategy unchanged. Prices as in tests/technical/test_trade_manager.py and
tests/functional/test_emerging_ladder.py. Nothing contacts IG."""

from dataclasses import fields
from decimal import Decimal as D

import pytest

from config.settings_loader import load_settings
from strategies.common import (BOLLINGER_BOUNCE_5M, BUY, LEVEL_REVERSAL, RANGE_TRADE, SELL, SWITCH,
                               closed_on_level_rejection)
from tests.functional.test_emerging_ladder import BUY_UP, UP, feed, manager, moved, new_trade
from tests.technical.test_trade_manager import Over, run, trade
from trade_manager.manager import CLOSE, Rejection, ladder_applies

R2, R3 = "RANGE_TRADE_NO_ANALYSER_LEVEL_CLOSE", "RANGE_TRADE_NO_EMERGING_LADDER"


def settings(pretend_switches, tmp_path, r2: str | None = None, r3: str | None = None):
    """The real settings with the ladder on, and R2 / R3 as given (None: left out)."""
    text = "".join(line + "\n" for line in pretend_switches.read_text().splitlines()
                   if not line.startswith(("EMERGING_LADDER=", f"{R2}=", f"{R3}=")))
    text += "EMERGING_LADDER=on\n"
    for name, v in ((R2, r2), (R3, r3)):
        if v is not None:
            text += f"{name}={v}\n"
    env = tmp_path / f"switches_{r2}_{r3}.env"
    env.write_text(text)
    return Over(load_settings(switches_from=env).for_pair("GBPUSD"), trade_manager={"folder": tmp_path / "tm"})


def test_both_switches_are_off_if_left_out(pretend_switches, tmp_path):
    s = settings(pretend_switches, tmp_path)
    assert s.switches.range_trade_no_analyser_level_close is False
    assert s.switches.range_trade_no_emerging_ladder is False


# ---- R2: the level-rejection close ----------------------------------------------------------------------------------

REJ = {1: [Rejection(BUY, D("97.0"), "S2 96.8")]}               # a bounce up: against a sell
ROWS = [(100, 100.5, 98, 99), (99, 99.5, 96.5, 97.5)]


@pytest.mark.parametrize("r2", ["off", None], ids=["off", "left out"])
def test_r2_off_a_range_trade_is_closed_on_a_level_rejection_as_before(pretend_switches, tmp_path, r2):
    s = settings(pretend_switches, tmp_path, r2=r2)
    tr = trade(s, RANGE_TRADE, SELL)
    (d,) = run(s, tr, ROWS, rejections=REJ)
    assert tr.level_close and (d.kind, d.price) == (CLOSE, D("98.5")) and "S2 96.8" in d.why


def test_r2_on_a_range_trade_is_not_closed_on_a_level_rejection(pretend_switches, tmp_path):
    s = settings(pretend_switches, tmp_path, r2="on")
    tr = trade(s, RANGE_TRADE, SELL)
    assert run(s, tr, ROWS, rejections=REJ) == [] and tr.open and tr.level_close is False


def test_r2_on_the_bollinger_bounce_5m_keeps_its_level_close(pretend_switches, tmp_path):
    s = settings(pretend_switches, tmp_path, r2="on")
    assert closed_on_level_rejection(BOLLINGER_BOUNCE_5M, s)
    assert not closed_on_level_rejection(RANGE_TRADE, s) and closed_on_level_rejection(RANGE_TRADE)


@pytest.mark.parametrize("strategy", sorted(SWITCH))
def test_r2_on_every_other_strategy_is_unchanged(pretend_switches, tmp_path, strategy):
    on, off = settings(pretend_switches, tmp_path, r2="on"), settings(pretend_switches, tmp_path, r2="off")
    if strategy != RANGE_TRADE:
        assert closed_on_level_rejection(strategy, on) == closed_on_level_rejection(strategy, off) \
            == closed_on_level_rejection(strategy)


# ---- R3: the emerging-trend ladder ----------------------------------------------------------------------------------

@pytest.mark.parametrize("r3", ["off", None], ids=["off", "left out"])
def test_r3_off_a_range_trade_opened_in_emerging_is_laddered_as_before(pretend_switches, tmp_path, r3):
    s = settings(pretend_switches, tmp_path, r3=r3)
    t = new_trade(s, strategy=RANGE_TRADE, direction=BUY, state=UP)
    m, sender = manager(s, t)
    feed(m, BUY_UP)
    assert ladder_applies(s, t) and moved(sender) == [D("106.5"), D("111.5")]


def test_r3_on_a_range_trade_gets_no_ladder_move(pretend_switches, tmp_path):
    s = settings(pretend_switches, tmp_path, r3="on")
    t = new_trade(s, strategy=RANGE_TRADE, direction=BUY, state=UP)
    m, sender = manager(s, t)
    feed(m, BUY_UP)
    assert t.ladder is False and not ladder_applies(s, t) and sender.moves == [] and t.stop_moves == []


def test_r3_on_other_strategies_are_still_laddered(pretend_switches, tmp_path):
    s = settings(pretend_switches, tmp_path, r3="on")
    t = new_trade(s, strategy=LEVEL_REVERSAL, direction=BUY, state=UP)
    m, sender = manager(s, t)
    feed(m, BUY_UP)
    assert ladder_applies(s, t) and moved(sender) == [D("106.5"), D("111.5")]


# ---- switches off: identity for every strategy; on: only the range trade's two fields change ---------------------

def _plan(s, strategy, direction):
    t = new_trade(s, strategy=strategy, direction=direction, state=UP)
    return {f.name: getattr(t, f.name) for f in fields(t)}


@pytest.mark.parametrize("strategy", sorted(SWITCH))
@pytest.mark.parametrize("direction", [BUY, SELL])
def test_switches_off_identity_and_on_changes_only_the_range_trade(pretend_switches, tmp_path, strategy, direction):
    left_out = _plan(settings(pretend_switches, tmp_path), strategy, direction)
    off = _plan(settings(pretend_switches, tmp_path, "off", "off"), strategy, direction)
    on = _plan(settings(pretend_switches, tmp_path, "on", "on"), strategy, direction)
    assert off == left_out
    changed = {k for k in on if on[k] != off[k]}
    if strategy == RANGE_TRADE:
        assert changed == {"level_close", "ladder"} and on["level_close"] is False and on["ladder"] is False
    else:
        assert changed == set()
