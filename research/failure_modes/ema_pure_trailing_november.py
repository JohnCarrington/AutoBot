"""Short EMA B management/entry experiments; no production changes or external gates.
Control: original native B plus 15-pip trail; separate hypotheses:
  early = native touch/cancel/expiry, strict recross of touch EMA8 instead of five-bar trigger;
  structure = ratchet behind each actual qualified pullback's executable-side extreme;
  pyramid = shared directional 15-pip stop; add only to positive campaign (also all-add comparison).
No news/hours/TP/position ceiling; marks, not forced Friday closures.
"""
import csv,gzip,json,os
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from bisect import bisect_right
from pathlib import Path
from collections import defaultdict
import numpy as np
from config.settings_loader import load_settings
from financial.seven.market import Settings,Switches,_Hours
from prices.store import CandleStore
from prices.indicators import ema
from strategies.ema_pullback.strategy import EmaPullback,HourlyTrendReader
from research.stop_and_reverse import sar
U=timezone.utc
weeks=[datetime.fromisoformat(x).replace(tzinfo=U) for x in os.getenv('TEST_WEEKS','2025-11-17,2025-11-24').split(',')]
warm=datetime(2025,10,26,tzinfo=U);end=max(weeks)+timedelta(days=5)
# The archived clock correction for this winter interval was previously verified.
raw=Path(os.getenv('FAILURE_RAW_TICKS','..'));z=[]
for p in sorted(raw.glob('GBPUSD_2025-*.csv.gz')):
 with gzip.open(p,'rt') as f:
  for r in csv.DictReader(f):
   t=datetime.fromisoformat(r['timestamp']).replace(tzinfo=U)+timedelta(hours=5)
   if not warm<=t<end:continue
   b,a=round(float(r['bid'])*10000,5),round(float(r['ask'])*10000,5)
   if b<=a:z.append((t.timestamp(),b,a))
z=np.array(z);T,B,A=z.T
assert (np.diff(T)>=0).all()
s0=load_settings(Path('local_settings.toml'),switches_from=Path('deploy/rebuild_v115.env.example')).for_pair('GBPUSD')
s=Settings(s0,_Hours(s0.market_hours),{'switches':Switches(s0.switches,{'ema_pullback_recheck_at_open':True})})
st=CandleStore(Path('long_candles/GBPUSD'),10000)
hs=st.read_range('1h',warm,end);ends=[h.end for h in hs]
m=sar.Market(T,B,A)
ae,*_=m.bars(300); av=m.atr(300,14)
stamp=lambda i:datetime.fromtimestamp(T[i],U).isoformat(timespec='milliseconds')
def entry(i,d):return A[i] if d==1 else B[i]
def price(d):return B if d==1 else A
def first(mask):
 ii=np.flatnonzero(mask);return int(ii[0]) if len(ii) else None
def extract(start):
 finish=start+timedelta(days=5);lo,hi=np.searchsorted(T,[start.timestamp(),finish.timestamp()])
 cs=st.read_range('5m',start-timedelta(weeks=3),finish)
 f=ema(cs,s.chart.price,s.ema_pullback.fast_ema_periods);sl=ema(cs,s.chart.price,s.ema_pullback.slow_ema_periods)
 engines={k:EmaPullback(s,None) for k in ('B',)}
 for e in engines.values():e.live=True
 found={k:[] for k in engines};track={k:{} for k in engines};kh=-1
 for c in cs:
  if c.start>=start-timedelta(hours=2):
   k=bisect_right(ends,c.start)
   if k!=kh:
    hr=HourlyTrendReader(s,hs[max(0,k-s.ema_pullback.hourly_history_candles):k])
    for e in engines.values():e.hourly=hr
    kh=k
   i,j=np.searchsorted(T,[c.start.timestamp(),c.end.timestamp()])
   for q in range(i,j):
    t=datetime.fromtimestamp(T[q],U);bid=D(str(B[q]))
    for name,e in engines.items():
     tr=track[name];before=list(e.setups)
     for x in before:
      d=1 if x.direction=='buy' else -1
      old=tr[id(x)]
      tr[id(x)]=(old[0], min(old[1],d*price(d)[q]))
     candidates=e.on_live_tick(t,bid,s.tick_strategies.max_gap_seconds)
     for x in candidates:
      if q<lo or q+1>=hi:continue
      armed=x.context['intrabar']['armed_utc']
      match=next(y for y in before if y.direction==x.direction and y.entry==x.entry_price and y.armed_at.strftime('%Y-%m-%dT%H:%M:%SZ')==armed)
      d=1 if x.direction=='buy' else -1
      found[name].append(dict(q=q,i=q+1,d=d,protection=tr[id(match)][1],armed=stamp(tr[id(match)][0])))
     for x in e.setups:
      if id(x) not in tr:
       d=1 if x.direction=='buy' else -1
       tr[id(x)]=(q,d*price(d)[q])
       if name=='early':
        # Strict recross of the exact last-completed EMA8 value at touch;
        # no fitted buffer or added directional rule.
        x.entry=e.prev_fast.next_plus() if d==1 else e.prev_fast.next_minus()
     living={id(x) for x in e.setups}
     for ident in list(tr):
      if ident not in living:del tr[ident]
  for e in engines.values():e.on_candle(c,f.get(c.start),sl.get(c.start))
  for name,e in engines.items():
   living={id(x) for x in e.setups}
   for ident in list(track[name]):
    if ident not in living:del track[name][ident]
 return found,lo,hi-1
def rec(x,j,status,campaign=None):
 i,d=x['i'],x['d'];p=d*(price(d)[j]-entry(i,d))
 return dict(opened=stamp(i),closed_or_marked=stamp(j),side='BUY' if d==1 else 'SELL',pips=round(float(p),3),status=status,campaign=campaign,armed=x['armed'])
def independent(ss,last,kind,distance=15):
 out=[]
 for x in ss:
  i,d=x['i'],x['d'];y=d*price(d)[i:last+1];ent=d*entry(i,d)
  if kind=='fixed' or kind=='atr':
   dist=distance if kind=='fixed' else av[np.searchsorted(ae,T[i:last+1],side='right')-1]*distance
   stop=np.maximum.accumulate(np.maximum.accumulate(np.maximum(y,ent))-dist)
  elif kind=='pullback':
   stop=np.full(len(y),x['protection'])
   for other in ss:
    if other['d']==d and other['i']>=i:
     k=other['i']-i
     stop[k]=max(stop[k],other['protection'])
   stop=np.maximum.accumulate(stop)
  k=first(y<=stop+1e-8)
  out.append(rec(x,i+k if k is not None else last,'STOP' if k is not None else 'OPEN'))
 return out
def pyramid(ss,last,positive):
 out=[];skipped=0;campaigns=0;adds=0
 for d in (1,-1):
  live=[];peak=None;at=None;number=None;px=price(d)
  def advance(j):
   nonlocal live,peak,at
   if not live:return
   y=d*px[at:j+1];running=np.maximum.accumulate(np.maximum(y,peak))
   k=first(y<=running-15+1e-8)
   if k is not None:
    out.extend(rec(x,at+k,'STOP',number) for x in live);live=[];peak=None
   elif len(y):peak=float(running[-1])
   at=j+1
  for x in (x for x in ss if x['d']==d):
   i=x['i']
   if live and i>=at:advance(i)
   if not live:
    campaigns+=1;number=campaigns;live=[x];peak=d*entry(i,d);at=i
   else:
    # Multiple armed setups hitting same tick are not successive additions.
    if i==live[-1]['i'] or (positive and sum(d*(px[i]-entry(v['i'],d)) for v in live)<=0):
     skipped+=1;continue
    live.append(x);adds+=1
  if live and last>=at:advance(last)
  if live:out.extend(rec(x,last,'OPEN',number) for x in live)
 return out,dict(skipped=skipped,campaigns=campaigns,adds=adds)
def metrics(out,extra=None):
 out.sort(key=lambda x:x['opened'])
 c=[x['pips'] for x in out if x['status']!='OPEN'];o=[x['pips'] for x in out if x['status']=='OPEN']
 ev=defaultdict(int)
 for x in out:ev[x['opened']]+=1;ev[x['closed_or_marked']]-=1
 n=peak=0
 for k,q in sorted(ev.items()):n+=q;peak=max(n,peak)
 return dict(entries=len(out),closed=len(c),wins=sum(x>0 for x in c),losses=sum(x<0 for x in c),open=len(o),realised=round(sum(c),2),unrealised=round(sum(o),2),total=round(sum(c)+sum(o),2),peak=peak,trades=out,**(extra or {}))

# Distances locked from December replay before running these dates.
result={}
allrows={15:[],25:[]}
for start in weeks:
 found,lo,last=extract(start)
 key=start.strftime('%Y-%m-%d')
 print(key,'native B',len(found['B']),'ticks',last-lo+1,flush=True)
 result[key]={}
 for dist in (15,25):
  rows=independent(found['B'],len(T)-1,'fixed',dist)
  allrows[dist].extend(rows)
  result[key][str(dist)]=metrics(rows)
  print(key,dist,{k:v for k,v in result[key][str(dist)].items() if k!='trades'},flush=True)
result['combined']={str(dist):metrics(rows) for dist,rows in allrows.items()}
Path('research/failure_modes/ema_pure_trailing_november.json').write_text(json.dumps(result,indent=2))
for dist in (15,25):
 v=result['combined'][str(dist)];seen=set();u=[]
 for x in v['trades']:
  k=(x['opened'],x['side'])
  if k not in seen:seen.add(k);u.append(x)
 print('combined',dist,{k:v for k,v in v.items() if k!='trades'},'distinct total',round(sum(x['pips'] for x in u),1),flush=True)
