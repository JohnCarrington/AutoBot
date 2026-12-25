"""Focused, causal management comparison: preserve original stop/TP/lock and native admission.
Reuse the existing v1.3 manage_movement_exit rather than inventing a trailing formula."""
from research.profitability import sim
from research.profitability.sim import Cfg,stats
from research.failure_modes.admission import late_extension,countertrend_room
from trading.movement_campaign import manage_movement_exit
from trading.campaign import Position,CLOSE,AMEND
from market_structure.pair_assessment import Level
from types import SimpleNamespace as NS
from decimal import Decimal as D
from datetime import datetime,date,timedelta,timezone
from pathlib import Path
import csv,gzip,os,json,bisect,numpy as np
ROOT=Path.cwd();U=timezone.utc
news=json.load(open('research/profitability/results/news.json' if Path('research/profitability/results/news.json').exists() else 'research/profitability/news.json'))
T=[]
for p in sorted(Path(os.environ.get('FAILURE_RAW_TICKS','..')).glob('GBPUSD_2025-12-*.csv.gz')):
 with gzip.open(p,'rt') as f:
  for r in csv.DictReader(f):
   t=datetime.fromisoformat(r['timestamp']).replace(tzinfo=U)+timedelta(hours=5)
   b,a=float(r['bid'])*10000,float(r['ask'])*10000
   if b<=a:T.append([t.timestamp(),b,a])
z=np.array(T);T,bid,ask=z.T
data=NS(ticks=lambda a,b:(T,bid,ask),nt=np.array([a for a,_ in news]))
original=sim.exit_
def nfact(r):
 if not r:return None
 return NS(**(r|{k:D(r[k]) if r.get(k) is not None else None for k in ('close','protected','extreme','origin')}|{'at':datetime.fromisoformat(r['at'])}))
def move(r):
 if not r:return None
 return NS(**(r|{'active':datetime.fromisoformat(r['active']) if r.get('active') else None}))
def own(r):return r['ready'] and not r['local_refusal'] and countertrend_room(r['movement']['relation'],r['room']['room'],r['stop'])
def late(r):
 f=r['m5_fact'];b=r['hourly_band'];d='up' if r['direction']=='buy' else 'down'
 return late_extension(d,r['bid'],NS(**f) if f else None,NS(**b) if b else None)
def d1(r):return r['native_m5_state']==['trend','up' if r['direction']=='buy' else 'down']
def replay(a,rows,sn,source,pred,manage,trace):
 global T,bid,ask
 times=[datetime.fromisoformat(x['time']).timestamp() for x in sn]
 def manage_exit(T_,px,d,i,entry,stop,target,lock,end):
  # Broker's original exits always remain active. No stop widening, no removed TP.
  best=original(T_,px,d,i,entry,stop,target,lock,end)
  if not manage:return best
  k=bisect.bisect_right(times,T_[i])-1
  f=nfact(sn[k]['m5']) if k>=0 else None
  direction='up' if d>0 else 'down'
  if f is None or f.direction!=direction or f.protected is None or d*(D(str(bid[i]))-f.protected)<=0:
   return best
  pos=Position('replay','GBPUSD','native',direction,'native',None,D(str(entry)),datetime.fromtimestamp(T_[i],U),D(1),D(str(entry-d*stop)),D(str(entry-d*stop)),Level(f.protected,'5m',None,f.at,'entry structure'))
  for x in sn[k+1:]:
   t=datetime.fromisoformat(x['time']).timestamp()
   if t>=T_[best[0]]:break
   # Clock: first executable tick at least 1s after completed candle; price-known spread from last tick at decision.
   j=int(np.searchsorted(T_,t+1))
   if j>=best[0]:break
   q=max(0,int(np.searchsorted(T_,t,'right'))-1)
   a=NS(life=NS(last=nfact(x['m5'])),h1m=move(x['h1']))
   act=manage_movement_exit(a,pos,D(str(round(ask[q]-bid[q],5))),D(1)) 
   if act.kind==CLOSE:
    trace.append({'at':x['time'],'side':direction,'action':act.code,'why':act.why,'pips':round(d*(px[j]-entry),1)})
    return j,px[j],act.code
   if act.kind==AMEND:
    if act.stop is not None:
     # Do not post an already-crossed stop, and do not widen the old stop.
     if d*(act.stop-pos.stop)<=0:continue
     if d*(D(str(px[j]))-act.stop)<=0:continue
     pos.protection=act.level
     pos.stop=act.stop
     trace.append({'at':x['time'],'side':direction,'action':act.code,'stop':str(act.stop)})
     hit=np.flatnonzero(d*(px[j:best[0]+1]-float(act.stop))<=1e-9)
     if len(hit):
      h=j+int(hit[0])
      if h<best[0]:best=(h,px[h],'STRUCTURAL_STOP')
    else:pos.protection=act.level
  return best
 sim.exit_=manage_exit
 entries=[];seen=set();src=2 if source=='EMA pullback' else 0
 for r in rows:
  if r['strategy']!=source or not r['native_allowed'] or not pred(r):continue
  t=datetime.fromisoformat(r['time']).timestamp();d=1 if r['direction']=='buy' else -1
  k=(t,d,float(r['trigger']))
  if k in seen:continue
  seen.add(k)
  entries.append([t,src,d,float(r['trigger']),r['stop'],r['target'],*(r['lock'] or [np.nan,np.nan])])
 data.trig=np.array(entries).reshape(-1,8)
 try:return sim.run(data,Cfg(source='EMA_B' if src==2 else 'SG',news=True),a,a+timedelta(days=5))
 finally:sim.exit_=original
out={}
for a,prefix in [(date(2025,12,8),'failure_mode'),(date(2025,12,15),'holdout')]:
 rows=json.load(open(prefix+'_audit.json'));sn=json.load(open(prefix+'_snapshots.json'))
 for label,source,pred in [('EMA native','EMA pullback',lambda r:True),('EMA lifecycle','EMA pullback',own),('EMA late veto','EMA pullback',lambda r:own(r) and not late(r)),('SG native','slow grind',lambda r:True),('SG D1','slow grind',d1),('SG D1 lifecycle','slow grind',lambda r:d1(r) and own(r))]:
  for management in [False,True]:
   trace=[];tr,ref=replay(a,rows,sn,source,pred,management,trace)
   key=f'{a} {label} '+('structure' if management else 'native')
   out[key]={'stat':stats(tr),'trades':tr,'management':trace,'refusals':ref}
   print(key,stats(tr),flush=True)
Path('managed_results.json').write_text(json.dumps(out,indent=2))
