"""Opportunity-led research prototype. No broker/runtime integration."""
from __future__ import annotations
from dataclasses import dataclass,asdict
from collections import defaultdict
import numpy as np
from data import Session

KINDS=('transition','expansion','rotation')
@dataclass(frozen=True)
class Candidate:
    index:int
    side:int
    kind:str
    extreme:float       # in directional price coordinates (side*mid)
    boundary:float      # opposite edge of the armed range
    buffer:float
    features:tuple

@dataclass(frozen=True)
class Trade:
    kind:str
    side:int
    signal:int
    entry:int
    exit:int
    entry_price:float
    exit_price:float
    net:float
    mfe:float
    mae:float
    initial_risk:float
    reason:str

def features(s,i,d,kind,extreme,boundary,buffer,mid=None):
    if mid is None:mid=s.mid
    p=mid[:i+1]*d;v=p[-1];f=[KINDS.index(kind),(s.stamps[i].hour*60+s.stamps[i].minute-360)/60,
                                    s.ask[i]-s.bid[i],v-extreme,boundary-v,buffer]
    for m in (5,15,30,60,120):
        n=max(1,m//s.minutes)
        if i<n:f.extend([np.nan]*8);continue
        q=p[-n-1:];dq=np.diff(q);eff=np.abs(dq).sum()
        f.extend([v-q[0],v-q.min(),q.max()-v,q.max()-q.min(),eff,
                  (v-q[0])/eff if eff else 0.,float(np.mean(dq>0)),float(np.std(dq))])
    return tuple(float(x) for x in f)

def observe(s:Session):
    """Prior-only watcher. Two independent direction hypotheses; multiple
    kinds may be proposed for the same quote. No market-state admission gate."""
    mid=s.mid; n=len(mid);hour=60//s.minutes
    if n<=hour:return []
    out=[]
    # arm arrays are computed for each observed quote independently. Each
    # decision references only the trailing arm timestamps, never future ones.
    windows=np.lib.stride_tricks.sliding_window_view(mid,hour+1)
    ranges=np.ptp(windows,axis=1);drifts=windows[:,-1]-windows[:,0]
    for d in (1,-1):
        directed=mid*d;w=windows*d
        dist=w[:,-1]-w.min(axis=1);opposite=w.max(axis=1)
        for kind,arm,threshold,minutes in [
            ('transition',(d*drifts<=-10)&(dist<=5),5,15),
            ('compression',(ranges<=15)&(dist<=5),2,30)]:
            mask=np.r_[np.zeros(hour,dtype=bool),arm]
            for i in range(max(s.first,hour+1),n-1):
                start=max(hour,i-minutes//s.minutes)
                armed=np.flatnonzero(mask[start:i])+start
                if not len(armed):continue
                j=int(armed[np.argmin(directed[armed])]);extreme=directed[j]
                # Threshold crossing from a locally armed extreme.
                if directed[i]-extreme<threshold or directed[i-1]-extreme>=threshold:continue
                boundary=float(opposite[j-hour])
                vol=float(np.median(np.abs(np.diff(mid[max(0,i-hour):i+1]))))
                buffer=max(1.,vol*.5,(s.ask[i]-s.bid[i])/2)
                kinds=('transition',) if kind=='transition' else ('expansion','rotation')
                for k in kinds:
                    if k=='rotation' and boundary-directed[i]<=s.ask[i]-s.bid[i]:continue
                    out.append(Candidate(i,d,k,float(extreme),boundary,buffer,features(s,i,d,k,extreme,boundary,buffer,mid)))
    return sorted(out,key=lambda c:(c.index,c.kind,c.side))

def fill_price(s,i,d):return s.ask[i] if d==1 else s.bid[i]
def exit_price(s,i,d):return s.bid[i] if d==1 else s.ask[i]

def simulate(s:Session,c:Candidate,delay=1,extra_cost=0.,mid=None):
    """Next sampled quote execution (not guaranteed intrabar stops).
    A structural premise stop is never widened. Confirmed favorable
    support/resistance swings can ratchet it only after profit >= initial risk."""
    i=c.index+delay;d=c.side
    if i>=len(s.bid)-1:return None
    fill=fill_price(s,i,d);stop=c.extreme-c.buffer
    # Stop coordinate from midpoint structure, converted at entry using
    # observed half-spread. Actual exit uses the correct quote side.
    stop-= (s.ask[i]-s.bid[i])/2
    target=c.boundary-(s.ask[i]-s.bid[i])/2
    if d*exit_price(s,i,d)<=stop:return None
    if c.kind=='rotation' and target<=d*fill+extra_cost:return None
    risk=d*fill-stop
    # Round-trip additional friction, separate from observed spread.
    if mid is None:mid=s.mid
    q=mid*d;mfe=-np.inf;mae=np.inf;accepted=False
    for j in range(i,len(s.bid)):
        px=exit_price(s,j,d);v=d*px;net=d*(px-fill)-extra_cost
        mfe=max(mfe,net);mae=min(mae,net)
        reason=None
        if v<=stop:reason='premise_stop'
        elif c.kind=='rotation' and v>=target:reason='opposite_range_edge'
        elif c.kind=='expansion' and accepted and j>i and q[j]<c.boundary-c.buffer and q[j-1]<c.boundary-c.buffer:reason='failed_expansion'
        elif j==len(s.bid)-1:reason='session_end'
        if reason:return Trade(c.kind,d,c.index,i,j,float(fill),float(px),float(net),float(mfe),float(mae),float(risk),reason)
        if c.kind=='expansion' and q[j]>=c.boundary+c.buffer:accepted=True
        # Confirm a two-sample swing using only quotes already observed.
        # Swing at k=j-2; no action can occur before its confirmation at j.
        k=j-2
        if c.kind!='rotation' and k>=i+2 and mfe>=risk and q[k]==np.min(q[k-2:j+1]):
            proposed=q[k]-c.buffer-(s.ask[j]-s.bid[j])/2
            if proposed<v:stop=max(stop,proposed)
    raise AssertionError('unreachable')

def hindsight(s:Session,k=None):
    """Exact non-overlapping upper bound at executable sampled quotes."""
    b=s.bid[s.first:];a=s.ask[s.first:]
    if k is None:
        flat=0.;long=short=-np.inf
        for bid,ask in zip(b,a):
            flat=max(flat,long+bid,short-ask)
            long=max(long,flat-ask);short=max(short,flat+bid)
        return float(flat)
    prior=np.zeros(len(b))
    for _ in range(k):
        curr=np.zeros(len(b));long=short=-np.inf
        for j in range(1,len(b)):
            long=max(long,prior[j-1]-a[j-1]);short=max(short,prior[j-1]+b[j-1])
            curr[j]=max(curr[j-1],long+b[j],short-a[j])
        prior=curr
    return float(prior[-1])

def replay(s:Session,candidates,scores,threshold=0.,delay=1,extra_cost=0.,enabled=KINDS):
    """Causal scheduler: only same-time proposals compete. Future trades
    are never considered when choosing. One net position, no daily quota."""
    by=defaultdict(list)
    for c,score in zip(candidates,scores):
        if c.kind in enabled and np.isfinite(score) and score>=threshold:by[c.index].append((float(score),c))
    busy=-1;trades=[];mid=s.mid
    for i,cs in sorted(by.items()):
        if i<=busy:continue
        # Stable deterministic ordering, not retrospectively selected.
        for score,c in sorted(cs,key=lambda x:(-x[0],x[1].kind,x[1].side)):
            t=simulate(s,c,delay,extra_cost,mid)
            if t is not None:
                trades.append(t);busy=t.exit;break
            # A rejected next-quote fill still consumed that timestamp.
            busy=max(busy,i+delay)
            break
    return trades
