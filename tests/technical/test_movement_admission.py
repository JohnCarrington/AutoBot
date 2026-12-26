from decimal import Decimal as D
from types import SimpleNamespace as NS

import pytest

from strategies.common import DIRECT_MOVEMENT, LEVEL_REVERSAL, SLOW_GRIND, EMA_PULLBACK, RANGE_TRADE, STP_STRUCTURAL, BOLLINGER_BOUNCE
from trading.entry_policy import extra_refusal, movement_admission_refusal

M5 = "confirmed 5-minute movement (development of a new trend)"
H1 = "hourly continuation up, price going on past the last 5-minute close"
EMERGING = "hourly emerging_from_range up, price going on past the last 5-minute close"
NEW_BREAK = "5-minute break of the opposite movement's protection 101, price beyond it"
NEW_REJECT = "rejection at the hourly range bottom at 07:25 UTC"
TARGET = {"reward_to": "the strategy's own target", "reward_pips": "40"}
STRUCT = {"reward_to": "the Major zone", "reward_pips": "40"}

def check(strategy, state, evidence, reward=STRUCT, room="0", direction="buy", h4="NEUTRAL", condition="CORRECTION_ACTIVE"):
    a = NS(pip=D(1), e=NS(prospective=NS(_context=lambda:NS(h4=NS(direction=h4,condition=condition)))))
    idea = NS(strategy=strategy,direction=direction,context={})
    r = {"state":state,"evidence":evidence,"reward":reward,"room_check":{"room_pips":room}}
    return movement_admission_refusal(a,idea,r,D(10))

@pytest.mark.parametrize("evidence", [[M5],[H1],[M5,H1]])
def test_slowing_direct_cannot_reuse_stale_confirmation(evidence):
    assert check(DIRECT_MOVEMENT,"slowing momentum",evidence).startswith("E6")
    assert check(DIRECT_MOVEMENT,"trend continuation",evidence,reward="UNKNOWN").startswith("E7")

@pytest.mark.parametrize("new", [NEW_BREAK,NEW_REJECT,"H1 channel break confirmed at 16 Dec 09:00 UTC"])
def test_new_structural_progress_still_admitted(new):
    assert check(DIRECT_MOVEMENT,"slowing momentum",[M5,new],reward="UNKNOWN") is None

def test_direct_confirmed_emergence_or_known_reward_not_blanket_blocked():
    assert check(DIRECT_MOVEMENT,"unresolved",[EMERGING]) is None
    assert check(DIRECT_MOVEMENT,"trend continuation",[H1],reward=STRUCT) is None

def test_level_reversal_room_and_evidence():
    assert check(LEVEL_REVERSAL,"trend continuation",[H1],reward="UNKNOWN").startswith("E8")
    assert check(LEVEL_REVERSAL,"developing movement",[M5,EMERGING],reward="UNKNOWN").startswith("E8")
    assert check(LEVEL_REVERSAL,"trend continuation",[H1,NEW_REJECT],reward="UNKNOWN") is None
    assert check(LEVEL_REVERSAL,"trend continuation",[H1],reward="UNKNOWN",room="4") is None
    assert check(LEVEL_REVERSAL,"trend continuation",[H1],reward=STRUCT) is None

def test_late_slow_grind_not_a_blanket_zero_room_rule():
    assert check(SLOW_GRIND,"slowing momentum",[M5,H1],reward=TARGET).startswith("E9")
    assert check(SLOW_GRIND,"slowing momentum",[M5,EMERGING],reward=STRUCT) is None
    assert check(SLOW_GRIND,"slowing momentum",[M5,H1],reward=STRUCT) is None
    assert check(SLOW_GRIND,"trend continuation",[H1,NEW_BREAK],reward=TARGET) is None

@pytest.mark.parametrize("direction,h4", [("buy","BEARISH"),("sell","BULLISH")])
def test_conflicting_h4_correction_uses_existing_room_multiple(direction,h4):
    assert check(DIRECT_MOVEMENT,"developing movement",[M5,EMERGING],room="14.9",direction=direction,h4=h4).startswith("E10")
    assert check(DIRECT_MOVEMENT,"developing movement",[M5,EMERGING],room="UNKNOWN",direction=direction,h4=h4).startswith("E10")
    assert check(DIRECT_MOVEMENT,"developing movement",[M5,EMERGING],room="15",direction=direction,h4=h4) is None
    assert check(DIRECT_MOVEMENT,"developing reversal",[NEW_BREAK],room="0",direction=direction,h4=h4) is None

@pytest.mark.parametrize("strategy", [EMA_PULLBACK,RANGE_TRADE,STP_STRUCTURAL,BOLLINGER_BOUNCE])
def test_unrelated_strategies_unchanged(strategy):
    assert check(strategy,"slowing momentum",[M5,H1],reward="UNKNOWN") is None

def test_active_rule_runs_only_when_enabled():
    a=NS(pip=D(1))
    idea=NS(strategy=DIRECT_MOVEMENT,direction="buy",context={})
    rec={"state":"slowing momentum","reward":STRUCT,"evidence":[M5],"room_check":{"room_pips":"0"}}
    assert extra_refusal(a,idea,(D(100),D("100.3")),D(10),rec,[]) is None
    assert extra_refusal(a,idea,(D(100),D("100.3")),D(10),rec,["movement_admission"]).startswith("E6")

def test_emerging_label_cannot_be_used_to_enter_slowing_leg_into_boundary():
    assert check(DIRECT_MOVEMENT,"slowing momentum",[M5,EMERGING],room="1").startswith("E6")
    assert check(DIRECT_MOVEMENT,"slowing momentum",[M5,EMERGING],room="5") is None
    assert check(DIRECT_MOVEMENT,"slowing momentum",[M5,EMERGING,NEW_BREAK],room="1") is None

@pytest.mark.parametrize("remaining,expected", [("14.9",True),("15",False),("25",False)])
def test_late_grind_after_hourly_band_requires_remaining_structural_room(remaining,expected):
    a=NS(pip=D(1))
    idea=NS(strategy=SLOW_GRIND,direction="buy",context={})
    rec={"state":"developing reversal","reward":{"reward_to":"the Major zone","reward_pips":remaining},
         "evidence":[NEW_BREAK],"room_check":{"room_pips":"0","boundary":"hourly Bollinger upper 100"}}
    why=movement_admission_refusal(a,idea,rec,D(10))
    assert bool(why and why.startswith("E11"))==expected
    rec["room_check"]["boundary"]="Moderate zone 100-102"
    assert not movement_admission_refusal(a,idea,rec,D(10))
