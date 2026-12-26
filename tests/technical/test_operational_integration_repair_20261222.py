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


def test_rt1_ranging_permission_no_longer_bypasses_operational_validation():
    from strategies.common import RANGE_TRADE, LEVEL_REVERSAL, allowed
    from tests.technical.test_operational_intelligence_20261222 import _settings, _ctx
    s = _settings(PMA_DIRECTIONAL_ASSESSMENT="on", PMA_DIRECTIONAL_VALIDATION="on",
                  PMA_VALIDATION_RANGE_TRADE="on", PMA_VALIDATION_LEVEL_REVERSAL="on",
                  RANGE_REGIME_TIMING="on")
    seen = []
    def validate(strategy, *args):
        seen.append(strategy)
        return {"outcome": "contradicted", "basis": "PMA", "why": "range edge already reached"}
    for strategy in (RANGE_TRADE, LEVEL_REVERSAL):
        reasons, _ = allowed(s, strategy, "sell", D("12790"), NS(state="trend", direction="up"), None, None,
                             U(14), _ctx(), validate=validate)
        assert any("PMA_VALIDATION" in r for r in reasons)
    assert seen == [RANGE_TRADE, LEVEL_REVERSAL]


def test_actual_order_geometry_uses_offer_and_stop_distance():
    from trading.engine import _ExecutionAssessment
    seen = []
    e = NS(s=NS(market=NS(points_per_pip=1), chart=NS(price="sell"), switches=NS(),
                pma_validation=NS(unresolved="admit")),
           prospective=NS(validation=lambda *args: seen.append(args) or {"outcome": "contradicted", "why": "no room"}))
    v = _ExecutionAssessment(e)
    idea = NS(strategy=SLOW_GRIND, direction="buy", entry_price=D("12790"), context={})
    assert v(idea, U(14), (D("12790"), D("12791.5")), D("15"), D("20")) == "no room"
    assert seen[0][3:] == (D("12791.5"), {"stop": D("12776.5"), "target": D("12811.5")})
    assert not idea.context["execution_assessment"]["passed"]
    seen.clear()
    assert "no longer reaches" in v(idea, U(14), (D("12789"), D("12790.5")), D(15), D(20))
    assert not seen
    assert not v.applies(STP_STRUCTURAL)


def test_tick_strategy_uses_structural_not_directional_validation_at_send():
    from trading.engine import _ExecutionAssessment
    seen = []
    e = NS(s=NS(market=NS(points_per_pip=1), chart=NS(price="sell"), switches=NS()),
           prospective=NS(_structural_refusal=lambda *args: seen.append(args) or None))
    v = _ExecutionAssessment(e)
    idea = NS(strategy=MOMENTUM, direction="buy", entry_price=D("12790"), context={})
    assert v(idea, U(14), (D("12790"), D("12791.5")), D("31.5"), None) is None
    assert seen[0] == (MOMENTUM, "buy", D("12791.5"), {"stop": D("12760"), "target": None})


def test_executable_fill_outside_range_is_not_assigned_rotation_premise():
    from strategies.common import trade_premise
    from tests.technical.test_operational_intelligence_20261222 import _settings, _ctx
    s = _settings()
    assert trade_premise(s, SLOW_GRIND, "buy", _ctx(), entry=D("12813")) is None
    assert trade_premise(s, SLOW_GRIND, "buy", _ctx(), entry=D("12790"))["kind"] == "edge trade"


def test_opposite_credible_idea_protects_without_closing_or_touching_stp():
    from trading.engine import Trading
    et = Trading.__new__(Trading)
    calls = []
    et.prospective = NS(directional=True)
    et.manager = NS(trades={n: NS(reference=n, direction=d, strategy=s, open=True)
                           for n, d, s in (("sell", "sell", SLOW_GRIND), ("buy", "buy", SLOW_GRIND),
                                           ("stp", "sell", STP_STRUCTURAL))},
                    protect=lambda ref, why, price: calls.append(ref) or True)
    et._close_price = lambda t, at: D("12770")
    et._movement(U(14), opposite="buy")
    et._movement(U(14), opposite="buy")
    assert calls == ["sell"]


def test_operational_tick_is_processed_before_tick_strategy_and_only_once():
    from trading.engine import Trading
    from contextlib import nullcontext
    e = Trading.__new__(Trading)
    seen = []
    e.ready, e.zone_entry, e.authority = True, None, None
    e.manager = NS(on_policy_tick=lambda t: seen.append(("management", t.time)) or False)
    e._lock, e._recording_after = nullcontext(), nullcontext
    e.s = NS(switches=NS(ema_pullback_intrabar=False), chart=NS(price="sell"))
    e.prospective = NS(operational=True, on_price=lambda t, *args: seen.append(("pma", t)))
    e.ticks = NS(on_tick=lambda t: seen.append(("strategy", t.time)))
    tick = NS(time=U(14), sell=D("12780"), buy=D("12781.5"))
    e.on_tick(tick)
    e._assess_tick(tick)  # sampled price for the same tick
    assert seen == [("management", tick.time), ("pma", tick.time), ("strategy", tick.time)]


def test_completed_candle_and_buffered_future_tick_are_causal():
    from trading.prospective_recording import ProspectiveRecorder
    from pma.evidence import PMA
    rec = ProspectiveRecorder.__new__(ProspectiveRecorder)
    rec.s = NS(chart=NS(price="sell"))
    rec.operational, rec.pma = True, PMA(D(1))
    rec._next_end, rec._pending, rec._last_fed, rec._waiting = U(14, 5), [], None, []
    trace = []
    rec._structure_tick = lambda t, *a: trace.append(("tick", t))
    rec.structure_events = lambda c: ()
    rec._refresh_direction = lambda t: trace.append(("close", t))
    rec._warn = lambda *a: pytest.fail(str(a))
    rec.on_price(U(14, 4), D(12780), D(12780), D(12781))
    rec.on_price(U(14, 6), D(12782), D(12782), D(12783))
    assert rec._direction is None
    c = NS(start=U(14), end=U(14, 5), sell_high=D(12781), sell_low=D(12779), sell_close=D(12780))
    rec.on_candle(c, decision=True)
    assert rec.pma.clock == c.end
    assert trace == [("tick", U(14, 4)), ("close", c.end)]
    rec.drain_pending()
    assert trace[-1] == ("tick", U(14, 6))
    assert rec.pma.clock == U(14, 6)


# The real sender still runs its complete safety checks and uses the same quote for
# the operational check and the broker order. No external broker is contacted.
from tests.technical.test_orders import S  # noqa: F401

def test_real_sender_does_not_send_an_order_with_insufficient_executable_room(S):
    from tests.technical.test_orders import make, idea
    from trading.engine import _ExecutionAssessment
    sender, ig, *_ = make(S)
    actual = []
    s = NS(market=NS(points_per_pip=1), chart=NS(price="sell"),
           switches=NS(pma_validation_slow_grind=True), pma_validation=NS(unresolved="admit"))
    rec = NS(validation=lambda *args: actual.append(args) or {"outcome": "contradicted", "why": "no room"})
    sender.movement_validation = _ExecutionAssessment(NS(s=s, prospective=rec))
    r = sender.place(idea(SLOW_GRIND, "buy"), calendar=[])
    assert not r.ok and r.what == "movement refused"
    assert not ig.orders_sent()
    assert actual[0][3] == D("13401.5")
    assert actual[0][4]["stop"] == D("13386.5")


def test_real_sender_safety_still_decides_before_operational_assessment(S):
    from tests.technical.test_orders import make, idea
    sender, ig, *_ = make(S)
    class Never:
        def applies(self, strategy):
            raise AssertionError("paused trading must not reach the movement check")
    sender.movement_validation = Never()
    r = sender.place(idea(SLOW_GRIND), paused=True, calendar=[])
    assert not r.ok and r.what == "safety refused"
    assert not ig.orders_sent()
