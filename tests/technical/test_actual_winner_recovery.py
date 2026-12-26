from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from types import SimpleNamespace as NS
import pytest
from trading.authority import Owned
from trading.entry_policy import movement_admission_refusal, release_pullback
from market_structure.lifecycle import Lifecycle, Stop, M5Fact, FAILED_PREMISE
from strategies.common import EMA_PULLBACK
from stp.live_zones import bounce_zone
T=datetime(2025,12,17,8,20,tzinfo=timezone.utc)

def settings(enabled=True):
    return NS(switches=NS(v115_entry_policy=enabled),analyser=NS(out_of_date_after_minutes=15))

def planner_state(created=T-timedelta(minutes=20)):
    o=dict(id="buy",trade="BUY",status="WAITING",entry_zone={"low":"100","high":"105"},
           created_utc=created.strftime("%Y-%m-%dT%H:%M:%SZ"),history=[{"time_utc":created.strftime("%Y-%m-%dT%H:%M:%SZ"),"status":"WAITING"}])
    return dict(current=True,written_utc=T.strftime("%Y-%m-%dT%H:%M:%SZ"),opportunities=[o])

@pytest.mark.parametrize("parent,hourly,enabled,expected",[
    ("up","down",True,True),("up","up",True,False),
    ("up","unresolved",True,False),(None,"down",True,False),
    ("up","down",False,False),("down","down",True,True),
])
def test_bounce_correction_is_local_not_parent_override(parent,hourly,enabled,expected):
    s=settings(enabled)
    a=NS(dominant={"direction":parent,"scale":"1d"},e=NS(s=s),rows={"1h":{"direction":hourly}})
    owned=Owned(NS(),a)._own(planner_state())
    o,_=bounce_zone(s,owned,"buy",D(103),T-timedelta(minutes=10),T)
    assert (o is not None)==expected
    assert owned["opportunities"][0]["shared_role"]==("first direction" if parent=="up" else "reversal" if parent=="down" else "unowned")
    assert a.dominant["direction"]==parent

def test_local_bounce_still_requires_the_historical_zone():
    s=settings()
    a=NS(dominant={"direction":"up","scale":"1d"},e=NS(s=s),rows={"1h":{"direction":"down"}})
    assert bounce_zone(s,Owned(NS(),a)._own(planner_state(T-timedelta(minutes=4))),"buy",D(103),T-timedelta(minutes=10),T)[0] is None
    owned=Owned(NS(),a)._own(planner_state())
    assert bounce_zone(s,owned,"buy",D(99),T-timedelta(minutes=10),T)[0] is None
    owned["opportunities"][0]["status"]="INVALIDATED"
    assert bounce_zone(s,owned,"buy",D(103),T-timedelta(minutes=10),T)[0] is None

def test_ema_chase_requires_all_facts():
    idea=NS(strategy=EMA_PULLBACK)
    base=dict(state="unresolved",evidence=[],room_check={"room_pips":"0","boundary":"hourly Bollinger upper 105"},reward={"reward_to":"Major zone 110","reward_pips":"7.5"})
    assert movement_admission_refusal(NS(),idea,base,D(12)).startswith("E12:")
    for patch in [dict(evidence=["confirmed new leg"]),dict(room_check={"room_pips":"2","boundary":"hourly Bollinger upper 105"}),dict(reward={"reward_pips":"13","reward_to":"Major zone 115"})]:
        assert movement_admission_refusal(NS(),idea,base|patch,D(12)) is None

@pytest.mark.parametrize("fresh,new_failure,expected",[(False,False,"wait"),(True,False,"resume"),(True,True,"cancel")])
def test_ema_held_only_for_independent_recovery(fresh,new_failure,expected):
    s=NS(switches=NS(v115_entry_policy=True),chart=NS(price="sell"),tick_strategies=NS(max_gap_seconds=120))
    life=Lifecycle(); old=T-timedelta(minutes=10)
    life._stop(Stop("up",FAILED_PREMISE,T if new_failure else old,D(105),"failed"))
    st=NS(direction="buy",deferred_at=T-timedelta(minutes=5),deferred_stop_at=old)
    life.last=M5Fact(T,D(106))
    def origin(d,t,p):
        assert t==old
        return "new confirmed movement" if fresh else None
    authority=NS(life=life,_fresh_entry_origin=origin)
    def release(now,price,status,gap):
        assert status(st)==expected
        return []
    runner=NS(week=[1],waiting_for_finished_candle=lambda t:False,pullback=NS(release_held=release))
    release_pullback(NS(s=s,authority=authority,runner=runner),NS(time=T,sell=D(106)))

def test_later_reversal_plan_requires_same_preexisting_zone():
    s=settings()
    a=NS(dominant={"direction":"up","scale":"1d"},e=NS(s=s),rows={"1h":{"direction":"down"}})
    state=planner_state(T-timedelta(minutes=4))
    old=planner_state(T-timedelta(minutes=20))["opportunities"][0]
    old=old|{"id":"sell","trade":"SELL"}
    state["opportunities"].append(old)
    def check():
        return bounce_zone(s,Owned(NS(),a)._own(state),"buy",D(103),T-timedelta(minutes=10),T)[0]
    assert check()["id"]=="buy"
    old["entry_zone"]={"low":"99","high":"105"}
    assert check() is None
    old["entry_zone"]={"low":"100","high":"105"}
    old["created_utc"]=(T-timedelta(minutes=4)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert check() is None
