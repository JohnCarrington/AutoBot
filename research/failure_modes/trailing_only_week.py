"""Owner-requested comparison using exact prior unmanaged entries; no admission filters.
Fixed trailing, completed-bar ATR trailing and 3-completed-bar structure trailing.
Non-trend standalone native candidates use exactly TP30 / SL20. No session closes.
Marks in lieu of closing open positions. GBPUSD actual quotes; no financing.
"""
import csv,gzip,json,os
from pathlib import Path
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
import numpy as np
from config.settings_loader import load_settings
from financial.seven.market import Settings,_Hours
from prices.store import CandleStore
from prices.indicators import bollinger
from market_structure.htf import StatMemoStore
from levels.current import build
from rejection.watch import RejectionWatcher
from strategies.range_trade.strategy import candidates as range_candidates
from strategies.level_reversal.strategy import LevelReversal
from strategies.bollinger_bounce.strategy import BollingerBounce
from research.stop_and_reverse import sar
U=timezone.utc; start=datetime.fromisoformat(os.environ.get('TEST_WEEK','2025-12-15')).replace(tzinfo=U);end=start+timedelta(days=5)
warm=datetime(2025,10,26,tzinfo=U)
raw=Path(os.environ.get('FAILURE_RAW_TICKS','..'))
z=[]
for p in sorted(raw.glob('GBPUSD_2025-*.csv.gz')):
 with gzip.open(p,'rt') as f:
  for r in csv.DictReader(f):
   t=datetime.fromisoformat(r['timestamp']).replace(tzinfo=U)+timedelta(hours=5)
   if not warm<=t<end:continue
   b,a=round(float(r['bid'])*10000,5),round(float(r['ask'])*10000,5)
   if b<=a:z.append((t.timestamp(),b,a))
z=np.array(z);T,B,A=z.T
assert (np.diff(T)>=0).all()
lo,hi=np.searchsorted(T,[start.timestamp(),end.timestamp()]);last=hi-1
print('ticks',hi-lo,flush=True)
r=json.load(open('research/failure_modes/native_unmanaged_'+start.strftime('%Y%m%d')+'.json'))
def idx(t):
 x=datetime.fromisoformat(t).timestamp()
 k=int(np.searchsorted(T,x-0.00001))
 assert abs(T[k]-x)<0.0011,(t,T[k])
 return k
def locate(t,side,price,exit=False):
 x=datetime.fromisoformat(t).timestamp(); k=idx(t)
 px=(B if side==1 else A) if exit else (A if side==1 else B)
 # Same-time quote sequence may contain several prices: use recorded fill.
 while k<len(T) and abs(T[k]-x)<0.0011:
  if abs(px[k]-price)<0.0001:return k
  k+=1
 raise ValueError((t,side,price,exit))
entries={}
for name,rr in r.items():
 entries[name]=[]
 for v in rr['positions']:
  d=1 if v['side']=='BUY' else -1
  i=locate(v['opened'],d,v['entry'])
  j=last if v['status']=='OPEN' else locate(v['marked_or_closed'],d,v['mark_or_exit'],True)
  entries[name].append((i,j,d,v['status']))
print('prior entries', {k:len(v) for k,v in entries.items()},flush=True)
# ATR from actual mid quote bars using the same original Wilder method.
m=sar.Market(T,B,A)
atr={}
for f in (300,3600):
 e,*_=m.bars(f);v=m.atr(f,14);k=np.searchsorted(e,T[lo:hi],side='right')-1
 assert k.min()>=0 and np.isfinite(v[k]).all()
 atr[f]=v[k]
# Last 3 completed 5m/1h bid low or ask high; never loosen stop.
base=load_settings(Path('local_settings.toml'),switches_from=Path('deploy/rebuild_v115.env.example')).for_pair('GBPUSD')
s=Settings(base,_Hours(base.market_hours),{})
st=CandleStore(Path('long_candles/GBPUSD'),10000)
struct={}
for f,tf in [(300,'5m'),(3600,'1h')]:
 cs=st.read_range(tf,warm,end)
 e=np.array([c.end.timestamp() for c in cs])
 lows=np.array([float(c.sell_low) for c in cs]); highs=np.array([float(c.buy_high) for c in cs])
 k=np.searchsorted(e,T[lo:hi],side='right')-1
 assert k.min()>=2
 struct[f,1]=np.minimum(np.minimum(lows[k],lows[k-1]),lows[k-2])
 struct[f,-1]=-np.maximum(np.maximum(highs[k],highs[k-1]),highs[k-2])
def first(mask):
 q=np.flatnonzero(mask);return int(q[0]) if len(q) else None
def trade(i,j,d,reason,mode,val=None):
 px=B if d==1 else A;e=A[i] if d==1 else B[i]
 y=d*px[i:j+1];ent=d*e
 if mode=='fixed30_20':
  k=first((y<=ent-20+1e-8)|(y>=ent+30-1e-8))
  if k is not None:
   # broker target is its specified level; stop uses actual executable gap.
   profit=30. if y[k]>=ent+30-1e-8 else float(y[k]-ent)
   return i+k,profit,'TARGET' if profit==30 else 'STOP'
 else:
  if mode=='fixed':
   stop=np.maximum.accumulate(np.maximum(y,ent))-val
  elif mode.startswith('atr'):
   f=int(mode[3:]);distance=atr[f][i-lo:j-lo+1]*val
   stop=np.maximum.accumulate(np.maximum.accumulate(np.maximum(y,ent))-distance)
  elif mode.startswith('structure'):
   f=int(mode[9:]);stop=np.maximum.accumulate(struct[f,d][i-lo:j-lo+1])
  # A new trailing stop triggers only on an executable quote at/through it;
  # gap is filled at that quote, not the nominal stop. No other management.
  k=first(y<=stop+1e-8)
  if k is not None:return i+k,float(y[k]-ent),'TRAIL'
 return j,float(y[-1]-ent),reason
def stamp(i):return datetime.fromtimestamp(T[i],U).isoformat(timespec='milliseconds')
def evaluate(v,mode,val=None):
 out=[]
 for i,j,d,why in v:
  k,p,reason=trade(i,j,d,why,mode,val)
  out.append(dict(opened=stamp(i),closed_or_marked=stamp(k),side='BUY' if d==1 else 'SELL',pips=round(p,3),status=reason))
 cp=[x['pips'] for x in out if x['status']!='OPEN'];op=[x['pips'] for x in out if x['status']=='OPEN']
 wins=sum(x>0 for x in cp);loss=sum(x<0 for x in cp)
 return dict(entries=len(out),closed=len(cp),wins=wins,losses=loss,open=len(op),realised=round(sum(cp),2),unrealised=round(sum(op),2),total_marked=round(sum(cp)+sum(op),2),trades=out)
grid=[('fixed',d) for d in (5,10,15,20,25,30,40,50,60,80,100)]+[(f'atr{f}',d) for f in (300,3600) for d in (1,2,3,4,6,8)]+[(f'structure{f}',None) for f in (300,3600)]
result={}
for name,v in entries.items():
 result[name]={}
 for mode,val in grid:
  label=f'{mode}:{val}' if val is not None else mode
  result[name][label]=evaluate(v,mode,val)
 print(name,[(k,v['total_marked'],v['realised'],v['open']) for k,v in sorted(result[name].items(),key=lambda a:a[1]['total_marked'],reverse=True)[:5]],flush=True)
Path('research/failure_modes/trailing_only_'+start.strftime('%Y%m%d')+'.json').write_text(json.dumps(result,indent=1))
# Additional standalone native reversal strategies. Use actual watcher tick
# events, prior completed candles and native next-candle hourly bounce;
# no live planner state is fabricated. Planner-dependent STP not tested.
memo=StatMemoStore(st);cs=st.read_range('5m',start-timedelta(weeks=3),end)
bands=bollinger(cs,s.chart.price,s.indicators.bollinger_periods,s.indicators.bollinger_std_devs)
watch=RejectionWatcher(s,design_only=True);lv=LevelReversal(s);bounce=BollingerBounce(s)
rev={'Range Trade':[],'Level Reversal':[],'Hourly Bollinger Bounce':[]}
anchor=start-timedelta(hours=2)
for c in cs:
 i,j=np.searchsorted(T,[c.start.timestamp(),c.end.timestamp()])
 if c.start>=anchor and j>i:
  for q in range(i,j):
   if not any(x.stage in ('confirmation','trigger') for x in watch._active.values()):break
   events=watch.on_price(datetime.fromtimestamp(T[q],U),D(str(B[q])),D(str(round(A[q]-B[q],5))))
   if q<lo or q+1>last:continue
   for cand in range_candidates(watch,events):
    rev['Range Trade'].append((q+1,last,1 if cand.direction=='buy' else -1,'OPEN'))
   seen=set()
   for ev in events:
    if ev.kind=='trigger' and ev.version=='bounce' and ev.direction not in seen:
     cand=lv._candidate(watch,ev)
     if cand is not None:
      seen.add(ev.direction);rev['Level Reversal'].append((q+1,last,1 if cand.direction=='buy' else -1,'OPEN'))
 # Native bounce's due signal is known BEFORE this candle; only that is used.
 for cand in bounce.on_candle(c):
  if i>=lo and i+1<=last and i<j:rev['Hourly Bollinger Bounce'].append((i+1,last,1 if cand.direction=='buy' else -1,'OPEN'))
 if c.start>=anchor:
  ev=watch.on_candle(c,bands.get(c.start),build(s,memo,c.start))
  lv.on_candle(c,watch,ev)
 else:
  lv.candles.append(c)
for name,v in rev.items():
 result[name]={'fixed30_20':evaluate(v,'fixed30_20')}
 print(name, {k:v for k,v in result[name]['fixed30_20'].items() if k!='trades'},flush=True)
Path('research/failure_modes/trailing_only_'+start.strftime('%Y%m%d')+'.json').write_text(json.dumps(result,indent=1))
