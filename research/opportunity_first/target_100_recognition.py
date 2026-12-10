"""Evaluate reverse-engineered watch conditions on selected 100-pip oracle
legs. Candidate precision is target-leg match, not universal profitability.
No live integration. 2024-only recognition configuration selection."""
import argparse,csv,json
from pathlib import Path
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as windows
from movement_engines import load,W,N,entry_ceiling,replay,stats

def candidate(p,kind,threshold,lookback):
    # The 'arm' is a real-time condition calculated at each completed quote.
    # A trigger requires escape from the adverse local extreme; arm must have
    # been observable at that extreme, not inferred from the subsequent move.
    z=windows(p,13,axis=1) # ends at input index 12 onward
    r=np.ptp(z,axis=-1)
    drift=z[...,-1]-z[...,0]
    sig=np.zeros((len(p),N),np.int8)
    masks={}
    for d in (1,-1):
        dist=(z*d)[...,-1]-(z*d).min(axis=-1)
        arm=(d*drift<=-10)&(dist<=5) if kind=='turn' else (r<=15)&(dist<=5)
        # Pad the warmup before first full hour. Independent long/short watches.
        arm=np.pad(arm,((0,0),(12,0)))
        q=p*d
        qwin=windows(q,lookback+1,axis=1)[:,-N:,:]
        awin=windows(arm,lookback+1,axis=1)[:,-N:,:]
        # Only candidate extrema already flagged by the watch condition.
        # At least one earlier armed price is required. Missing prices invalid.
        lows=np.min(np.where(awin[...,:-1],qwin[...,:-1],np.inf),axis=-1)
        progress=qwin[...,-1]-lows
        prev=qwin[...,-2]-lows
        v=(progress>=threshold)&(prev<threshold)&np.isfinite(lows)
        masks[d]=v
    sig[masks[1]&~masks[-1]]=1;sig[masks[-1]&~masks[1]]=-1
    sig[:,-1]=0
    return sig

def measures(p,s,legs):
    signals=int(np.count_nonzero(s));hits=0;match=0;retained=0.;opportunity=0.;targets=0
    # Match both starts and candidate timestamps. 0..15 min within selected leg.
    for i,ls in enumerate(legs):
        covered=np.zeros(N,dtype=np.int8)
        for d,a,b,v in ls:
            targets+=1;opportunity+=v
            covered[a:min(a+4,b)]=d
            inds=np.flatnonzero(s[i,a:b]==d)
            if len(inds):
                k=int(inds[0]);hits+=int(k<=3)
                retained+=max(0.,d*(p[i,b]-p[i,a+k])-.9)
        match+=int(np.count_nonzero((s[i]!=0)&(s[i]==covered)))
    precision=match/signals if signals else 0
    recall=hits/targets if targets else 0
    return dict(signals=signals,matched_signals=match,matched_legs=hits,target_legs=targets,
                precision=precision,recall=recall,f1=2*precision*recall/(precision+recall) if precision+recall else 0,
                retained=retained,opportunity=opportunity)

def unlimited(q,s):
    flat=0.;long=short=-np.inf
    for p,d in zip(q,s):
        flat=max(flat,long+p,short-p)
        if d==1:long=max(long,flat-p-.9)
        elif d==-1:short=max(short,flat+p-.9)
    return flat

def first_passage(p,s):
    n=w=0;end_mfe=[]
    for q,ss in zip(p,s):
        for i in np.flatnonzero(ss):
            n+=1;path=ss[i]*(q[i+1:min(N,i+37)]-q[i])-.9
            end_mfe.append(max(-.9,float(np.max(path))))
            z=np.flatnonzero((path>=20)|(path<=-8))
            if len(z) and path[z[0]]>=20:w+=1
    return dict(count=n,hit20_before_minus8=w,rate=w/n if n else 0,mean_best3h=round(float(np.mean(end_mfe)),2) if n else None)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--archive',required=True);ap.add_argument('--live',required=True);ap.add_argument('--census',required=True);ap.add_argument('--output',required=True);a=ap.parse_args()
    da,x=load(a.archive);db,y=load(a.live);dates=da+db;p=np.concatenate([x,y]);q=p[:,W:]
    by={str(d):[] for d in dates}
    for r in csv.DictReader(open(Path(a.census)/'target100_legs.csv')):
        by[r['date']].append((int(r['direction']),int(r['start_bar']),int(r['end_bar']),float(r['pips'])))
    alllegs=[by[str(d)] for d in dates]
    groups={'2024':np.array([d.year==2024 for d in dates]),'2025':np.array([d.year==2025 for d in dates]),'2026':np.array([d.year==2026 for d in dates])}
    dev=groups['2024'];chosen={};signal={};out={}
    for kind in ('turn','compression'):
        options=[]
        for th in (1,2,3,5):
            for lookback in (3,6):
                s=candidate(p,kind,th,lookback)
                m=measures(q[dev],s[dev],[l for l,b in zip(alllegs,dev) if b])
                options.append((m['f1'],th,lookback,m))
        _,th,lookback,_=max(options,key=lambda t:t[0])
        chosen[kind]=[th,lookback];signal[kind]=candidate(p,kind,th,lookback)
        out[kind]={'dev_grid':[{**m,'threshold':t,'lookback':l} for _,t,l,m in options]}
    signal['union']=np.where(signal['turn']!=0,signal['turn'],signal['compression'])
    out['selected']=chosen
    for kind,s in signal.items():
        out.setdefault(kind,{})
        for name,m in groups.items():
            ls=[l for l,b in zip(alllegs,m) if b]
            z=measures(q[m],s[m],ls)
            z['first_passage']=first_passage(q[m],s[m])
            unlim=[unlimited(x,v) for x,v in zip(q[m],s[m])]
            same=[entry_ceiling(x,v,k=len(l)) for x,v,l in zip(q[m],s[m],ls)]
            z['oracle_no_cap']={'avg':round(float(np.mean(unlim)),2),'days100':int(sum(v>=100 for v in unlim))}
            z['oracle_same_trade_count']={'avg':round(float(np.mean(same)),2),'days100':int(sum(v>=100 for v in same))}
            # Causal exit benchmarks fixed here, not tuned to comparison results.
            z['replay_trail8']=stats(*replay(q[m],s[m],8,8,36))
            z['replay_trail16']=stats(*replay(q[m],s[m],16,16,72))
            out[kind][name]=z
            print(kind,name,json.dumps(z),flush=True)
    print('selected',chosen)
    Path(a.output).write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':main()
