"""Opportunity-first three movement engines, offline completed 5m quotes only.
Select parameters on 2024; compare 2025 and 2026 without reselection.
No existing trading modules or broker access.
"""
import argparse,csv,json
from datetime import datetime,timedelta,time
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as windows
from broad_research import oracle

UK=ZoneInfo('Europe/London')
N=175
W=24
def load(folder):
    days={}
    for f in sorted(Path(folder).glob('*.csv')):
        for r in csv.DictReader(f.open()):
            t=(datetime.fromisoformat(r['timestamp'])+timedelta(minutes=5)).astimezone(UK)
            if time(4)<=t.time()<=time(20,30):
                days.setdefault(t.date(),[]).append((t,float(r['close'])))
    dates=[]; prices=[]
    for d,rs in sorted(days.items()):
        if d.weekday()>=5:continue
        lookup={}
        for t,p in rs:
            if t in lookup:raise ValueError(f'duplicate {t}')
            lookup[t]=p
        start=datetime.combine(d,time(6),UK)
        p=np.array([lookup.get(start+timedelta(minutes=5*i),np.nan) for i in range(-W,N)])
        if not np.isfinite(p[W:]).all():continue
        dates.append(d);prices.append(p)
    return dates,np.asarray(prices)

def movement_signals(p,kind,level):
    """One directional signal at onset (not every bar within a condition)."""
    x=p[:,W:]; sign=np.zeros(x.shape,dtype=np.int8)
    def trail(n):return windows(p,n+1,axis=1)[:,-N:,:]
    def diff(n):return x-trail(n)[...,0]
    def on(v):return v & ~np.pad(v[:,:-1],((0,0),(1,0)))
    for d in (1,-1):
        if kind=='grind':
            # Sustained 60m movement, no dominating single shock, and
            # continued progress through the previous 15m price extreme.
            z=trail(12)*d; changes=np.diff(z,axis=-1)
            delta=d*diff(12); effort=np.abs(changes).sum(axis=-1)
            v=(delta>=level)&(delta>=.45*effort)&(changes.max(axis=-1)<=.65*delta)&(z[...,-1]>z[...,-4:-1].max(axis=-1))
        elif kind=='fast':
            # 5m displacement compared with prior hour median absolute 5m change.
            z=trail(13); prior=np.abs(np.diff(z[...,:-1],axis=-1))
            v=(d*diff(1)>=level)&(d*diff(1)>=2.5*np.median(prior,axis=-1))
        elif kind=='reversal':
            # Detect a recent directional excursion into an extreme and
            # subsequent retreat (known as of this close).
            z=trail(24)*d
            q=-z
            extreme=q[...,-7:-1].max(axis=-1)
            base=q[...,:-7].min(axis=-1)
            v=(extreme-base>=level)&(extreme-q[...,-1]>=5)&(d*diff(1)>0)&(extreme>=q[...,:-7].max(axis=-1))&(q[...,-1]>base)
        else:raise ValueError(kind)
        sign[on(v)]=d
    sign[:,-1]=0
    return sign

def replay(p,s,trail,stop,timeout,cost=.9,delay=0):
    """One position, no same-close re-entry; next-close latency optional.
    Stops are close-based, not actual broker stop-loss fills."""
    alltr=[]; days=[]
    for xs,ss in zip(p,s):
        trades=[];pos=0; a=0;peak=0; advance=0
        for i,price in enumerate(xs):
            sig=int(ss[i-delay]) if i>=delay else 0
            if pos:
                move=pos*(price-xs[a]);peak=max(peak,move)
                if i==len(xs)-1 or move<=-stop or peak-move>=trail or i-a>=timeout:
                    trades.append((a,i,pos,move-cost,peak-cost))
                    pos=0
                continue
            if i<len(xs)-1 and sig:
                pos=sig;a=i;peak=0
        alltr.append(trades);days.append(sum(t[3] for t in trades))
    return np.asarray(days),alltr

def entry_ceiling(p,s,k=4,cost=.9):
    """Still hindsight: may skip any candidate and choose any later exit.
    Constrains oracle entries to candidate timestamps/directions."""
    prev=np.zeros(len(p))
    for _ in range(k):
        cur=np.zeros(len(p));buy=sell=-np.inf
        for j in range(1,len(p)):
            i=j-1
            if s[i]==1:buy=max(buy,prev[i]-p[i]-cost)
            if s[i]==-1:sell=max(sell,prev[i]+p[i]-cost)
            cur[j]=max(cur[j-1],buy+p[j],sell-p[j])
        prev=cur
    return prev[-1]

def stats(days,tr):
    t=[x for ts in tr for x in ts]
    return dict(days=len(days),trades=len(t),net=round(float(sum(days)),1),
                average=round(float(np.mean(days)),2),win_days=int(sum(days>0)),
                win_trades=int(sum(x[3]>0 for x in t)),days100=int(sum(days>=100)),
                days199=int(sum(days>=199)),median=round(float(np.median(days)),2),
                mean_mfe=round(float(np.mean([x[4] for x in t])),2) if t else None)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--archive',required=True);ap.add_argument('--live',required=True)
    ap.add_argument('--output',required=True);args=ap.parse_args()
    da,a=load(args.archive);db,b=load(args.live)
    dates=da+db;p=np.concatenate([a,b]);x=p[:,W:]
    # 2026 months used previously for other experiments remain a separate comparator.
    groups={'dev2024':np.array([d.year==2024 for d in dates]),
            'comparison2025':np.array([d.year==2025 for d in dates]),
            'new2026':np.array([d.year==2026 and d.month not in (3,7,9) for d in dates]),
            'prior2026months':np.array([d.year==2026 and d.month in (3,7,9) for d in dates])}
    grid={'grind':((8,12,16),(12,18,24),(72,144)),
          'fast':((6,10,14),(6,10,14),(12,36)),
          'reversal':((15,25,35),(8,14,20),(36,72))}
    selected={};results={}; signals={}; trade_rows=[]
    dev=groups['dev2024']
    print('groups',{k:int(sum(m)) for k,m in groups.items()},flush=True)
    for kind,(levels,trails,times) in grid.items():
        options=[]
        for level in levels:
            s=movement_signals(p,kind,level)
            for tr in trails:
                for timeout in times:
                    # one fixed stop proportional to trail, chosen together with trail
                    days,ts=replay(x[dev],s[dev],tr,tr,timeout)
                    options.append((float(sum(days)),level,tr,timeout))
        best=max(options);_,level,tr,timeout=best
        selected[kind]=[level,tr,timeout]
        s=movement_signals(p,kind,level);signals[kind]=s
        result={}
        for name,m in groups.items():
            days,ts=replay(x[m],s[m],tr,tr,timeout)
            result[name]=stats(days,ts)
            result[name]['signals']=int(np.count_nonzero(s[m]))
            result[name]['entry_oracle4_avg']=round(float(np.mean([entry_ceiling(q,z) for q,z in zip(x[m],s[m])])),2)
            result[name]['delay5_avg']=stats(*replay(x[m],s[m],tr,tr,timeout,delay=1))['average']
            result[name]['cost2_avg']=stats(*replay(x[m],s[m],tr,tr,timeout,cost=2))['average']
            for date,tt in zip(np.array(dates)[m],ts):
                trade_rows.extend(dict(date=str(date),kind=kind,entry=a,exit=b,direction=d,net=round(v,4),mfe=round(f,4)) for a,b,d,v,f in tt)
        results[kind]=result
        print(kind,selected[kind],result,flush=True)
    # Combine with one shared position. Priority fast > reversal > grind
    # registered here, not selected on comparison results.
    comb={}
    for name,m in groups.items():
        trades=[];ds=[]
        for xs,sg,sf,sr in zip(x[m],signals['grind'][m],signals['fast'][m],signals['reversal'][m]):
            pos=0;tt=[]
            for i,v in enumerate(xs):
                if pos:
                    move=pos*(v-xs[a]);peak=max(peak,move)
                    if i==len(xs)-1 or move<=-tr or peak-move>=tr or i-a>=timeout:
                        tt.append((a,i,pos,move-.9,peak-.9));pos=0
                    continue
                if i==len(xs)-1:continue
                for kind,sig in [('fast',sf[i]),('reversal',sr[i]),('grind',sg[i])]:
                    if sig:
                        _,tr,timeout=selected[kind];pos=int(sig);a=i;peak=0;break
            trades.append(tt);ds.append(sum(t[3] for t in tt))
        comb[name]=stats(np.array(ds),trades)
        ss=np.where(signals['fast'][m]!=0,signals['fast'][m],np.where(signals['reversal'][m]!=0,signals['reversal'][m],signals['grind'][m]))
        comb[name]['entry_oracle4_avg']=round(float(np.mean([entry_ceiling(q,z) for q,z in zip(x[m],ss)])),2)
        comb[name]['unrestricted_oracle4_avg']=round(float(np.mean([oracle(q,4)[0] for q in x[m]])),2)
    print('combined',comb,flush=True)
    out={'selected':selected,'results':results,'combined':comb,'group_dates':{k:[str(d) for d,v in zip(dates,m) if v] for k,m in groups.items()}}
    Path(args.output).write_text(json.dumps(out,indent=2)+'\n')
    with open(Path(args.output).with_suffix('.trades.csv'),'w') as f:
        w=csv.DictWriter(f,fieldnames=list(trade_rows[0]),lineterminator="\n");w.writeheader();w.writerows(trade_rows)
if __name__=='__main__':main()
