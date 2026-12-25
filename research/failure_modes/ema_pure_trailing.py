"""Pure trailing-stop replay of frozen original Method B entries.
No market-state exits, target, session closure, entry filtering or position cap.
Hold open positions across the three-week sample. Weekly reset control also
reported for parity with prior experiments, not used for continuous P&L.
"""
import csv,gzip,json,os
from pathlib import Path
from datetime import datetime,timedelta,timezone
from collections import Counter
import numpy as np
U=timezone.utc
dt=datetime.fromisoformat
root=Path('research/failure_modes')
r=json.load(open(root/'ema_blue_sky_results.json'))
start=dt('2025-12-01').replace(tzinfo=U)
end=dt('2025-12-20').replace(tzinfo=U)
z=[]
for f in sorted(Path(os.getenv('FAILURE_RAW_TICKS','..')).glob('GBPUSD_2025-12-*.csv.gz')):
 with gzip.open(f,'rt') as fh:
  for x in csv.DictReader(fh):
   t=dt(x['timestamp']).replace(tzinfo=U)+timedelta(hours=5)
   b,a=round(float(x['bid'])*10000,5),round(float(x['ask'])*10000,5)
   if start<=t<end and b<=a:z.append((t.timestamp(),b,a))
T,B,A=np.array(z).T
assert (np.diff(T)>=0).all()
stamp=lambda i:datetime.fromtimestamp(T[i],U).isoformat(timespec='milliseconds')
def first(mask):
 hits=np.flatnonzero(mask)
 return int(hits[0]) if len(hits) else None
def simulate(x,last,dist):
 i=int(np.searchsorted(T,dt(x['opened']).timestamp()-1e-6))
 assert stamp(i)==x['opened']
 d=1 if x['side']=='BUY' else -1
 e=A[i] if d==1 else B[i]
 p=B if d==1 else A
 y=d*p[i:last+1]
 # Stop starts dist below entry (signed); ratchets on each favorable executable quote.
 peak=np.maximum.accumulate(np.maximum(y,d*e))
 stop=peak-dist
 k=first(y<=stop+1e-8)
 j=i+k if k is not None else last
 return dict(opened=x['opened'],armed=x['armed'],side=x['side'],entry=round(float(e),3),exit_or_mark=stamp(j),exit_price=round(float(p[j]),3),
   status='STOP' if k is not None else 'OPEN',pips=round(float(d*(p[j]-e)),3),mfe=round(float(np.max(y[:j-i+1])-d*e),3),mae=round(float(np.min(y[:j-i+1])-d*e),3))
def summary(a):
 cl=[x['pips'] for x in a if x['status']=='STOP']; op=[x['pips'] for x in a if x['status']=='OPEN']
 seen=set();unique=[]
 for x in a:
  k=(x['opened'],x['side'])
  if k not in seen:seen.add(k);unique.append(x)
 return dict(entries=len(a),closed=len(cl),wins=sum(p>0 for p in cl),losses=sum(p<0 for p in cl),open=len(op),realised=round(sum(cl),2),unrealised=round(sum(op),2),total=round(sum(cl)+sum(op),2),distinct_total=round(sum(x['pips'] for x in unique),2),distinct_realised=round(sum(x['pips'] for x in unique if x['status']=='STOP'),2),worst_closed=round(min(cl),2) if cl else None)
distances=[5,10,15,20,25,30,40,50,60,80,100]
out={}
for dist in distances:
 allrows=[]; weekly={}; continuous={}
 for w,v in sorted(r.items()):
  rows=v['B:fixed:15']['trades']
  last=int(np.searchsorted(T,(dt(w).replace(tzinfo=U)+timedelta(days=5)).timestamp()))-1
  wr=[simulate(x,last,dist) for x in rows]
  if dist==15:
   for x,y in zip(rows,wr):
    assert x['pips']==y['pips'] and x['closed_or_marked']==y['exit_or_mark'],(w,x,y)
  weekly[w]=summary(wr)
  cr=[simulate(x,len(T)-1,dist) for x in rows]
  continuous[w]=summary(cr)
  allrows.extend(cr)
 out[str(dist)]=dict(weekly_reset=weekly,entry_week_continuous=continuous,continuous=summary(allrows),trades=allrows)
 print(dist, [v['total'] for v in weekly.values()],summary(allrows),flush=True)
Path(root/'ema_pure_trailing_results.json').write_text(json.dumps(out,indent=2))
