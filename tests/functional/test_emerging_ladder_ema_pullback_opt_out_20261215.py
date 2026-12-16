"""PR-2 (owner, 15 December 2026; profit_retention_investigation_20261215.md): EMERGING_LADDER_EXCLUDES_EMA_PULLBACK,
off if left out. On: the EMA pullback is left out of the emerging-trend ladder, whatever state it opened in; its stop,
take profit and TP100 lock are unchanged; every other strategy keeps the ladder exactly as before (acceptance PR2-1 to
PR2-5). Prices as in tests/functional/test_emerging_ladder.py (sell prices; buy 1.5 above). Nothing contacts IG."""

from decimal import Decimal as D

import pytest

from config.settings_loader import load_settings
from strategies.common import BREAKOUT, BUY, EMA_PULLBACK, LEVEL_REVERSAL, RANGE_TRADE, SELL, SLOW_GRIND
from tests.functional.test_emerging_ladder import BUY_UP, DOWN, SELL_DOWN, UP, manager, moved, new_trade, feed
from tests.technical.test_trade_manager import Over
from trade_manager.manager import STOPPED_BY_IG, ladder_applies

LADDERED = (BREAKOUT, LEVEL_REVERSAL, RANGE_TRADE)


def settings(pretend_switches, tmp_path, opt_out: str | None):
    """The real settings, the ladder on, and EMERGING_LADDER_EXCLUDES_EMA_PULLBACK as given (None: left out)."""
    text = "".join(line + "\n" for line in pretend_switches.read_text().splitlines()
                   if not line.startswith(("EMERGING_LADDER=", "EMERGING_LADDER_EXCLUDES_EMA_PULLBACK=")))
    text += "EMERGING_LADDER=on\n"
    if opt_out is not None:
        text += f"EMERGING_LADDER_EXCLUDES_EMA_PULLBACK={opt_out}\n"
    env = tmp_path / f"switches_{opt_out}.env"
    env.write_text(text)
    return Over(load_settings(switches_from=env).for_pair("GBPUSD"), trade_manager={"folder": tmp_path / "tm"})


@pytest.fixture
def ON(pretend_switches, tmp_path):
    return settings(pretend_switches, tmp_path, "on")


@pytest.fixture(params=["off", None], ids=["off", "left out"])
def OFF(pretend_switches, tmp_path, request):
    return settings(pretend_switches, tmp_path, request.param)


def test_the_switch_is_off_if_left_out(pretend_switches, tmp_path):
    s = settings(pretend_switches, tmp_path, None)
    assert s.switches.emerging_ladder_excludes_ema_pullback is False


# ---- PR2-1: off (or left out): exactly as before --------------------------------------------------------------------

def test_off_the_ema_pullback_opened_in_emerging_is_laddered_as_before(OFF):
    t = new_trade(OFF, strategy=EMA_PULLBACK, direction=BUY, state=UP)
    m, sender = manager(OFF, t)
    feed(m, BUY_UP)
    assert ladder_applies(OFF, t) and moved(sender) == [D("106.5"), D("111.5")]


# ---- PR2-2: on: no ladder for the EMA pullback; its other exits unchanged -------------------------------------------

@pytest.mark.parametrize("direction,state,rows", [(BUY, UP, BUY_UP), (SELL, DOWN, SELL_DOWN)])
def test_on_the_ema_pullback_gets_no_ladder_move(ON, direction, state, rows):
    t = new_trade(ON, strategy=EMA_PULLBACK, direction=direction, state=state)
    m, sender = manager(ON, t)
    feed(m, rows)
    assert not ladder_applies(ON, t)
    assert sender.moves == [] and t.stop_moves == [] and t.stop_level is None and t.open


def test_on_the_ema_pullback_is_not_stopped_at_plus_5_when_price_comes_back(ON):
    t = new_trade(ON, strategy=EMA_PULLBACK, direction=BUY, state=UP)
    m, sender = manager(ON, t)
    feed(m, BUY_UP[:3] + [(111.5, 111.5, 104, 105)])     # back through +5: the ladder would have stopped it
    assert t.open and sender.moves == []


def test_on_the_ema_pullback_keeps_its_stop_take_profit_and_lock(ON, pretend_switches, tmp_path):
    off = settings(pretend_switches, tmp_path, "off")
    a = new_trade(ON, strategy=EMA_PULLBACK, direction=BUY, state=UP)
    b = new_trade(off, strategy=EMA_PULLBACK, direction=BUY, state=UP)
    for k in ("stop_pips", "take_profit_pips", "lock", "close_at", "trail_from", "break_even_after"):
        assert getattr(a, k) == getattr(b, k), k
    assert a.ladder is False and b.ladder is True


def test_on_the_ema_pullback_still_reaches_its_stop_at_the_broker(ON):
    t = new_trade(ON, strategy=EMA_PULLBACK, direction=BUY, state=UP, stop="12")
    m, _ = manager(ON, t)
    feed(m, [(100, 101, 99.9, 100.5), (100.5, 101, 88, 89)])          # sell low 88: through 101.5 - 12 = 89.5
    assert not t.open and t.decisions[-1].kind == STOPPED_BY_IG


# ---- PR2-3 / PR2-4: every other strategy unchanged ------------------------------------------------------------------

@pytest.mark.parametrize("strategy", LADDERED)
def test_on_every_other_eligible_strategy_is_laddered_as_before(ON, strategy):
    t = new_trade(ON, strategy=strategy, direction=BUY, state=UP)
    m, sender = manager(ON, t)
    feed(m, BUY_UP)
    assert ladder_applies(ON, t) and moved(sender) == [D("106.5"), D("111.5")]


def test_on_trades_opened_in_trend_are_unchanged(ON):
    for s in (EMA_PULLBACK, SLOW_GRIND, BREAKOUT):
        t = new_trade(ON, strategy=s, direction=BUY, state="trend up")
        assert not ladder_applies(ON, t)


def test_on_the_tick_strategies_still_have_no_ladder(ON):
    t = new_trade(ON, strategy="LSR", direction=BUY, state=UP)
    assert t.ladder is False and not ladder_applies(ON, t)


# ---- PR2-5: after a restart the opt-out comes back from the strategy ------------------------------------------------

def test_on_after_a_restart_the_ema_pullback_still_has_no_ladder(ON):
    t = new_trade(ON, strategy=EMA_PULLBACK, direction=BUY, state=UP)
    m, _ = manager(ON, t)
    feed(m, BUY_UP[:3])
    m.save_state()
    again = new_trade(ON, strategy=EMA_PULLBACK, direction=BUY, state=UP)
    m2, sender2 = manager(ON)
    assert m2.restore(again, m.load_state())
    m2.add(again)
    feed(m2, BUY_UP[3:])
    assert sender2.moves == [] and again.ladder is False
