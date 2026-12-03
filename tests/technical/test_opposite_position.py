"""Safety rule 12, opposite an open position (OPPOSITE_POSITION_RULE; owner's research brief, 3 December 2026):

  off (left out): not checked, as before;
  all (option A): no new entry in the opposite direction to any open trade (or order sent and not settled);
  stp (option B): the same, except an entry STP Stage B authorised (its context carries STP's opportunity).

Made-up ideas and open trades; contacts nobody."""

from datetime import timedelta
from decimal import Decimal as D

import pytest

from config.switches import SWITCHES, read_switches
from safety.rules import AccountFunds, OpenTrade, decide, order_for
from strategies.common import BOLLINGER_BOUNCE_5M, BREAKOUT, BUY, EMA_PULLBACK, SELL, SLOW_GRIND, Idea
from tests.technical.test_orders import Over
from tests.technical.test_trading import U

T = U(2026, 11, 4, 10, 0)                                                  # a Wednesday, inside every strategy's hours
STP = {"stp": {"opportunity": "STP-20261104-001", "key": "k", "bypass": []}}


def settings(pretend_switches, mode):
    from config.settings_loader import load_settings
    s = load_settings(switches_from=pretend_switches).for_pair("GBPUSD")
    sw = {k: True for k in ("slow_grind", "ema_pullback", "bollinger_bounce", "bollinger_bounce_5m", "range_trade",
                            "breakout", "level_reversal")}
    return Over(s, switches=sw | ({} if mode is None else {"opposite_position_rule": mode}))


def idea(strategy, direction, ctx=None):
    return Idea("GBPUSD", strategy, direction, T, D("13400.0"), "trend", "down", None, "sell side", ["made up"], True,
                "", dict(ctx or {}))


def go(S, i, open_trades=()):
    return decide(S, order_for(S, i), list(open_trades), AccountFunds(D(20000), T - timedelta(minutes=30)), T, False, [])


SELL_OPEN = OpenTrade(SLOW_GRIND, SELL, T - timedelta(minutes=40), D(12), D(10))
BUY_OPEN = OpenTrade(EMA_PULLBACK, BUY, T - timedelta(minutes=40), D(12), D(10))


def rule12(d):
    return [r for r in d.reasons if r.startswith("opposite an open position")]


# ---- the switch --------------------------------------------------------------------------------------------------

def test_the_switch_is_off_if_left_out_and_takes_only_off_all_or_stp(tmp_path):
    f = tmp_path / ".env"
    f.write_text("PAIRS_ON=GBPUSD\n")
    assert "OPPOSITE_POSITION_RULE" in SWITCHES
    name, check = SWITCHES["OPPOSITE_POSITION_RULE"]
    assert name == "opposite_position_rule"
    for v, want in (("off", "off"), ("all", "all"), ("stp", "stp"), (" ALL ", "all")):
        assert check(v) == want
    for bad in ("on", "a", "b", ""):
        with pytest.raises(ValueError):
            check(bad)
    values, _ = read_switches(f)
    assert values.get("opposite_position_rule", "off") == "off"


def test_left_out_of_settings_the_rule_is_off(pretend_switches):
    S = settings(pretend_switches, None)
    assert S.switches.opposite_position_rule == "off"
    assert go(S, idea(BREAKOUT, BUY), [SELL_OPEN]).allowed


# ---- off: exactly as before ----------------------------------------------------------------------------------------

def test_off_lets_an_opposite_entry_through(pretend_switches):
    S = settings(pretend_switches, "off")
    assert go(S, idea(BREAKOUT, BUY), [SELL_OPEN]).allowed
    assert go(S, idea(BREAKOUT, SELL), [BUY_OPEN]).allowed


# ---- option A ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("direction,open_trade", [(BUY, SELL_OPEN), (SELL, BUY_OPEN)])
def test_all_refuses_an_entry_opposite_an_open_trade(pretend_switches, direction, open_trade):
    S = settings(pretend_switches, "all")
    d = go(S, idea(BREAKOUT, direction), [open_trade])
    assert not d.allowed
    assert rule12(d) == [f"opposite an open position: 1 {open_trade.direction} trade(s) open ({open_trade.strategy})"]


def test_all_refuses_an_stp_authorised_entry_too(pretend_switches):
    S = settings(pretend_switches, "all")
    assert rule12(go(S, idea(BOLLINGER_BOUNCE_5M, BUY, STP), [SELL_OPEN]))


def test_all_leaves_same_direction_and_no_open_trade_alone(pretend_switches):
    S = settings(pretend_switches, "all")
    assert go(S, idea(BREAKOUT, BUY)).allowed
    assert not rule12(go(S, idea(BREAKOUT, SELL), [SELL_OPEN]))
    assert go(S, idea(BREAKOUT, SELL), [SELL_OPEN]).allowed


def test_all_counts_every_open_trade_and_names_their_strategies(pretend_switches):
    S = settings(pretend_switches, "all")
    other = OpenTrade(BOLLINGER_BOUNCE_5M, SELL, T - timedelta(minutes=10), D(12), D(10))
    assert rule12(go(S, idea(BREAKOUT, BUY), [SELL_OPEN, other, BUY_OPEN])) == [
        "opposite an open position: 2 sell trade(s) open (Bollinger bounce 5m, slow grind)"]


# ---- option B ------------------------------------------------------------------------------------------------------

def test_stp_refuses_an_unauthorised_opposite_entry(pretend_switches):
    S = settings(pretend_switches, "stp")
    assert rule12(go(S, idea(BREAKOUT, BUY), [SELL_OPEN])) == [
        "opposite an open position: 1 sell trade(s) open (slow grind); STP Stage B did not authorise this entry"]


def test_stp_lets_an_stp_authorised_opposite_entry_through(pretend_switches):
    S = settings(pretend_switches, "stp")
    assert not rule12(go(S, idea(BOLLINGER_BOUNCE_5M, BUY, STP), [SELL_OPEN]))


@pytest.mark.parametrize("ctx", [{}, {"stp": {}}, {"stp": {"opportunity": ""}}, {"signal": "x"}])
def test_stp_without_an_stp_opportunity_is_not_authorised(pretend_switches, ctx):
    S = settings(pretend_switches, "stp")
    assert rule12(go(S, idea(BOLLINGER_BOUNCE_5M, BUY, ctx), [SELL_OPEN]))
