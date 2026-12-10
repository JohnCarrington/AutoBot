from datetime import datetime,timedelta
import numpy as np
from data import Session,UK,sessions,ticks
from engine import Candidate,observe,simulate,replay,hindsight
from research import target_legs

def build(p,first=0,minutes=5,spread=.9):
    p=np.array(p,dtype=float)+13000
    start=datetime(2025,1,2,6,0,tzinfo=UK)-timedelta(minutes=first*minutes)
    return Session('2025-01-02',tuple(start+timedelta(minutes=i*minutes) for i in range(len(p))),
                   p-spread/2,p+spread/2,first,minutes,'synthetic fixture')

def test_no_lookahead():
    rng=np.random.default_rng(2)
    a=np.cumsum(rng.normal(0,3,199));b=a.copy();b[90:]+=100
    ca=[c for c in observe(build(a,24)) if c.index<90]
    cb=[c for c in observe(build(b,24)) if c.index<90]
    assert len(ca)==len(cb)>0
    for x,y in zip(ca,cb):
        assert (x.index,x.side,x.kind,x.extreme,x.boundary)==(y.index,y.side,y.kind,y.extreme,y.boundary)
        assert np.allclose(x.features,y.features,equal_nan=True)

def test_cost_and_delay():
    s=build([0,5,10,15,20]);c=Candidate(0,1,'rotation',12999,13014,1,())
    t=simulate(s,c)
    assert t.entry==1 and t.exit==3 and abs(t.net-9.1)<1e-7 and t.reason=='opposite_range_edge'
    assert abs(simulate(s,c,extra_cost=1).net-(t.net-1))<1e-7
    s=build([0,-5,-10,-15,-20]);c=Candidate(0,-1,'rotation',-13001,-12986,1,())
    t=simulate(s,c)
    assert t.entry==1 and t.exit==3 and abs(t.net-9.1)<1e-7

def test_premise_and_failed_expansion():
    s=build([0,2,1,-4,-5]);c=Candidate(0,1,'transition',13000,13012,1,())
    t=simulate(s,c);assert t.exit==3 and t.reason=='premise_stop' and t.net<0
    s=build([0,2,15,9,8,7]);c=Candidate(0,1,'expansion',12995,13011,1,())
    t=simulate(s,c);assert t.exit==4 and t.reason=='failed_expansion'

def test_scheduler():
    s=build([0,2,5,8,11,15]);c=Candidate(0,1,'transition',12995,13010,1,())
    d=Candidate(1,-1,'transition',-13020,-12980,1,())
    ts=replay(s,[c,d],[2.,100.],threshold=1.)
    assert len(ts)==1 and ts[0].side==1 and ts[0].entry==1
    assert replay(s,[c,d],[-1.,-1.],threshold=0.)==[]

def test_hindsight():
    s=build([0,10,0,20]);v=hindsight(s)
    assert abs(v-37.3)<1e-8
    value,legs=target_legs(s,25)
    assert len(legs)==2 and value>=25 and hindsight(s,1)<25
    assert abs(hindsight(s,3)-v)<1e-8

def test_complete_grid():
    s=build(np.zeros(175))
    rows=[(t,b,a,'fixture') for t,b,a in zip(s.stamps,s.bid,s.ask)]
    assert len(sessions(rows))==1
    assert len(sessions(rows[:-1]))==0

def test_tick_adapter():
    from tempfile import TemporaryDirectory
    from pathlib import Path
    from datetime import timezone
    base=int(datetime(2025,1,2,6,tzinfo=timezone.utc).timestamp()*1e9)
    arr=np.array([[base+1e9,1.3000,1.3001],[base+30e9,1.3002,1.3003],
                  [base+61e9,1.3004,1.3006]])
    with TemporaryDirectory() as folder:
        np.save(Path(folder)/'2025-01-02.npy',arr)
        rows=list(ticks(folder))
        assert len(rows)==2 and abs(rows[0][1]-13002)<1e-8
        assert abs(rows[0][2]-13003)<1e-8 and rows[0][0].minute==1
        assert abs(rows[1][2]-13006)<1e-8

if __name__=='__main__':
    tests=[test_no_lookahead,test_cost_and_delay,test_premise_and_failed_expansion,test_scheduler,test_hindsight,test_complete_grid,test_tick_adapter]
    for t in tests:t()
    print(f'{len(tests)} direct tests passed')
