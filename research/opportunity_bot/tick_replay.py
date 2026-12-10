"""Offline tick execution of frozen five-minute opportunity hypotheses.
Decisions remain on completed 5m quotes; fills and protective exits use
the ordered real quotes. No guaranteed fills, latency, or broker simulation.
"""
from datetime import datetime,timedelta,time,timezone
from pathlib import Path
import argparse,csv,gzip,json
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from data import Session, UK, candles, sessions
from engine import observe,replay,KINDS
from research import prepare

def load_tick_csv(path):
    with gzip.open(path,'rt') as f:
        raw=np.array([(float(r['ts_utc']),float(r['bid']),float(r['ask'])) for r in csv.DictReader(f)])
    if raw.ndim!=2 or raw.shape[1]!=3 or not len(raw):raise ValueError('invalid quote shape')
    if not np.isfinite(raw).all() or np.any(np.diff(raw[:,0])<0) or np.any(raw[:,1]<=0) or np.any(raw[:,2]<raw[:,1]):
        raise ValueError('invalid chronological quote data')
    return raw

def quote_grid(raw,date):
    day=datetime.fromisoformat(date).date()
    start=datetime.combine(day,time(4),UK); first=datetime.combine(day,time(6),UK)
    end=datetime.combine(day,time(20,30),UK)
    # Establish an explicit retrospective data-quality cutoff, before an
    # outage; this is a partial-session diagnostic, never a trading rule.
    gaps=np.flatnonzero(np.diff(raw[:,0])>300)
    applicable=[i for i in gaps if raw[i,0]>=start.timestamp() and raw[i,0]<end.timestamp()]
    if applicable:
        cutoff=raw[applicable[0],0]
        end=min(end,datetime.fromtimestamp(cutoff//300*300,timezone.utc).astimezone(UK))
    stamps=[]; ix=[]
    for i in range(int((end-start).total_seconds()/300)+1):
        t=start+timedelta(minutes=5*i)
        if t.timestamp()>raw[-1,0]:break
        k=np.searchsorted(raw[:,0],t.timestamp(),side='left')-1
        if k<0 or raw[k,0]<t.timestamp()-300:raise ValueError(f'missing completed 5m quote {t}')
        stamps.append(t);ix.append(k)
    if first not in stamps or len(stamps)<26:raise ValueError('no usable session')
    s=Session(date,tuple(stamps),raw[ix,1],raw[ix,2],stamps.index(first),5,'recorded IG ticks')
    return s

def tick_simulate(s,raw,c,extra_cost=0.,latency_s=0.):
    """Use the first quote strictly after decision/latency; update structural
    management at grid boundaries only, and check broker-side stops on each
    quote; gaps execute at observed prices, not at stop/target levels."""
    d=c.side; t=raw[:,0]; mid=s.mid*d
    start=s.stamps[c.index].timestamp()
    i=int(np.searchsorted(t,start+latency_s,side='right'))
    end=s.stamps[-1].timestamp()
    last=int(np.searchsorted(t,end,side='left'))
    if last>=len(raw):raise ValueError('no quote at or after close boundary')
    if i>=last:return None
    fill=raw[i,2 if d==1 else 1]; half=(raw[i,2]-raw[i,1])/2
    stop=c.extreme-c.buffer-half; target=c.boundary-half
    exit_col=1 if d==1 else 2
    if d*raw[i,exit_col]<=stop or (c.kind=='rotation' and target<=d*fill+extra_cost):return None
    risk=d*fill-stop; mfe=-np.inf; mae=np.inf; accepted=False
    k=c.index+1; bounds=np.array([x.timestamp() for x in s.stamps])
    for j in range(i,last+1):
        px=raw[j,exit_col]; v=d*px
        net=d*(px-fill)-extra_cost
        # Completed sampled observations are known before the tick at or
        # after their boundary; each observes only strictly earlier quotes.
        reason=None
        while k<len(bounds) and bounds[k]<=t[j]:
            if c.kind=='expansion' and accepted and k>c.index+1 and mid[k]<c.boundary-c.buffer and mid[k-1]<c.boundary-c.buffer:
                reason='failed_expansion'
            if c.kind=='expansion' and mid[k]>=c.boundary+c.buffer:accepted=True
            swing=k-2
            if c.kind!='rotation' and swing>=c.index+3 and mfe>=risk and mid[swing]==np.min(mid[swing-2:k+1]):
                proposed=mid[swing]-c.buffer-(s.ask[k]-s.bid[k])/2
                if proposed<d*(s.bid[k] if d==1 else s.ask[k]):stop=max(stop,proposed)
            k+=1
        mfe=max(mfe,net);mae=min(mae,net)
        if v<=stop:reason='premise_stop'
        elif c.kind=='rotation' and v>=target:reason='opposite_range_edge'
        elif j==last and reason is None:reason='session_end'
        if reason:
            return dict(kind=c.kind,side=d,signal_utc=start,entry_utc=float(t[i]),exit_utc=float(t[j]),
                        entry_price=float(fill),exit_price=float(px),net=round(float(net),4),
                        initial_risk=round(float(risk),4),mfe=round(float(mfe),4),mae=round(float(mae),4),reason=reason)
    raise AssertionError('unreachable')

def tick_replay(s,raw,cs,scores,threshold,enabled=KINDS,extra_cost=0.,latency_s=0.):
    trades=[];busy=-np.inf
    by={}
    for c,score in zip(cs,scores):
        if c.kind in enabled and np.isfinite(score) and score>=threshold:
            by.setdefault(c.index,[]).append((float(score),c))
    for idx,options in sorted(by.items()):
        stamp=s.stamps[idx].timestamp()
        if stamp<=busy:continue
        _,c=min(options,key=lambda x:(-x[0],x[1].kind,x[1].side))
        trade=tick_simulate(s,raw,c,extra_cost,latency_s)
        if trade is not None:
            trades.append(trade);busy=trade['exit_utc']
        else:
            i=np.searchsorted(raw[:,0],stamp+latency_s,side='right')
            if i<len(raw):busy=raw[i,0]
    return trades

def oracle(raw,first,end,target=100.):
    """Tick hindsight upper bound for up to k non-overlapping positions.
    Exact prefix DP, with exit after entry and same-timestamp handoff allowed
    only for equal quote indices. No claim of predictive ability."""
    r=raw[(raw[:,0]>=first)&(raw[:,0]<end)]; b=r[:,1];a=r[:,2]
    prior=np.zeros(len(b)); result=[]
    for k in range(1,101):
        long=np.maximum.accumulate(prior[:-1]-a[:-1])+b[1:]
        short=np.maximum.accumulate(prior[:-1]+b[:-1])-a[1:]
        curr=np.r_[0.,np.maximum.accumulate(np.maximum(0.,np.maximum(long,short)))]
        result.append(round(float(curr[-1]),3))
        if curr[-1]>=target-1e-8 or np.allclose(curr,prior,atol=1e-8,rtol=0):break
        prior=curr
    # Independent unlimited recurrence, actual spread.
    flat=0.; l=sh=-np.inf
    for bid,ask in zip(b,a):
        flat=max(flat,l+bid,sh-ask);l=max(l,flat-ask);sh=max(sh,flat+bid)
    return {'quotes':len(r),'unlimited_oracle_pips':round(flat,3),
            'max_pips_by_position_count':result,'target_pips':target,'min_positions_for_target':len(result) if result[-1]>=target else None}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archive',required=True);ap.add_argument('--ticks',required=True);ap.add_argument('--out',required=True)
    args=ap.parse_args()
    train=[s for s in sessions(candles(args.archive,side='bid')) if s.date[:7]<='2024-06']
    pr=[prepare(s) for s in train]
    X=np.array([c.features for cs,_ in pr for c in cs]);y=np.concatenate([v for _,v in pr])
    model=HistGradientBoostingRegressor(max_iter=70,max_leaf_nodes=12,min_samples_leaf=80,l2_regularization=3,random_state=19).fit(X,y)
    results=[]
    for path in sorted(Path(args.ticks).glob('*.csv.gz')):
        raw=load_tick_csv(path);date=path.name[:10];s=quote_grid(raw,date)
        cs=observe(s);scores=model.predict(np.array([c.features for c in cs])) if cs else np.zeros(0)
        row={'date':date,'coverage':('full research session' if s.stamps[-1].time()==time(20,30) else 'partial session'),
             'from_uk':s.stamps[s.first].isoformat(),'to_uk':s.stamps[-1].isoformat(),'raw_file_ticks':len(raw),'candidates':len(cs),
             'oracle':oracle(raw,s.stamps[s.first].timestamp(),s.stamps[-1].timestamp()),'comparisons':{}}
        for name,sc,th,en in [('value',scores,5.,KINDS),('unfiltered',np.zeros(len(cs)),0.,KINDS)]+[(k,np.zeros(len(cs)),0.,(k,)) for k in KINDS]:
            ts=tick_replay(s,raw,cs,sc,th,en)
            sample=replay(s,cs,sc,th,enabled=en)
            row['comparisons'][name]={'tick_trades':len(ts),'tick_net_pips':round(sum(t['net'] for t in ts),3),
                                      'sampled_trades':len(sample),'sampled_net_pips':round(sum(t.net for t in sample),3),'trades':ts}
        results.append(row)
    Path(args.out).write_text(json.dumps({'training_sessions':len(train),'threshold':5,'days':results},indent=2)+'\n')
    for row in results:
        print(row['date'],row['coverage'],row['oracle'],{k:(v['tick_trades'],v['tick_net_pips'],v['sampled_net_pips']) for k,v in row['comparisons'].items()})

if __name__=='__main__':main()
