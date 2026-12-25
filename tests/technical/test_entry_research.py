from decimal import Decimal as D
from types import SimpleNamespace as NS

import pytest

from strategies.common import DIRECT_MOVEMENT, EMA_PULLBACK, SLOW_GRIND, LEVEL_REVERSAL, RANGE_TRADE
from trading.entry_research import extra_refusal, RULES

def setup(strategy, direction="buy", state="temporary correction", room="5", evidence=None,
          basis="ordinary", reason="EMA21 price cross; movement", hourly="down", boundary=101):
    a=NS(pip=D(1),s=NS(),guard=NS(broke=NS(upper=D(boundary),lower=D(90))),
         e=NS(prospective=NS(_context=lambda:NS(hourly=NS(direction=hourly,state="established down trend")))))
    idea=NS(strategy=strategy,direction=direction,context={"direct_basis":basis,"tick":{"why":reason}})
    rec={"state":state,"evidence":evidence or [],"room_check":{"room_pips":room}}
    return a,idea,["100","100.3"],D(10),rec

def test_only_ema21_owns_cross_and_no_duplicate_pullback():
    assert extra_refusal(*setup(DIRECT_MOVEMENT,reason="EMA pullback; price movement"),["distinct_ema"]).startswith("E1")
    assert extra_refusal(*setup(DIRECT_MOVEMENT),["distinct_ema"]) is None

@pytest.mark.parametrize("direction,room,expected",[( "buy","14.9",True),("sell","15",False),("buy","UNKNOWN",True),("sell","20",False)])
def test_correction_room_at_existing_multiple(direction,room,expected):
    assert bool(extra_refusal(*setup(DIRECT_MOVEMENT,direction,room=room),["correction_room"]))==expected

def test_early_reversal_is_not_treated_as_a_temporary_correction():
    assert extra_refusal(*setup(DIRECT_MOVEMENT,state="developing reversal",room="1", evidence=["opposite protection breached"]),RULES) is None

def test_original_range_trade_unchanged():
    assert extra_refusal(*setup(RANGE_TRADE),RULES) is None

def test_arrived_pullback_refused_but_active_journey_allowed(monkeypatch):
    import strategies.common
    monkeypatch.setattr(strategies.common,"trade_premise",lambda *a:{"arrived_before_entry": True})
    assert extra_refusal(*setup(EMA_PULLBACK),["arrived_pullback"]).startswith("E2")
    monkeypatch.setattr(strategies.common,"trade_premise",lambda *a:{"arrived_before_entry": False})
    assert extra_refusal(*setup(EMA_PULLBACK),["arrived_pullback"]) is None

def test_first_recross_inside_failed_break_requires_support():
    assert extra_refusal(*setup(DIRECT_MOVEMENT,basis="break"),["unconfirmed_break"]).startswith("E4")
    assert extra_refusal(*setup(DIRECT_MOVEMENT,basis="break",boundary=99),["unconfirmed_break"]) is None
    assert extra_refusal(*setup(DIRECT_MOVEMENT,basis="break",evidence=["new structure"]),["unconfirmed_break"]) is None

def test_weak_level_reversal_only_against_hourly_intact_move():
    assert extra_refusal(*setup(LEVEL_REVERSAL,room="1.6"),["weak_reversal"]).startswith("E5")
    assert extra_refusal(*setup(LEVEL_REVERSAL,room="1.6",hourly="up"),["weak_reversal"]) is None
    assert extra_refusal(*setup(LEVEL_REVERSAL,room="1.6",evidence=["reversal"]),["weak_reversal"]) is None

def test_rule_disabled_is_baseline_semantics():
    assert extra_refusal(*setup(DIRECT_MOVEMENT,reason="EMA pullback; price movement"),[]) is None

def test_new_confirmed_major_rejection_after_exhaustion_is_fresh():
    from trading.entry_research import fresh_major_rejection
    from datetime import datetime,timezone,timedelta
    old=datetime(2025,12,18,11,20,tzinfo=timezone.utc)
    j=NS(live=True,status="REJECTED",direction="up",resumed_utc=None,
         rejected_at={"class":"Major","time_utc":"2025-12-18T14:25:00Z","low":13426.7,"high":13438.0})
    a=NS(e=NS(prospective=NS(_context=lambda:NS(journey=j))))
    stop=NS(kind="exhaustion",at=old)
    assert fresh_major_rejection(a,"down",D("13414.7"),stop)
    assert not fresh_major_rejection(a,"down",D("13427.0"),stop)
    assert not fresh_major_rejection(a,"up",D("13414.7"),stop)
    assert not fresh_major_rejection(a,"down",D("13414.7"),NS(kind="failed premise",at=old))
    assert not fresh_major_rejection(a,"down",D("13414.7"),NS(kind="exhaustion",at=old+timedelta(hours=4)))
    j.status="ARRIVED"
    assert not fresh_major_rejection(a,"down",D("13414.7"),stop)
