from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace as NS
import pytest
from market_structure.lifecycle import M5Fact, Lifecycle
from trading.authority import Authority

T = datetime(2025, 1, 1, tzinfo=timezone.utc)

@pytest.mark.parametrize("want,leg,prices,level,current", [
    ("up","down",["99","101","102"],"100","103"),
    ("down","up",["101","99","98"],"100","97"),
])
def test_fresh_break_needs_completed_closes_and_current_price(want,leg,prices,level,current):
    life = Lifecycle()
    a = NS(life=life)
    def read(since=T, bid=current):
        return Authority._fresh_entry_origin(a,want,since,D(bid))
    for i,price in enumerate(prices,1):
        life.candle(M5Fact(T+timedelta(minutes=i*5),D(price),direction=leg,protected=D(level),established=T))
        if i < 3:
            assert read() is None
    assert "protection break" in read()
    assert read(bid=prices[0]) is None
    assert read(since=T+timedelta(minutes=10)) is None
    # This is admission evidence only: no mutation of lifecycle or notes.
    assert life.stops == {}
    assert life.notes == []

def test_new_leg_after_stale_edge_only_while_protected():
    life = Lifecycle()
    a = NS(life=life)
    life.candle(M5Fact(T+timedelta(minutes=15),D(105),direction="up",protected=D(100),established=T+timedelta(minutes=10)))
    assert Authority._fresh_entry_origin(a,"up",T,D(104))
    assert not Authority._fresh_entry_origin(a,"up",T,D(99))
    assert not Authority._fresh_entry_origin(a,"up",T+timedelta(minutes=11),D(104))

@pytest.mark.parametrize("kind,origin,entry,expected", [
    ("rejected", True, "105", True),
    ("rejected", False, "105", False),
    ("rejected", True, "111", False),
    ("testing", True, "105", False),
])
def test_stale_range_edge_is_not_waiver_of_actual_room(monkeypatch,kind,origin,entry,expected):
    from strategies.common import LEVEL_REVERSAL
    import pma.direction
    edge = {"kind": kind, "time_utc": T.isoformat()}
    rd = {"destination_edge": "top", "destination": "115", "reached": True, "last_edge": edge}
    monkeypatch.setattr(pma.direction, "range_destination", lambda *a: rd)
    a = NS(e=NS(s=NS(switches=NS(v115_entry_policy=True)), prospective=NS(_context=lambda:None)),
           s=NS(market=NS(points_per_pip=1)),
           _fresh_entry_origin=lambda *a: "confirmed new movement" if origin else None)
    why,_ = Authority._opportunity(a, LEVEL_REVERSAL,"up",D(entry),D(entry)-D(10),None)
    assert (why is None) == expected

@pytest.mark.parametrize("kind", ["range rejection","exhaustion","failed movement","failed premise","failed passage"])
@pytest.mark.parametrize("origin", [False,True])
def test_fresh_origin_is_required_after_stopped_movement(kind,origin):
    from market_structure.lifecycle import Stop
    from strategies.common import DIRECT_MOVEMENT
    life=Lifecycle()
    life._stop(Stop("up",kind,T,D(110),"old premise"))
    a=NS(life=life, e=NS(s=NS(switches=NS(v115_entry_policy=True)),prospective=NS(direction_now=lambda:None)),
         evidence=lambda *a: ["existing signal"],_fresh_entry_origin=lambda *a: "new structural origin" if origin else None)
    why,facts=Authority._movement(a,DIRECT_MOVEMENT,"up",D(105),{})
    assert (why is None) == origin
    assert "up" in life.stops

@pytest.mark.parametrize("parent,ready,providers,expected",[
    ("down",True,True,"down"),(None,True,True,"up"),
    (None,False,True,None),(None,True,False,None)])
def test_local_plan_ownership_does_not_override_parent(parent,ready,providers,expected):
    from trading.authority import Owned
    from market_structure.dominant import role
    a=NS(dominant={"direction":parent,"scale":"1d" if parent else None},
         e=NS(s=NS(switches=NS(v115_entry_policy=True))),
         rows={tf:{"provider_decision":"resolved" if providers else None} for tf in ("1w","1d")},
         h4=NS(reading=lambda:{"ready":ready,"direction":"up"}))
    state={"opportunities":[{"trade":"BUY"},{"trade":"SELL"}]}
    result=Owned(NS(),a)._own(state)
    assert [o["shared_role"] for o in result["opportunities"]]==[role(expected,t) for t in ("BUY","SELL")]
    assert a.dominant["direction"]==parent
    assert "shared_role" not in state["opportunities"][0]

def test_native_level_rejection_can_supersede_only_an_older_exhaustion():
    from strategies.common import LEVEL_REVERSAL
    from market_structure.lifecycle import Stop
    for kind,offset,expected in [
        ("exhaustion",5,True), ("range rejection",5,True),
        ("exhaustion",-5,False), ("failed premise",5,False)]:
        life=Lifecycle()
        life._stop(Stop("up",kind,T,D(110),"old movement"))
        a=NS(life=life,e=NS(s=NS(switches=NS(v115_entry_policy=True)),prospective=NS(direction_now=lambda:None)),
             evidence=lambda *a:[],_fresh_entry_origin=lambda *a:None)
        why,_=Authority._movement(a,LEVEL_REVERSAL,"up",D(105),
            {"pierce_utc":(T+timedelta(minutes=offset)).isoformat()})
        assert (why is None)==expected
        assert "up" in life.stops

def test_new_native_level_rotation_still_needs_room(monkeypatch):
    import pma.direction
    from strategies.common import LEVEL_REVERSAL
    edge={"kind":"rejected","time_utc":T.isoformat()}
    monkeypatch.setattr(pma.direction,"range_destination",lambda *a: {
        "destination_edge":"top","destination":"115","reached":True,"last_edge":edge})
    a=NS(e=NS(s=NS(switches=NS(v115_entry_policy=True)), prospective=NS(_context=lambda:None)),
         s=NS(market=NS(points_per_pip=1)),_fresh_entry_origin=lambda *a:None)
    for offset,price,furthest,expected in [(5,"105","100",True),(-5,"105","100",False),
                                         (5,"111","100",False),(5,"105","112",False)]:
        ctx={"pierce_utc":(T+timedelta(minutes=offset)).isoformat(),"furthest":furthest}
        why,_=Authority._opportunity(a,LEVEL_REVERSAL,"up",D(price),D(price)-10,None,D(0),ctx)
        assert (why is None)==expected
