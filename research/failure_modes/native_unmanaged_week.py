"""Owner-requested diagnostic: native entry signals only, no trade management.
EMA/SG every trigger stays OPEN; last quote is mark, never an order. ATR/swing
only their own reversals (not TP, SL, news, hours, external gates or end-day).
One fixed historical week, preceding genuine quotes/candles for warm-up.
"""
from pathlib import Path
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from bisect import bisect_right
import os,csv,gzip,json
import numpy as np
from config.settings_loader import load_settings
from financial.seven.market import Settings,Switches,_Hours
from prices.store import CandleStore
from prices.indicators import ema
from strategies.ema_pullback.strategy import EmaPullback,HourlyTrendReader
from strategies.slow_grind.strategy import SlowGrind
from market_structure.channel import H1Channel
os.environ['SAR_WORK']=str(Path.cwd()/'research/stop_and_reverse')
from research.stop_and_reverse import sar
U=timezone.utc
start=datetime.fromisoformat(os.environ.get('TEST_WEEK','2025-12-15')).replace(tzinfo=U);end=start+timedelta(days=5)
warm=datetime(2025,10,26,tzinfo=U)
raw=Path(os.environ.get('FAILURE_RAW_TICKS','..'))
ticks=[]
for p in sorted(raw.glob('GBPUSD_2025-*.csv.gz')):
 with gzip.open(p,'rt') as f:
  for r in csv.DictReader(f):
   t=datetime.fromisoformat(r['timestamp']).replace(tzinfo=U)+timedelta(hours=5)
   if not warm<=t<end:continue
   b,a=round(float(r['bid'])*10000,5),round(float(r['ask'])*10000,5)
   if b<=a:ticks.append((t.timestamp(),b,a))
z=np.array(ticks);del ticks
assert (np.diff(z[:,0])>=0).all()
T,B,A=z.T
lo,hi=np.searchsorted(T,[start.timestamp(),end.timestamp()])
last=hi-1
print('quotes',len(z),'week',hi-lo,'last',datetime.fromtimestamp(T[last],U),flush=True)
s0=load_settings(Path('local_settings.toml'),switches_from=Path('deploy/rebuild_v115.env.example')).for_pair('GBPUSD')
# Native hourly recheck switch implements owner's explicit confirmed trend at actual entry.
s=Settings(s0,_Hours(s0.market_hours),{'switches':Switches(s0.switches,{'ema_pullback_recheck_at_open':True})})
st=CandleStore(Path('long_candles/GBPUSD'),10000)
cs=st.read_range('5m',start-timedelta(weeks=3),end)
hs=st.read_range('1h',warm,end)
ends=[c.end for c in hs]
fast=ema(cs,s.chart.price,s.ema_pullback.fast_ema_periods)
slow=ema(cs,s.chart.price,s.ema_pullback.slow_ema_periods)
grind=ema(cs,s.chart.price,s.slow_grind.ema_periods)
pb=EmaPullback(s,None);pb.live=True
sg=SlowGrind(s)
signals={'EMA Pullback B':[],'Slow Grind':[]}
# Warm candle-only state without arming artificial intrabar entries; actual
# ticks from Sunday session open (before start) warm the setup state too.
anchor=start-timedelta(hours=2)
kh=-1
for c in cs:
 if c.start>=anchor:
  k=bisect_right(ends,c.start)
  if k!=kh:
   pb.hourly=HourlyTrendReader(s,hs[max(0,k-s.ema_pullback.hourly_history_candles):k]);kh=k
  i,j=np.searchsorted(T,[c.start.timestamp(),c.end.timestamp()])
  # Native exporter: frozen completed-candle pause, first actual strict break.
  for w in sg.watch.values():
   if w.ref is None or len(w.row)<sg.need:continue
   sell=w.direction=='sell'
   edge=min(sg._l(x) for x in w.row) if sell else max(sg._h(x) for x in w.row)
   matches=np.flatnonzero(B[i:j]<float(edge) if sell else B[i:j]>float(edge))
   if len(matches):
    q=i+int(matches[0])
    if q>=lo:signals['Slow Grind'].append((q,-1 if sell else 1,str(edge)))
  for q in range(i,j):
   t=datetime.fromtimestamp(T[q],U)
   for x in pb.on_live_tick(t,D(str(B[q])),s.tick_strategies.max_gap_seconds):
    if q>=lo:signals['EMA Pullback B'].append((q,1 if x.direction=='buy' else -1,str(x.entry_price)))
 pb.on_candle(c,fast.get(c.start),slow.get(c.start))
 sg.on_candle(c,grind.get(c.start))
print('native signals', {k:len(v) for k,v in signals.items()},flush=True)
def stamp(i):return datetime.fromtimestamp(T[i],U).isoformat(timespec='milliseconds')
def mark(i,j,d):
 e=A[i] if d>0 else B[i];p=B[i:j+1] if d>0 else A[i:j+1];w=d*(p-e)
 return {'opened':stamp(i),'marked_or_closed':stamp(j),'side':'BUY' if d>0 else 'SELL','entry':round(float(e),3),'mark_or_exit':round(float(p[-1]),3),'pips':round(float(w[-1]),2),'mfe':round(float(w.max()),2),'mae':round(float(w.min()),2)}
result={}
for name,ss in signals.items():
 out=[]
 for q,d,trigger in ss:
  if q+1>last:continue
  v=mark(q+1,last,d);v.update(signal=stamp(q),trigger=trigger,status='OPEN')
  out.append(v)
 result[name]={'positions':out,'realised':0.0,'unrealised':round(sum(v['pips'] for v in out),2),'open_count':len(out)}
# Original ATR signal generator and original continuous hold mode, using
# the actual test-window quote boundaries (no calendar closing action).
m=sar.Market(T,B,A)
sig=sar.signals(sar.lib(),m,sar.SPECS['ATR trail 1h x8'])
tr=sar.trades(m,sig,[('window',int(lo),int(last))],mode='hold')
out=[]
for k,(i,j,d,*_) in enumerate(tr):
 v=mark(i,j,d);v['status']='OPEN' if k==len(tr)-1 else 'REVERSED';out.append(v)
result['ATR trail 1h x8']={'positions':out,'realised':round(sum(v['pips'] for v in out if v['status']=='REVERSED'),2),'unrealised':round(sum(v['pips'] for v in out if v['status']=='OPEN'),2),'open_count':sum(v['status']=='OPEN' for v in out)}
# Original H1Channel directions, no additional cross-currency or timing rule.
ch=H1Channel(D(1));sw=[];prev=None
for h in hs:
 ch.close(h.end,h.sell_high,h.sell_low,h.sell_close)
 d={'up':1,'down':-1,None:0}[ch.direction]
 if d!=prev:sw.append((h.end.timestamp(),d));prev=d
# Same next-quote semantics as original follower; a prevailing position
# is marked from first available quote of this diagnostic window.
past=[d for t,d in sw if t<=T[lo]]
live=(lo+1,past[-1]) if past and past[-1] else None
out=[]
for t,d in sw:
 if t<=T[lo] or t>T[last]:continue
 j=int(np.searchsorted(T,t,side='right'))
 if j>last:continue
 if live and d!=live[1]:
  v=mark(live[0],j,live[1]);v['status']='REVERSED';out.append(v);live=None
 if d and live is None:live=(j,d)
if live:
 v=mark(live[0],last,live[1]);v['status']='OPEN';out.append(v)
result['Original H1 swing']={'positions':out,'realised':round(sum(v['pips'] for v in out if v['status']=='REVERSED'),2),'unrealised':round(sum(v['pips'] for v in out if v['status']=='OPEN'),2),'open_count':sum(v['status']=='OPEN' for v in out)}
Path('research/failure_modes/native_unmanaged_'+start.strftime('%Y%m%d')+'.json').write_text(json.dumps(result,indent=2))
for name,r in result.items():
 print(name,'positions',len(r['positions']),'closed',r['realised'],'open',r['unrealised'],'total',round(r['realised']+r['unrealised'],2),'open_count',r['open_count'],flush=True)
 print('positive at mark or exit',sum(v['pips']>0 for v in r['positions']),'negative',sum(v['pips']<0 for v in r['positions']),flush=True)
