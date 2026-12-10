"""Small independent checks of the research calculation, not runtime tests."""
from datetime import datetime,timedelta
from opportunity_research import oracle,payoff,events,replay,UK

def rows(values):
    start=datetime(2026,9,14,6,0,tzinfo=UK)
    return [(start+i*timedelta(minutes=5),p-.45,p+.45,p,p,p)
            for i,p in enumerate(values)]

def test_oracle_charges_spread_for_both_legs():
    rs=rows([100,110,90])
    value,legs=oracle(rs,2)
    assert abs(value-28.2)<1e-8
    assert legs==[(1,0,1),(-1,1,2)]
    assert all(abs(payoff(rs,d,a,b)-(9.1 if d==1 else 19.1))<1e-8 for d,a,b in legs)

def test_event_prefix_invariance():
    rs=rows([100+i*.2 for i in range(25)]+[110,90,110])
    for i in range(12,len(rs)):
        for d in [-1,1]:
            assert events(rs,i,d)==events(rs[:i+1],i,d)

def test_replay_no_negative_holding_times_or_overlap():
    rs=rows([100+i for i in range(30)]+[130-i*2 for i in range(35)])
    ts=replay(rs,{'breakout','impulse','rotation'})
    assert all(a<b for a,b,*_ in ts)
    assert all(a[1]<=b[0] for a,b in zip(ts,ts[1:]))
