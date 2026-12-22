"""Focused regression cases from the operational integration review.

These are synthetic, decision-path tests, not a replay of the screenshot.
"""
from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace as NS

import pytest

from tests.technical.test_operational_intelligence_20261222 import U, _mi, _recorder, _manager
from strategies.common import BREAKOUT, EMA_PULLBACK, SLOW_GRIND, LSR, MOMENTUM, STP_STRUCTURAL


@pytest.mark.parametrize("strategy", [EMA_PULLBACK, SLOW_GRIND, LSR, MOMENTUM])
@pytest.mark.parametrize("direction,entry,stop,target,edge", [
    ("buy", "12814", "12798", "12834", "top"),
    ("sell", "12745", "12760", "12725", "bottom"),
])
def test_unconfirmed_range_escape_is_not_a_fresh_rotation(strategy, direction, entry, stop, target, edge):
    mi = _mi(NS(edge=edge, kind="testing", test=2, extreme=D(entry), time_utc=U(14)))
    mi.h4.invalidation = None  # isolate the range constraint: no other barrier can refuse the idea
    mi.hourly.upper, mi.hourly.lower = D("12802.6"), D("12748.7")
    mi.regime.range_high, mi.regime.range_low = mi.hourly.upper, mi.hourly.lower
    rec = _recorder(mi)
    why = rec._structural_refusal(strategy, direction, D(entry), {"stop": D(stop), "target": D(target)})
    assert why and "not confirmed" in why


def test_existing_breakout_exception_and_return_toward_range_preserved():
    mi = _mi(NS(edge="top", kind="testing", test=2, extreme=D("12795"), time_utc=U(14)))
    rec = _recorder(mi)
    assert rec._structural_refusal(BREAKOUT, "buy", D("12795"), {"stop": D("12783"), "target": None}) is None
    assert rec._structural_refusal(EMA_PULLBACK, "sell", D("12795"), {"stop": D("12805"), "target": D("12775")}) is None
    assert rec._structural_refusal(STP_STRUCTURAL, "buy", D("12795"), {"stop": D("12783"), "target": None}) is None


def test_confirmed_new_hourly_trend_can_trade_beyond_old_range():
    mi = _mi()
    mi.hourly.state = "emerging trend"
    mi.hourly.direction = "up"
    mi.regime.regime, mi.regime.direction = "EMERGING", "up"
    rec = _recorder(mi)
    assert rec._structural_refusal(EMA_PULLBACK, "buy", D("12795"), {"stop": D("12785"), "target": D("12805")}) is None


@pytest.mark.parametrize("reward,expected", [("4.6", True), ("5.0", False), ("5.4", False)])
def test_reference_compares_actual_ratio_not_rounded_display(reward, expected):
    from pma.opportunity import available
    a = {"risk_pips": "10.0", "own_target_pips": reward}
    assert available(a)["below_reference"] is expected


def test_management_retries_declined_reduction_and_never_reduces_twice():
    from trading.engine import Trading
    manager, calls = _manager()
    trade = manager.trades["AB1"]
    trade.strategy = MOMENTUM
    trade.half_retry_at = None
    def half(t, price, why, at):
        calls.append("half")
        t.half_done = True
    manager._structure_half = half
    engine = Trading.__new__(Trading)
    engine.manager = manager
    engine.prospective = NS(directional=True, movement_action=lambda t, p: [("reduce", "destination reached")])
    engine._close_price = lambda t, at: D("12760")   # not profitable for this sell
    engine._movement(U(14))
    assert calls == ["hold"]
    assert ("AB1", "reduce") not in engine._movement_done

    engine._close_price = lambda t, at: D("12750")
    engine._movement(U(14, 5))
    assert calls == ["hold", "half", "break-even"]
    assert ("AB1", "reduce") in engine._movement_done
    engine._movement(U(14, 10))
    assert calls == ["hold", "half", "break-even"]


def test_failed_broker_reduction_observes_existing_retry_time():
    manager, calls = _manager()
    trade = manager.trades["AB1"]
    trade.half_retry_at = None
    def refuse(t, price, why, at):
        calls.append("half declined")
        t.half_retry_at = at + timedelta(seconds=60)
    manager._structure_half = refuse
    assert manager.reduce("AB1", "destination", D("12750"), U(14)) is False
    assert manager.reduce("AB1", "destination", D("12750"), U(14) + timedelta(seconds=30)) is False
    assert calls.count("half declined") == 1
