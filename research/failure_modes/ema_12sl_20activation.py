"""Owner's exact EMA Pullback B exit experiment; only initial 12-pip SL and
a trailing stop activated on the first executable quote +20 pips from fill.
All 91 native entries preserved; continuous ticks through Dec 19; no forced
exit at the November/December boundary. Every distance evaluated on same fills.
"""
import csv,gzip,json,os
from pathlib import Path
from datetime import datetime,timedelta,timezone
import numpy as np
U=timezone.utc
dt=datetime.fromisoformat
root=Path('research/failure_modes')
dec=json.load(open(root/'ema_blue_sky_results.json'))
nov=json.load(open(root/'ema_pure_trailing_november.json'))
start=dt('2025-11-17').replace(tzinfo=U)
end=dt('2025-12-20').replace(tzinfo=U)
quotes=[]
for f in sorted(Path(os.getenv('FAILURE_RAW_TICKS','..')).glob('GBPUSD_2025-*.csv.gz')):
 if not '2025-11-16'<=f.name[7:17]<='2025-12-19':continue
 with gzip.open(f,'rt') as fh:
  for x in csv.DictReader(fh):
   t=dt(x['timestamp']).replace(tzinfo=U)+timedelta(hours=5)
   b,a=round(float(x['bid'])*10000,5),round(float(x['ask'])*10000,5)
   if start<=t<end and b<=a:quotes.append((t.timestamp(),b,a))
T,B,A=np.array(quotes).T
assert (np.diff(T)>=0).all()
stamp=lambda i:datetime.fromtimestamp(T[i],U).isoformat(timespec='milliseconds')
assert len(T)>1900000,len(T)
print('actual quotes',len(T),stamp(0),stamp(len(T)-1),flush=True)
def first(mask):
 hits=np.flatnonzero(mask)
 return int(hits[0]) if len(hits) else len(mask)
def locate(x,cutoff):
 t=dt(x['opened']).timestamp()
 i=int(np.searchsorted(T,t-1e-6))
 assert stamp(i)==x['opened']
 # Prior 15-pip fixed trail is control: distinguish same timestamp quotes,
 # check exact native fill's preceding reported exit and realised result.
 matches=[]
 while i<cutoff and abs(T[i]-t)<1e-6:
  d=1 if x['side']=='BUY' else -1
  e=float(A[i] if d==1 else B[i])
  p=B if d==1 else A
  y=d*(p[i:cutoff]-e)
  draw=np.maximum.accumulate(np.maximum(y,0))-y
  k=first(draw>=15-1e-8)
  j=min(i+k,cutoff-1)
  if stamp(j)==x['closed_or_marked'] and round(float(d*(p[j]-e)),3)==x['pips']:
   matches.append(i)
  i+=1
 assert matches,(x,cutoff)
 if len(matches)>1:
  # identical execution price is required if timestamp is non-unique.
  assert len({float(A[j] if x['side']=='BUY' else B[j]) for j in matches})==1
 return matches[0]
def prep(x,week,cutoff):
 i=locate(x,cutoff)
 d=1 if x['side']=='BUY' else -1
 e=float(A[i] if d==1 else B[i]);p=B if d==1 else A
 y=d*(p[i:]-e);n=len(y)
 initial=first(y<=-12+1e-8)
 activate=first(y>=20-1e-8)
 if initial<=activate or activate==n:
  activate=n
  envelope=np.empty(0)
 else:
  # after activation, effective stop is max(entry-12, peak-distance).
  # Running maximum of drawdown allows exact first crossing at any distance.
  tail=y[activate:]
  envelope=np.maximum.accumulate(np.maximum.accumulate(tail)-tail)
 return dict(x=x,week=week,i=i,e=e,p=p,d=d,y=y,n=n,initial=initial,activate=activate,envelope=envelope)
def sim(q,dist,last=None):
 n=q['n'] if last is None else min(q['n'],last-q['i']+1)
 act=q['activate'];init=q['initial']
 k=min(n,init)
 reason='INITIAL_SL' if init<n else 'OPEN'
 if act<n:
  trail=act+int(np.searchsorted(q['envelope'],dist-1e-8,side='left'))
  if trail<k:k=trail;reason='TRAIL'
 j=min(k,n-1);y=q['y']
 return dict(week=q['week'],opened=q['x']['opened'],armed=q['x']['armed'],side=q['x']['side'],entry=round(q['e'],3),
  activation=stamp(q['i']+act) if act<=j else '',exit_or_mark=stamp(q['i']+j),status=reason,pips=round(float(y[j]),3),
  mfe=round(float(y[:j+1].max()),3),mae=round(float(y[:j+1].min()),3))
def verify_scalar(q,dist):
 # Independent chronological implementation: only the two authorised rules.
 stop=-12.;active=False;reason='OPEN';idx=q['n']-1
 for j,y in enumerate(q['y']):
  if y<=stop+1e-8:
   idx=j;reason='INITIAL_SL' if stop==-12. else 'TRAIL';break
  if not active and y>=20-1e-8:active=True
  if active:stop=max(stop,y-dist)
 r=sim(q,dist)
 assert r['exit_or_mark']==stamp(q['i']+idx),(r,idx)
 assert r['pips']==round(float(q['y'][idx]),3),(r,idx)
 assert (r['status']=='OPEN')==(reason=='OPEN'),(r,reason)
def summary(rows):
 cl=[x for x in rows if x['status']!='OPEN'];op=[x for x in rows if x['status']=='OPEN']
 seen=set();u=[]
 for x in rows:
  key=x['opened'],x['side']
  if key not in seen:seen.add(key);u.append(x)
 return dict(entries=len(rows),activated=sum(bool(x['activation']) for x in rows),initial_sl=sum(x['status']=='INITIAL_SL' for x in rows),
  closed=len(cl),wins=sum(x['pips']>0 for x in cl),losses=sum(x['pips']<0 for x in cl),open=len(op),
  realised=round(sum(x['pips'] for x in cl),3),unrealised=round(sum(x['pips'] for x in op),3),
  total=round(sum(x['pips'] for x in rows),3),distinct_total=round(sum(x['pips'] for x in u),3))
def run():
 qs=[]
 nov_end=int(np.searchsorted(T,dt('2025-11-29').replace(tzinfo=U).timestamp()))
 for week,r in sorted(nov.items()):
  if week!='combined':
   qs.extend(prep(x,week,nov_end) for x in r['15']['trades'])
 for week,r in sorted(dec.items()):
  cutoff=int(np.searchsorted(T,(dt(week).replace(tzinfo=U)+timedelta(days=5)).timestamp()))
  qs.extend(prep(x,week,cutoff) for x in r['B:fixed:15']['trades'])
 assert len(qs)==91
 print('91 frozen fills verified against historical 15-pip exit controls',flush=True)
 weeks=sorted({q['week'] for q in qs})
 # Before reading November results, optimise distance using December only.
 distances=list(range(1,101))+[120,150,200]
 matrix=[]
 for dist in distances:
  rows=[sim(q,dist) for q in qs]
  segments={w:summary([x for x in rows if x['week']==w]) for w in weeks}
  d=summary([x for x in rows if x['week'].startswith('2025-12')])
  n=summary([x for x in rows if x['week'].startswith('2025-11')])
  matrix.append(dict(distance=dist,dec=d,nov=n,all=summary(rows),weeks=segments))
 best_dec=max(matrix,key=lambda x:x['dec']['total'])
 best_all=max(matrix,key=lambda x:x['all']['total'])
 best_distinct=max(matrix,key=lambda x:x['all']['distinct_total'])
 for q in qs:
  for dist in (12,20,27,30):verify_scalar(q,dist)
 print('364 independent chronological replay checks passed',flush=True)
 for key,v in [('dec selected',best_dec),('all in-sample',best_all),('all distinct',best_distinct)]:
  print(key,json.dumps(v),flush=True)
 for dist in [5,10,12,15,20,25,30,40,50,60,80,100]:
  v=next(x for x in matrix if x['distance']==dist)
  print(dist,v['dec']['total'],v['nov']['total'],v['all'],flush=True)
 (root/'ema_12sl_20activation_matrix.json').write_text(json.dumps(matrix,indent=1))
 selected={5,10,12,15,20,25,30,40,50,60,80,100,best_dec['distance'],best_all['distance'],best_distinct['distance']}
 with (root/'ema_12sl_20activation_ledger.csv').open('w') as f:
  cols=['distance','week','opened','armed','side','entry','activation','exit_or_mark','status','pips','mfe','mae']
  w=csv.DictWriter(f,cols);w.writeheader()
  for dist in sorted(selected):
   for q in qs:w.writerow(dict(distance=dist,**sim(q,dist)))
if __name__=='__main__':run()
