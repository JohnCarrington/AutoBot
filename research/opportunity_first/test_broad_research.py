from datetime import datetime,timedelta
from broad_research import oracle,features,as_session,UK
from news_policy_research import ceiling
import numpy as np

def test_bid_side_spread():
    v,legs=oracle([100,110,90],2,.9)
    assert round(v,1)==28.2
    assert legs==[(1,0,1),(-1,1,2)]

def test_features_ignore_future():
    start=datetime(2025,1,2,5,tzinfo=UK)
    r=[(start+timedelta(minutes=i*5),100+i,101+i,99+i) for i in range(60)]
    inds=as_session(r)
    j=10;i=inds[j]
    a=features(r,inds,j,None)
    b=features(r[:i+1],as_session(r[:i+1]),j,None)
    assert np.array_equal(a,b,equal_nan=True)

def test_short_blackout_splits_adjacent_bars():
    start=datetime(2026,9,17,12,tzinfo=UK)
    # Release at first sample, next quote five minutes later:
    # a 0/5 blackout has no interior bars, but cannot hold across it.
    prices=[100,150,151]
    rows=[(start+timedelta(minutes=5*i),p-.45,p+.45,p,p,p) for i,p in enumerate(prices)]
    assert round(ceiling(rows,1,[start],None,None),1)==50.1
    assert round(ceiling(rows,1,[start],0,5),1)==0.1
