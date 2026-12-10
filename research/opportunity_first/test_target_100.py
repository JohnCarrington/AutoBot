import numpy as np
from broad_research import oracle
from target_100_census import census
from target_100_recognition import candidate,unlimited
from target_100_discriminator import features
from movement_engines import W,N

def test_census():
    rng=np.random.default_rng(2)
    for _ in range(15):
        p=np.cumsum(rng.normal(0,10,12))
        top,selected,legs=census(p,35)
        assert abs(top-oracle(p,len(p)-1)[0])<1e-8
        assert abs(selected-sum(d*(p[b]-p[a])-.9 for d,a,b in legs))<1e-8
        assert all(b<=a2 for (_,a,b),(_,a2,b2) in zip(legs,legs[1:]))
        assert selected>=min(top,35)-1e-8
        if legs:assert len(legs)==1 or oracle(p,len(legs)-1)[0]<min(top,35)+1e-8

def test_prefix():
    rng=np.random.default_rng(2)
    p=np.cumsum(rng.normal(0,3,(3,W+N)),axis=1)
    q=p.copy();q[:,W+80:]+=100
    for k,t,l in [('turn',5,3),('compression',2,6)]:
        assert np.array_equal(candidate(p,k,t,l)[:,:80],candidate(q,k,t,l)[:,:80])
    assert np.allclose(features(p[0],79,1,0),features(q[0],79,1,0))

def test_unlimited():
    p=np.array([10.,15.,8.,24.]);s=np.array([1,-1,1,0])
    assert abs(unlimited(p,s)-oracle(p,3)[0])<1e-8
    assert unlimited(p,np.zeros(4))==0

if __name__=='__main__':
    for test in (test_census,test_prefix,test_unlimited):test()
    print('3 direct tests passed')
