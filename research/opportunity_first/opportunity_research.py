"""Opportunity-first research, independent of runtime, no live orders.
All times are completed-bar times; fills use recorded bid/ask closes.
March OHLC has no quotes: explicitly model 0.9 pip spread for a sensitivity check.
"""
import csv, glob, os, statistics as st
from collections import defaultdict
from datetime import datetime,timedelta,time
from pathlib import Path
from zoneinfo import ZoneInfo
UK=ZoneInfo('Europe/London')
DEVELOPMENT_DIR=Path(os.environ.get('OPPORTUNITY_DATA', 'data/september'))
HOLDOUT_DIR=Path(os.environ.get('OPPORTUNITY_HOLDOUT', 'data/holdout'))

def read(path):
    rows=[]
    with open(path) as f:
        for r in csv.DictReader(f):
            if 'bid_close' in r:
                step=1 if 'minute_bidask' in str(path) else 5
                t=datetime.fromisoformat(r['timestamp']).astimezone(UK)+timedelta(minutes=step)
                bid,ask=float(r['bid_close']),float(r['ask_close'])
                high=(float(r['bid_high'])+float(r['ask_high']))/2
                low=(float(r['bid_low'])+float(r['ask_low']))/2
            else:
                t=datetime.fromisoformat(r['timestamp']).astimezone(UK)+timedelta(minutes=5)
                bid,ask=float(r['close'])-.45,float(r['close'])+.45
                high,low=float(r['high']),float(r['low'])
            rows.append((t,bid,ask,(bid+ask)/2,high,low))
    if 'minute_bidask' in str(path):
        # For comparable five-minute decision times, retain last close and full-period extremes.
        buckets=defaultdict(list)
        for r in rows:
            t=r[0]; t=t+timedelta(minutes=(-t.minute)%5)
            buckets[t].append(r)
        rows=[(t,rr[-1][1],rr[-1][2],rr[-1][3],max(r[4] for r in rr),min(r[5] for r in rr))
              for t,rr in buckets.items() if len(rr)==5]
    return rows

def session(r):return time(6)<=r[0].time()<=time(20,30)
def payoff(rows,side,i,j):
    a,b=rows[i],rows[j]
    return (b[1]-a[2]) if side==1 else (a[1]-b[2])

def oracle(rows,k=4):
    p=[(0,[])]*len(rows)
    for _ in range(k):
        q=[]; buy=sell=None
        for j,r in enumerate(rows):
            if j:
                i=j-1; a=rows[i]; base=p[i]
                b=(base[0]-a[2],base[1],i); s=(base[0]+a[1],base[1],i)
                if buy is None or b[0]>buy[0]:buy=b
                if sell is None or s[0]>sell[0]:sell=s
            best=q[-1] if q else (0,[])
            if buy:
                for val,side,entry in [(buy[0]+r[1],1,buy),(sell[0]-r[2],-1,sell)]:
                    if val>best[0]:best=(val,entry[1]+[(side,entry[2],j)])
            q.append(best)
        p=q
    return p[-1]

def future_label(rows,i,d,goal=20,risk=8):
    """Diagnostic only: first passage at future executable five-minute closes."""
    for j in range(i+1,min(i+73,len(rows))): # six hours, capped at end of day
        if rows[j][0].date()!=rows[i][0].date() or not session(rows[j]):break
        p=payoff(rows,d,i,j)
        if p>=goal:return 1
        if p<=-risk:return 0
    return 0

def events(rows,i,d):
    """Three transparent candidates. No data from after i."""
    if i<12 or rows[i][0]-rows[i-12][0]!=timedelta(hours=1):return set()
    x=[r[3]*d for r in rows[i-12:i+1]]
    now=x[-1]; prior=x[:-1]
    # A directional push into new territory.
    out=set()
    if now>max(prior[-6:]) and now-prior[-6]>=3:out.add('breakout')
    # Early reversal off a recent extreme, after previous displacement opposite.
    idx=min(range(12),key=lambda k:prior[k])
    if idx>=6 and idx<=10 and prior[0]-prior[idx]>=5 and now-prior[idx]>=3 and x[-2]-prior[idx]<3:
        out.add('rotation')
    if now-prior[-1]>=6:out.add('impulse')
    return out

def diagnostics(files):
    total=defaultdict(lambda:[0,0]); matched=defaultdict(lambda:[0,0])
    sizes=[]
    for f in files:
        rows=read(f); inds=[i for i,r in enumerate(rows) if session(r)]
        if len(inds)<170:continue
        ss=[rows[i] for i in inds]; _,legs=oracle(ss)
        for d,a,b in legs:
            if payoff(ss,d,a,b)<20:continue
            # Labels measure the best historically known movements; not tradable signals.
            a,b=inds[a],inds[b]; chosen=[]
            for i in range(a,min(a+4,b)):
                es=events(rows,i,d)
                if es:chosen.append((i,es))
            for name in ['breakout','rotation','impulse']:
                matched[name][1]+=1
                matched[name][0]+=any(name in es for i,es in chosen)
            matched['union'][1]+=1;matched['union'][0]+=bool(chosen)
            sizes.append((rows[a][0].strftime('%Y-%m-%d %H:%M'),rows[b][0].strftime('%H:%M'),d,round(payoff(rows,d,a,b),1),
                          (chosen[0][0]-a)*5 if chosen else None,','.join(sorted(chosen[0][1])) if chosen else '-'))
        for i in inds[:-1]:
            for d in (1,-1):
                y=future_label(rows,i,d)
                total['all'][0]+=y;total['all'][1]+=1
                for name in events(rows,i,d):total[name][0]+=y;total[name][1]+=1
    return total,matched,sizes

def replay(rows,entry_types,trail=10):
    """First causal hypothesis: entry on a price event; hold a leg until opposing
    excursion is larger than ordinary pullbacks or an adverse impulse. No daily count cap.
    Quotes at bar close; not a live-executable simulation of intra-bar stops.
    """
    pos=None; trades=[]; prior_es=set()
    for i,r in enumerate(rows):
        if not session(r):continue
        # Determine events before decisions, only from observed prices.
        candidates={d:events(rows,i,d)&entry_types for d in (1,-1)}
        keys={(d,e) for d,es in candidates.items() for e in es}
        new=keys-prior_es
        prior_es=keys
        if pos:
            d,start,peak,kind=pos
            best=max(peak,r[3]*d)
            # Exit on invalidation with 10-ish pips retracement, or on a fast counter impulse.
            # No fixed profit target in this exploratory trial.
            if r[0].time()>=time(20,30) or best-r[3]*d>=trail or ('impulse' in events(rows,i,-d) and best-r[3]*d>=6):
                trades.append((start,i,d,payoff(rows,d,start,i),kind));pos=None
            else:pos=(d,start,best,kind)
        if pos is None and r[0].time()<time(20,30):
            dirs={d for d,e in new}
            if len(dirs)==1:
                d=dirs.pop(); kind='+'.join(sorted(e for dd,e in new if dd==d));pos=(d,i,r[3]*d,kind)
    # Partial/short days excluded by caller.
    if pos:
        d,start,peak,kind=pos
        j=max(i for i,r in enumerate(rows) if session(r))
        trades.append((start,j,d,payoff(rows,d,start,j),kind))
    return trades

def run(files,types,trail):
    out=[]
    for f in files:
        rs=read(f);ss=[r for r in rs if session(r)]
        if len(ss)<170:continue
        ts=replay(rs,types,trail);out.append((Path(f).name[:10],len(ts),sum(t[3] for t in ts),oracle(ss)[0]))
    return out

def main():
    fs=sorted(glob.glob(str(DEVELOPMENT_DIR / '*.csv')))
    dev=fs[:5]; check=fs[5:]
    for title,files in [('development',dev),('September comparison',check)]:
        totals,coverage,legs=diagnostics(files)
        print(title, 'candidate success/frequency',dict(totals),'oracle leg detection 0–15 minutes',dict(coverage))
        for l in legs:print('  ',*l)
    for types in [{'breakout'}, {'rotation'}, {'impulse'}, {'breakout','rotation','impulse'}]:
        # Primary exit distance picked near mature-leg median giveback, 10; +/-2/4 sensitivity only.
        for trail in [8,10,12,14]:
            r=run(dev,types,trail)
            print('dev',','.join(sorted(types)),trail,sum(x[1] for x in r),round(sum(x[2] for x in r),1))

def excursion_replay(rows,entry=6,exit_distance=12):
    # Distinct approach: retain a candidate turning point, not a candle pattern.
    # Initial direction comes from displacement from a 06:00 reference; while
    # holding a position, a counter excursion from the best price is evidence
    # to close and watch, not automatically to establish a new trade.
    trades=[];pos=None; hi=lo=None; gate=None; blocked_dir=None
    for i,r in enumerate(rows):
        if not session(r):continue
        p=r[3];t=r[0].time()
        if hi is None:hi=lo=p
        hi=max(hi,p);lo=min(lo,p)
        if pos:
            d,a,peak,kind=pos
            peak=max(peak,d*p)
            if t>=time(20,30) or peak-d*p>=exit_distance or (i>0 and d*(p-rows[i-1][3])<=-6 and peak-d*p>=6):
                trades.append((a,i,d,payoff(rows,d,a,i),kind))
                pos=None;blocked_dir=d;hi=lo=p
                # Stay flat until new independent price evidence.
                continue
            else:pos=(d,a,peak,kind)
        if not pos and t<time(20,30):
            # Require a directional excursion from the most recent extreme.
            # If both qualify, most recent displacement decides.
            d=1 if p-lo>=entry and hi-p<entry else -1 if hi-p>=entry and p-lo<entry else 0
            if d:
                # Re-enter old direction only if price now exceeds recent 30m extreme.
                if d!=blocked_dir or (i>=6 and d*p>max(d*rr[3] for rr in rows[i-6:i])):
                    pos=(d,i,d*p,'excursion');hi=lo=p
    if pos:
        d,a,peak,kind=pos;j=max(i for i,r in enumerate(rows) if session(r))
        trades.append((a,j,d,payoff(rows,d,a,j),kind))
    return trades

def range_filter_replay(rows,entry=6,exit_distance=12):
    """One multi-scale movement hypothesis: an established trend is persistent
    displacement; a fast impulse can interrupt it. Entry only when 30-minute
    displacement is aligned with 60-minute evidence OR a fresh fast reversal.
    Once in position, remain until a material pullback, not a new indicator state.
    """
    trades=[];pos=None; previous=0
    for i,r in enumerate(rows):
        if not session(r) or i<12:continue
        p=r[3];t=r[0].time();x=[rr[3] for rr in rows[i-12:i+1]]
        delta30=p-x[6];delta60=p-x[0];delta5=p-x[-2]
        # Prior-only multi-horizon consistency rather than a vote across indicators.
        d=0
        if delta5>=6:d=1
        elif delta5<=-6:d=-1
        elif delta30>=entry and delta60>=entry:d=1
        elif delta30<=-entry and delta60<=-entry:d=-1
        if pos:
            s,a,peak,kind=pos;peak=max(peak,s*p)
            if t>=time(20,30) or peak-s*p>=exit_distance or (s*delta5<=-6 and peak-s*p>=6):
                trades.append((a,i,s,payoff(rows,s,a,i),kind));pos=None
            else:pos=(s,a,peak,kind)
        if not pos and t<time(20,30) and d and d!=previous:
            pos=(d,i,d*p,'impulse' if abs(delta5)>=6 else 'persistent')
        previous=d
    if pos:
        d,a,peak,kind=pos;j=max(i for i,r in enumerate(rows) if session(r))
        trades.append((a,j,d,payoff(rows,d,a,j),kind))
    return trades

if __name__=='__main__': main()
