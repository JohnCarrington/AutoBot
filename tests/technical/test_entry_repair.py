from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace as NS
import pytest

from market_structure.lifecycle import Lifecycle, Stop, EXHAUSTION, FAILED_PREMISE
from trading.entry_policy import confirmed_resume, rejection_fact, late_grind_refusal, recover_rejection
from strategies.ema_pullback.strategy import EmaPullback, _Setup, HourlyTrend
from strategies.common import SLOW_GRIND
from analyser.regime import JOURNEY, TURN, EDGE

T = datetime(2025,12,16,10,20,tzinfo=timezone.utc)

def config():
    e=NS(setup_expires_after_minutes=20, intrabar_max_entry_slippage_pips=2,
         fast_ema_periods=8,slow_ema_periods=21,entry_lookback_candles=5,
         entry_beyond_pips=3)
    s=NS(ema_pullback=e,chart=NS(price="sell"),market=NS(points_per_pip=1),
         switches=NS(ema_pullback_cancel_on_ema21_cross=False,ema_pullback_recheck_at_open=True))
    return s

def detector():
    s=config(); pb=EmaPullback(s,NS(at=lambda t:HourlyTrend("buy",True,"confirmed")))
    pb.live=True; pb.prev_fast=D(101); pb.prev_slow=D(99)
    pb.last_tick=T+timedelta(minutes=4,seconds=59)
    c=NS(start=T-timedelta(minutes=5),end=T,sell_close=D(102),sell_high=D(105),sell_low=D(98),sell_open=D(100))
    pb.done=[c]
    st=_Setup("buy",c,D(105),["native"],armed_at=T,deferred_at=T+timedelta(minutes=2),deferred_stop_at=T)
    pb.setups=[st]
    return pb,st,c

def test_no_resume_until_confirmed_and_not_daily_reset():
    life=Lifecycle(); life._stop(Stop("up",EXHAUSTION,T,D(104),"extension"))
    assert not confirmed_resume(life,"buy",T+timedelta(minutes=1),T+timedelta(minutes=2))
    life.daily_close(T+timedelta(minutes=3))
    assert not confirmed_resume(life,"buy",T+timedelta(minutes=1),T+timedelta(minutes=4))
    life._stop(Stop("up",EXHAUSTION,T,D(104),"extension"))
    life._valid(T+timedelta(minutes=4),"up","a 5-minute close beyond the failed price")
    assert confirmed_resume(life,"buy",T+timedelta(minutes=1),T+timedelta(minutes=5))
    assert not confirmed_resume(life,"buy",T+timedelta(minutes=4),T+timedelta(minutes=5))

def test_held_original_price_expiry_and_slippage():
    pb,st,_=detector(); now=T+timedelta(minutes=5)
    assert not pb.release_held(now,D(108),lambda x:"resume",120)
    assert st.deferred_at is not None
    assert not pb.release_held(now,D(106),lambda x:"wait",120)
    assert pb.release_held(now,D(106),lambda x:"resume",120)==[st]
    assert st.armed_at==T and st.entry==D(105) and st.rearmed
    assert not pb.release_held(now,D(106),lambda x:"resume",120)

def test_held_adverse_close_cancels_but_wick_does_not():
    pb,st,_=detector()
    c=NS(start=T+timedelta(minutes=5),end=T+timedelta(minutes=10),sell_close=D(100),
         sell_high=D(105),sell_low=D(97),sell_open=D(100))
    pb._intrabar_candle(c,D(101),D(99))
    assert st in pb.setups
    c=NS(start=c.end,end=c.end+timedelta(minutes=5),sell_close=D(98),
         sell_high=D(105),sell_low=D(97),sell_open=D(100))
    pb._intrabar_candle(c,D(100),D(99))
    assert st not in pb.setups

def test_held_expiry_and_opposing_failure():
    pb,st,_=detector(); now=T+timedelta(minutes=20); pb.last_tick=now-timedelta(seconds=1)
    assert not pb.release_held(now,D(106),lambda x:"resume",120)
    assert not pb.setups
    pb,st,_=detector()
    assert not pb.release_held(T+timedelta(minutes=5),D(106),lambda x:"cancel",120)
    assert not pb.setups

def test_rearmed_requires_hourly_trend_and_no_gap():
    pb,st,_=detector(); pb.hourly=NS(at=lambda t:HourlyTrend("sell",True,"other"))
    assert not pb.release_held(T+timedelta(minutes=5),D(106),lambda x:"resume",120)
    assert not pb.setups
    pb,st,_=detector(); pb.last_tick=T
    assert not pb.release_held(T+timedelta(minutes=5),D(106),lambda x:"resume",120)
    assert not pb.setups

def test_no_second_rearm_and_native_touch_metadata():
    pb,st,c=detector(); pb.setups=[]
    idea=NS(direction="buy",entry_price=D(105),context={"intrabar":{
        "live":True,"rearmed":False,"armed_exact":T.isoformat(),"touch_start":c.start.isoformat(),"setup_steps":["native"]}})
    assert pb.defer_entry(idea,T+timedelta(minutes=1),T)
    assert not pb.defer_entry(idea,T+timedelta(minutes=1),T)
    idea.context["intrabar"]["rearmed"]=True
    assert not pb.defer_entry(idea,T+timedelta(minutes=1),T)

def rejection(at=T+timedelta(minutes=5),direction="up",state="REJECTED",klass="Major",resumed=None):
    return NS(live=True,status=state,direction=direction,resumed_utc=resumed,
              rejected_at={"time_utc":at.isoformat(),"class":klass,"low":100,"high":105})

@pytest.mark.parametrize("chart,dir_,valid",[(D(99),"down",True),(D(100),"down",False),(D(102),"down",False),(D(106),"up",False)])
def test_rejection_requires_confirmed_opposite_zone_passage(chart,dir_,valid):
    assert bool(rejection_fact(rejection(),dir_,chart,T+timedelta(minutes=6)))==valid

def test_no_major_recovery_for_failed_movement_or_old_event(monkeypatch):
    life=Lifecycle(); now=T+timedelta(minutes=6)
    engine=NS(s=NS(switches=NS(v115_entry_policy=True)),sender=NS(paper=True),prospective=NS(_context=lambda:NS(journey=rejection())))
    authority=NS(e=engine,life=life)
    life._stop(Stop("down",FAILED_PREMISE,T,D(90),"protected swing"))
    recover_rejection(authority,now,D(99)); assert "down" in life.stops
    life.stops.clear(); life._stop(Stop("down",EXHAUSTION,T+timedelta(minutes=5),D(90),"extension"))
    recover_rejection(authority,now,D(99)); assert "down" in life.stops
    life.stops.clear(); life._stop(Stop("down",EXHAUSTION,T,D(90),"extension"))
    recover_rejection(authority,now,D(99)); assert "down" not in life.stops
    assert life.major_recoveries["down"][0]==T+timedelta(minutes=5)
    life._stop(Stop("down",FAILED_PREMISE,now,D(95),"failed")); assert "down" not in life.major_recoveries

@pytest.mark.parametrize("direction,quote,kind,expected",[
    ("buy",(D(100),D(101)),TURN,True),("buy",(D(98),D(99)),JOURNEY,False),
    ("sell",(D(105),D(106)),TURN,True),("sell",(D(106),D(107)),JOURNEY,False),
    ("buy",(D(100),D(101)),EDGE,False)])
def test_slow_grind_own_destination_only(monkeypatch,direction,quote,kind,expected):
    import strategies.common
    monkeypatch.setattr(strategies.common,"trade_premise",lambda *a:{"kind":kind,"destination":{"klass":"Major","low":"100","high":"105"}})
    a=NS(e=NS(s=NS(switches=NS(v115_entry_policy=True)),sender=NS(paper=True),prospective=NS(_context=lambda:None)),s=NS())
    assert bool(late_grind_refusal(a,NS(strategy=SLOW_GRIND,direction=direction),quote))==expected

def test_calendar_metadata_reconstructs_exact_ohlc_but_keeps_missing_slots():
    from prices.model import Candle,build_from
    from acceptance.repair_calendar_metadata import repaired_candle
    e=T+timedelta(minutes=15)
    starts=[T,T+timedelta(minutes=5),T+timedelta(minutes=10)]
    bounds=NS(hours=NS(next_open=lambda t:t,open_slots=lambda a,b:iter(starts)),bucket=lambda tf,t:(T,e))
    def m5(t,bid):
        n=D(bid)
        return Candle("5m",t,t+timedelta(minutes=5),n+1,n+2,n,n+1,n,n+1,n-1,n,1,1)
    cs=[m5(starts[0],100),m5(starts[2],101)]
    c=build_from("1d",T,e,cs,2)
    repaired,rec=repaired_candle(c,cs,bounds)
    assert repaired.parts==2 and repaired.expected_parts==3
    assert repaired.prices()==c.prices() and rec["missing"]==[starts[1].isoformat()]
    with pytest.raises(ValueError,match="actual components"):
        repaired_candle(c,[cs[0],cs[0]],bounds)
    from dataclasses import replace
    with pytest.raises(ValueError,match="OHLC differs"):
        repaired_candle(replace(c,sell_close=D(999)),cs,bounds)

def test_policy_switch_same_for_paper_and_broker_default_off(monkeypatch):
    from trading.entry_policy import enabled
    monkeypatch.setenv("AUTOBOT_ENTRY_REPAIR","all")
    monkeypatch.setenv("AUTOBOT_ENTRY_RESEARCH","all")
    for paper in (True, False):
        e=NS(sender=NS(paper=paper),s=NS(switches=NS()))
        assert not enabled(e)
        e.s.switches.v115_entry_policy=True
        assert enabled(e)
        e.s.switches.v115_entry_policy=False
        assert not enabled(e)

def test_slow_grind_real_premise_labels_and_zone(monkeypatch):
    from analyser.regime import REVERSAL_RISK, TREND, ZoneRef
    from trading.entry_policy import late_grind_refusal
    zone=ZoneRef(D('13439.5'),D('13450'),'Major','weekly R1')
    j=NS(rejected_at={'low':13426.7,'high':13438,'class':'Major'})
    ctx=NS(candle_utc=T,regime=NS(regime=REVERSAL_RISK,direction='down'),journey=j,barriers=[zone])
    engine=NS(s=NS(switches=NS(v115_entry_policy=True)),sender=NS(paper=True),prospective=NS(_context=lambda:ctx))
    settings=NS(switches=NS(regime_management=True,regime_exhaustion=False))
    a=NS(e=engine,s=settings); idea=NS(strategy=SLOW_GRIND,direction='buy')
    assert 'turn trade destination Major' in late_grind_refusal(a,idea,(D('13440'),D('13440.7')))
    assert late_grind_refusal(a,idea,(D('13438'),D('13438.7'))) is None
