"""Every complete session: minimum number of hindsight trades needed for 100
net pips. These trades are labels for reverse engineering, NOT a strategy."""
import argparse,csv,json
from pathlib import Path
import numpy as np
from movement_engines import load,W

COST=.9
TARGET=100
def census(p,target=TARGET):
    # Unlimited number of nonoverlapping positions, bid-side price + fixed cost.
    flat=0.;long=short=-np.inf
    for q in p:
        flat=max(flat,long+q,short-q)
        long=max(long,flat-q-COST);short=max(short,flat+q-COST)
    unlimited=flat
    # Incremental DP; don't impose a limit on number of positions.
    prev=[(0.,[])]*len(p)
    if unlimited+1e-8<target:target=unlimited
    for k in range(1,len(p)):
        cur=[];buy=sell=None
        for j,q in enumerate(p):
            best=cur[-1] if cur else (0.,[])
            if j:
                i=j-1;v,ls=prev[i]
                b=(v-p[i]-COST,ls,i);s=(v+p[i]-COST,ls,i)
                if buy is None or b[0]>buy[0]:buy=b
                if sell is None or s[0]>sell[0]:sell=s
                for value,d,a in [(buy[0]+q,1,buy),(sell[0]-q,-1,sell)]:
                    if value>best[0]:best=(value,a[1]+[(d,a[2],j)])
            cur.append(best)
        prev=cur
        if prev[-1][0]+1e-8>=target:break
    val,legs=prev[-1]
    return unlimited,val,legs

def observation(p,d,a):
    i=W+a;q=p[i];z=p[i-24:i+1]*d;now=q*d
    # Use prior-only information at the start close, including available
    # pre-session history, not future legs or end-of-day extrema.
    f={}
    for k in (3,6,12,24):
        zz=z[-k-1:]
        f[f'change_{k*5}']=float(now-zz[0])
        f[f'from_favourable_extreme_{k*5}']=float(zz.max()-now)
        f[f'from_adverse_extreme_{k*5}']=float(now-zz.min())
        f[f'range_{k*5}']=float(zz.max()-zz.min())
    return f

def classify(f):
    # Separate path shape at entry; 'unknown' when lookback missing.
    drift=f['change_60'];dist=f['from_adverse_extreme_60']
    if not np.isfinite(drift) or not np.isfinite(dist):return 'unknown'
    if drift<=-10 and dist<=5:return 'turn after opposing drive'
    if drift>=5:return 'continuation after earlier progress'
    if f['range_60']<=15:return 'escape from compression'
    if drift<=-10:return 'turn after retracement'
    return 'rotation / mixed context'

def run(archive,live):
    da,a=load(archive);db,b=load(live)
    dates=da+db;prices=np.concatenate([a,b])
    dd=[];ll=[]
    for day,p in zip(dates,prices):
        x=p[W:];unlimited,amount,legs=census(x)
        dd.append(dict(date=str(day),unlimited=round(unlimited,4),selected=round(amount,4),
                       target_possible=bool(unlimited>=100-1e-8),positions=len(legs)))
        for d,a,b in legs:
            z=x[a:b+1]*d
            f=observation(p,d,a)
            gain=z[-1]-z[0]-COST
            row=dict(date=str(day),direction=d,start_bar=a,end_bar=b,pips=round(gain,4),
                     minutes=(b-a)*5,first5=float(z[min(1,len(z)-1)]-z[0]),
                     first15=float(z[min(3,len(z)-1)]-z[0]),
                     drawdown=float(np.max(np.maximum.accumulate(z)-z)),
                     category=classify(f),**f)
            for delay in (1,3,6):
                row[f'retain_delay{delay*5}']=max(0.,float(z[-1]-z[delay]-COST)) if len(z)>delay+1 else 0.
            for threshold in (2,5,10):
                hit=np.flatnonzero(z[:-1]-z[0]>=threshold)
                row[f'retain_confirm{threshold}']=max(0.,float(z[-1]-z[hit[0]]-COST)) if len(hit) else 0.
            ll.append(row)
    return dd,ll

def summ(dd,ll):
    possible=[d for d in dd if d['target_possible']]
    dates={d['date'] for d in possible}
    legs=[l for l in ll if l['date'] in dates]
    pips=sum(l['pips'] for l in legs)
    by={}
    for cat in sorted(set(l['category'] for l in legs)):
        rows=[l for l in legs if l['category']==cat]
        share=sum(l['pips'] for l in rows)
        by[cat]=dict(legs=len(rows),pips=round(share,1),share=round(share/pips*100,1),
                     median_duration=round(float(np.median([l['minutes'] for l in rows])),1),
                     fast=sum(l['first15']>=10 for l in rows),
                     retracement8=sum(l['drawdown']>=8 for l in rows),
                     slow_start=sum(l['first5']<3 for l in rows))
    return dict(days=len(dd),possible=len(possible),impossible=len(dd)-len(possible),
                selected_avg=round(float(np.mean([d['selected'] for d in possible])),2),unlimited_avg=round(float(np.mean([d['unlimited'] for d in dd])),2),
                min_positions={k:sum(d['positions']==k for d in possible) for k in range(1,max(d['positions'] for d in possible)+1)},
                legs=len(legs),pips=round(pips,1),categories=by,
                days_retain_at_least100={k:sum(sum(l[k] for l in legs if l['date']==d['date'])>=100-1e-8 for d in possible) for k in ['retain_delay5','retain_delay15','retain_delay30','retain_confirm2','retain_confirm5','retain_confirm10']},
                retention={k:round(sum(l[k] for l in legs)/pips*100,1) for k in ['retain_delay5','retain_delay15','retain_delay30','retain_confirm2','retain_confirm5','retain_confirm10']},
                impossible_dates=[d for d in dd if not d['target_possible']])
def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',required=True);p.add_argument('--live',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    dd,ll=run(a.archive,a.live)
    out={name:summ([d for d in dd if name=='all' or d['date'].startswith(name)],[l for l in ll if name=='all' or l['date'].startswith(name)]) for name in ['all','2024','2025','2026']}
    print(json.dumps(out,indent=2))
    dst=Path(a.output);dst.mkdir(exist_ok=True,parents=True)
    (dst/'target100_summary.json').write_text(json.dumps(out,indent=2)+'\n')
    for filename,data in [('target100_daily.csv',dd),('target100_legs.csv',ll)]:
        with open(dst/filename,'w') as f:
            w=csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n');w.writeheader();w.writerows(data)
if __name__=='__main__':main()
