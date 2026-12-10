from datetime import datetime,timedelta
import numpy as np
from data import Session,UK
from engine import Candidate,simulate
from tick_replay import tick_simulate,oracle,quote_grid

def test_stop_between_samples():
    stamps=tuple(datetime(2026,10,22,6,0,tzinfo=UK)+timedelta(minutes=5*i) for i in range(5))
    b=np.array([13000,13004,13007,13010,13015],dtype=float)
    s=Session('2026-10-22',stamps,b,b+1,0,5,'fixture')
    t=stamps[0].timestamp()
    raw=np.array([[t-1,13000,13001],[t+1,13002,13003],[t+2,12997,12998],[t+299,13004,13005],[t+599,13007,13008],[t+899,13010,13011],[t+1199,13015,13016],[t+1201,13015,13016]])
    c=Candidate(0,1,'transition',13000,13015,1,())
    x=tick_simulate(s,raw,c)
    assert x['reason']=='premise_stop' and x['entry_utc']==t+1 and x['exit_utc']==t+2 and x['net']==-6
    assert simulate(s,c).net>0

def test_oracle():
    r=np.array([[1,100,101],[2,110,111],[3,100,101],[4,120,121]])
    a=oracle(r,1,5,target=25)
    assert a['max_pips_by_position_count']==[19.,28.]
    assert a['min_positions_for_target']==2 and a['unlimited_oracle_pips']==37

if __name__=='__main__':
    test_stop_between_samples();test_oracle();print('2 tick replay tests passed')
