"""Direct tests, runnable without pytest."""
import numpy as np
from broad_research import oracle
from movement_engines import movement_signals,entry_ceiling,replay,W,N
from movement_attribution import benchmark
from protection_ceiling import payoff_matrices,constrained

def test_prefix():
    rng=np.random.default_rng(5)
    p=np.cumsum(rng.normal(0,5,(3,W+N)),axis=1)
    q=p.copy();q[:,W+90:]+=1000
    for kind,level in [('grind',12),('fast',14),('reversal',35)]:
        assert np.array_equal(movement_signals(p,kind,level)[:,:90],movement_signals(q,kind,level)[:,:90])

def test_entry_ceiling():
    p=np.array([10.,14.,6.,20.])
    s=np.array([1,-1,1,0])
    assert abs(entry_ceiling(p,s,3)-oracle(p,3)[0])<1e-9
    assert entry_ceiling(p,np.zeros(4),4)==0
    assert abs(entry_ceiling(p,np.array([0,0,1,0]),4)-13.1)<1e-9

def test_replay_cost_delay():
    p=np.array([[10.,14.,18.,12.]])
    s=np.array([[1,0,0,0]])
    d,t=replay(p,s,30,30,10)
    assert abs(d[0]-1.1)<1e-9 and t[0][0][:3]==(0,3,1)
    d,t=replay(p,s,30,30,10,delay=1)
    assert abs(d[0]+2.9)<1e-9 and t[0][0][:3]==(1,3,1)
    d,t=benchmark(np.array([[0.,5.,10.,3.,-2.]]),5)
    assert abs(d[0]-(3-5-.9+3-(-2)-.9))<1e-9

def test_protection():
    p=np.array([0.,10.,5.,20.]);valid,mats=payoff_matrices(p)
    assert abs(constrained(valid,mats,100)-oracle(p,4)[0])<1e-9
    assert abs(constrained(valid,mats,4,k=1)-14.1)<1e-9
    assert abs(constrained(valid,mats,5,k=1)-19.1)<1e-9
    assert abs(constrained(valid,mats,0,k=1,kind='initial')-19.1)<1e-9

if __name__=='__main__':
    for test in (test_prefix,test_entry_ceiling,test_replay_cost_delay,test_protection):test()
    print('4 direct tests passed')
