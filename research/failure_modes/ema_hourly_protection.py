"""Isolated counterfactual replay of exact original native EMA B entries.
Reuse v1.3 campaign manager, no campaign admission or position limits.
Protection: native confirmed hourly swing; no buffer (exact reference).
If no matching structural movement, use latest intact adverse H1 swing.
Close-only arm is a diagnostic, not a broker-protected execution policy.
"""
from pathlib import Path
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from types import SimpleNamespace as NS
from dataclasses import replace
from bisect import bisect_right
import csv,gzip,json,os
import numpy as np
from config.settings_loader import load_settings
from financial.seven.market import Settings,_Hours
from prices.calendar import MarketHours
from prices.store import CandleStore
from market_structure.context_assessment import ContextAssessment
from market_structure.pair_assessment import Level
from trading.campaign import Position,executable,AMEND,CLOSE
from trading.movement_campaign import manage

U=timezone.utc
dt=datetime.fromisoformat
begin=dt('2025-12-01').replace(tzinfo=U); end=dt('2025-12-20').replace(tzinfo=U)
root=Path('research/failure_modes')
r=json.load(open(root/'ema_blue_sky_results.json'))
snapshotfiles={'2025-12-01':'third_week_fixed_snapshots.json','2025-12-08':'failure_mode_snapshots.json','2025-12-15':'holdout_snapshots.json'}
z=[]
for p in sorted(Path(os.getenv('FAILURE_RAW_TICKS','..')).glob('GBPUSD_2025-12-*.csv.gz')):
 with gzip.open(p,'rt') as f:
  for row in csv.DictReader(f):
   t=dt(row['timestamp']).replace(tzinfo=U)+timedelta(hours=5)
   b,a=round(float(row['bid'])*10000,5),round(float(row['ask'])*10000,5)
   if begin<=t<end and b<=a:z.append((t.timestamp(),b,a))
T,B,A=np.array(z).T
assert (np.diff(T)>=0).all()
stamp=lambda i:datetime.fromtimestamp(T[i],U).isoformat(timespec='milliseconds')
dec=lambda v:D(str(v))
s0=load_settings(Path('local_settings.toml'),switches_from=Path('deploy/rebuild_v115.env.example')).for_pair('GBPUSD')
s=Settings(s0,_Hours(s0.market_hours),{})
a=ContextAssessment(s,MarketHours(s.market_hours))
hs=CandleStore(Path('long_candles/GBPUSD'),10000).read_range('1h',dt('2025-10-26').replace(tzinfo=U),end)
snap={}
for f in snapshotfiles.values():
 for row in json.load(open(f)):
  snap[dt(row['time'])]=row
def move(row):
 if row is None:return None
 o=row['origin']
 return NS(id=row['id'],direction=row['direction'],state=row['state'],active=dt(row['active']) if row['active'] else None,
           origin=Level(D(o['price']),o['scale'],dt(o['formed']),dt(o['known']),o['ref']))
hours=[]; times=[]
for h in hs:
 a.hour(h)
 if h.end<begin:continue
 m=move(snap.get(h.end,{}).get('h1'))
 levels=a.protections(m) if m is not None else []
 fallback={}
 for d in ('up','down'):
  up=d=='up'
  proxy=NS(direction=d,origin=Level(D('-Infinity' if up else 'Infinity'),'1h',a.bars[0].end,a.bars[0].end))
  fallback[d]=sorted(a.protections(proxy),key=lambda l:l.known,reverse=True)
 hours.append(NS(bars=[a.bars[-1]],h1m=m,h4m=None,ppp=a.ppp,protections=lambda m,ls=levels:ls, fallback=fallback))
 times.append(h.end.timestamp())
profile=NS(campaign=NS(protection_buffer_pips=D(0)))
def result(x,i,j,status,level,dist,source,amends,mfe,mae,initial_known):
 d=1 if x['side']=='BUY' else -1
 return dict(opened=x['opened'],armed=x['armed'],side=x['side'],entry=float(A[i] if d==1 else B[i]),closed_or_marked=stamp(j),
             pips=round(float(d*((B[j]-A[i]) if d==1 else (B[i]-A[j]))),3),status=status,
             initial_level=level,initial_known=initial_known,initial_stop_distance=dist,source=source,amends=amends,mfe=mfe,mae=mae,control=x['pips'])
def replay(x,last,hard):
 t=dt(x['opened']); i=int(np.searchsorted(T,t.timestamp()-1e-6))
 assert stamp(i)==x['opened'],(stamp(i),x['opened'])
 d='up' if x['side']=='BUY' else 'down'; sign=1 if d=='up' else -1
 px=B if sign==1 else A; entry=dec(A[i] if sign==1 else B[i])
 k=bisect_right(times,T[i])-1; state=hours[k]; m=state.h1m
 # Only levels known by entry; the native manager uses nearest in governing movement.
 near=[l for l in state.protections(m) if sign*(dec(B[i])-l.price)>0] if m is not None and m.direction==d else []
 source='governing'
 if near: level=near[-1]
 else:
  source='fallback_hourly_swing'
  near=[l for l in state.fallback[d] if sign*(dec(B[i])-l.price)>0]
  if not near:return {'opened':x['opened'],'side':x['side'],'status':'NO_LEVEL','control':x['pips']}
  level=near[0]
 assert level.known<=t
 stop=executable(level,d,D(0),dec(A[i])-dec(B[i]))
 p=Position(x['opened'],'GBPUSD','EMA_PULLBACK',d,'campaign',m.id if m else None,entry,t,D(1),stop,stop,level,{'governing':{'scale':'1h'}})
 dist=float(sign*(entry-stop));initial_level=str(level.price);initial_known=level.known.isoformat();amends=[];j=i;status='OPEN';start=i
 # On each completed H1, first executable quote strictly after that close.
 for q in range(k+1,len(times)+1):
  jnext=int(np.searchsorted(T,times[q],side='right')) if q<len(times) else last+1
  jnext=min(jnext,last+1)
  if hard:
   hits=np.flatnonzero(sign*(px[start:jnext]-float(p.stop))<=1e-8)
   if len(hits):
    j=start+int(hits[0]);status='STOP';break
  if jnext>last:
   j=last;break
  # If multiple completed hourly bars precede a next quote, they are processed in order.
  act=manage(profile,hours[q],p,dec(A[jnext])-dec(B[jnext]))
  if act.kind==CLOSE:
   j=jnext;status=act.code;break
  if act.kind==AMEND:
   assert sign*(act.stop-p.stop)>0 and act.level.known>t
   amends.append([stamp(jnext),str(act.level.price),str(act.stop)])
   p=replace(p,stop=act.stop,protection=act.level)
  start=jnext
 vals=sign*(px[i:j+1]-float(entry))
 return result(x,i,j,status,initial_level,dist,source,amends,round(float(vals.max()),1),round(float(vals.min()),1),initial_known)
out={}
for w,v in sorted(r.items()):
 last=int(np.searchsorted(T,(dt(w).replace(tzinfo=U)+timedelta(days=5)).timestamp()))-1
 rows=v['B:fixed:15']['trades'];out[w]={}
 for name,hard in [('hourly_stop',True),('hourly_close_diagnostic',False)]:
  rr=[replay(x,last,hard) for x in rows]
  good=[x for x in rr if 'pips' in x]; seen=set();unique=[]
  for x in good:
   key=x['opened'],x['side']
   if key not in seen:unique.append(x);seen.add(key)
  print(w,name, 'entries',len(rr),'tested',len(good),'net',round(sum(x['pips'] for x in good),1),'realised',round(sum(x['pips'] for x in good if x['status']!='OPEN'),1),'open',sum(x['status']=='OPEN' for x in good),'distinct',round(sum(x['pips'] for x in unique),1),'fallback',sum(x['source']=='fallback_hourly_swing' for x in good),flush=True)
  out[w][name]=rr
  for x in rr:
   if x['opened'].startswith('2025-12-03T06:15'): print('example',x,flush=True)
Path(root/'ema_hourly_protection_results.json').write_text(json.dumps(out,indent=2))
