"""Hindsight ceiling under close-observed pullback constraints.
Not a strategy or actual stop-fill simulation. A position is disallowed
if its close-to-close maximum adverse swing exceeds the tolerance.
"""
import argparse,json
from pathlib import Path
import numpy as np
from movement_engines import load,W,movement_signals
from broad_research import oracle

def payoff_matrices(p):
    n=len(p);idx=np.arange(n);valid=idx[:,None]<idx
    mats=[]
    for d in (1,-1):
        q=p*d;gain=q[None,:]-q[:,None]-.9
        dd=np.zeros((n,n))
        for a in range(n):
            z=q[a:];dd[a,a:]=np.maximum.accumulate(np.maximum.accumulate(z)-z)
        mats.append((gain,dd))
    return valid,mats

def constrained(valid,mats,threshold,k=4,kind='trail',signals=None):
    gains=[]
    for direction,(gain,dd) in zip((1,-1),mats):
        if kind=='trail':allowed=dd<=threshold
        else:
            # Initial-stop violation, even if price later recovers.
            move=gain+.9
            observed=np.where(valid,move,np.inf)
            allowed=np.minimum.accumulate(observed,axis=1)>=-threshold
        if signals is not None:allowed=allowed&(signals[:,None]==direction)
        gains.append(np.where(valid&allowed,gain,-np.inf))
    g=np.maximum(*gains)
    prev=np.zeros(len(valid))
    for _ in range(k):
        best=np.max(prev[:,None]+g,axis=0)
        prev=np.maximum.accumulate(np.maximum(best,0))
    return prev[-1]

def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',required=True);p.add_argument('--live',required=True);p.add_argument('--output',required=True);p.add_argument('--selected',required=True);a=p.parse_args()
    da,x=load(a.archive);db,y=load(a.live);dates=da+db;prices=np.concatenate([x,y]);xs=prices[:,W:]
    selected=json.loads(Path(a.selected).read_text())['selected']
    s={k:movement_signals(prices,k,v[0]) for k,v in selected.items()}
    ss=np.where(s['fast']!=0,s['fast'],np.where(s['reversal']!=0,s['reversal'],s['grind']))
    out={}
    for name,filter in [('2024',lambda d:d.year==2024),('2025',lambda d:d.year==2025),('new2026',lambda d:d.year==2026 and d.month not in (3,7,9))]:
        vals={}
        for d,q,sig in zip(dates,xs,ss):
            if not filter(d):continue
            valid,mats=payoff_matrices(q)
            for kind in ('trail','initial'):
                for t in (4,8,12,16,24):
                    vals.setdefault(f'{kind}_{t}',[]).append(constrained(valid,mats,t,kind=kind))
                    vals.setdefault(f'entry_signal_{kind}_{t}',[]).append(constrained(valid,mats,t,kind=kind,signals=sig))
            vals.setdefault('unrestricted',[]).append(oracle(q,4)[0])
        out[name]={k:dict(mean=round(float(np.mean(v)),2),days100=int(sum(x>=100 for x in v)),days199=int(sum(x>=199 for x in v))) for k,v in vals.items()}
        print(name,out[name],flush=True)
    Path(a.output).write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':main()
