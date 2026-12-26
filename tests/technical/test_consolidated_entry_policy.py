"""Consolidation invariants using actual config and order-authority implementation."""
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from config.settings_loader import load_settings
from config.switches import read_switches
from strategies.common import DIRECT_MOVEMENT, EMA_PULLBACK, SLOW_GRIND, RANGE_TRADE, LEVEL_REVERSAL, STP_STRUCTURAL, BOLLINGER_BOUNCE
from safety.rules import OpenTrade, _limits
from trading.authority import Authority
from trading import entry_policy

ROOT = Path(__file__).resolve().parents[2]
PROFILE = ROOT / "deploy/v115-consolidated.env.example"
T = datetime(2025,12,16,10,tzinfo=timezone.utc)


def test_profile_exactly_proven_except_explicit_policy_and_trading_disabled():
    reference, old_problems = read_switches(ROOT / "deploy/v115-entry-repair-replay.env.example")
    candidate, new_problems = read_switches(PROFILE)
    assert not old_problems and not new_problems
    expected = dict(reference, v115_entry_policy=True, trading=False)
    assert candidate == expected
    s = load_settings(switches_from=PROFILE).for_pair("GBPUSD")
    assert s.switches.v115_entry_policy and s.switches.strategy_specific_management
    assert s.limits.max_open_trades == 7
    assert s.switches.counter_trend_room_check
    assert not s.switches.ema_pullback_cancel_on_ema21_cross
    assert s.switches.ema_pullback_intrabar and s.switches.ema_pullback_recheck_at_open


@pytest.mark.parametrize("paper", [True, False])
def test_baseline_refusal_and_fail_closed_policy_exception(paper, monkeypatch):
    a = object.__new__(Authority)
    a.e = NS(s=NS(switches=NS(v115_entry_policy=True)), sender=NS(paper=paper))
    idea = NS(strategy=DIRECT_MOVEMENT, direction="buy", context={})
    quote = (D(100),D("100.3"))
    def explode(*args):
        raise ValueError("missing context")
    monkeypatch.setattr(entry_policy, "extra_refusal", explode)
    a._judge = lambda *args: ("spread/other baseline refusal", {})
    assert a(idea,T,quote,D(12),None) == "spread/other baseline refusal"
    a._judge = lambda *args: (None, {})
    assert "could not be judged" in a(idea,T,quote,D(12),None)
    assert not a.last["passed"]
    a.e.s.switches.v115_entry_policy=False
    assert a(idea,T,quote,D(12),None) is None


@pytest.mark.parametrize("strategy", [DIRECT_MOVEMENT, EMA_PULLBACK, SLOW_GRIND, RANGE_TRADE, LEVEL_REVERSAL, STP_STRUCTURAL, BOLLINGER_BOUNCE])
def test_all_strategies_share_seven_position_limit(strategy):
    s = load_settings(switches_from=PROFILE).for_pair("GBPUSD")
    order = NS(idea=NS(strategy=strategy,direction="buy"))
    opened = [OpenTrade(strategy,"buy",T,D(12),D(1)) for _ in range(7)]
    assert not _limits(s,order,opened[:6])
    assert len(_limits(s,order,opened)) == 1


@pytest.mark.parametrize("room,send", [("14.9",False),("15",True)])
def test_live_shaped_sender_enforces_policy_before_broker_order(tmp_path, room, send):
    """Real sender and policy gate; synthetic shared assessment and IG double only."""
    from test_orders import Over, make, idea
    s = Over(load_settings(switches_from=PROFILE).for_pair("GBPUSD"),
             orders={"folder":tmp_path/"orders"}, safety={"folder":tmp_path/"safety"})
    sender, ig, *_ = make(s,t=T)
    assert not sender.paper
    a = object.__new__(Authority)
    a.e = NS(s=s,sender=sender,prospective=NS(_context=lambda:None))
    a.s, a.pip = s,D(s.market.points_per_pip)
    a._judge = lambda *args:(None,{"state":"temporary correction","room_check":{"room_pips":room}})
    sender.movement_validation = a
    result = sender.place(idea(SLOW_GRIND,t=T),calendar=[])
    assert result.ok is send
    assert len(ig.orders_sent()) == int(send)
    if send:
        body = ig.orders_sent()[0][3]
        assert body["stopDistance"] == 10 and body["limitDistance"] == 40
    else:
        assert result.what == "movement refused" and "temporary correction" in result.reasons[0]
