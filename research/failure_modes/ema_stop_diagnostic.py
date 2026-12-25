import csv,gzip,json
from datetime import datetime,timedelta,timezone
from pathlib import Path
from bisect import bisect_right
import numpy as np
from config.settings_loader import load_settings
from financial.seven.market import Settings,_Hours
from prices.store import CandleStore
from strategies.ema_pullback.strategy import HourlyTrendReader
U=timezone.utc
begin=datetime(2025,12,1,tzinfo=U);end=datetime(2025,12,20,tzinfo=U)
z=[]
for p in sorted(Path('..').glob('GBPUSD_2025-12-*.csv.gz')):
 with gzip.open(p,'rt') as f:
  for r in csv.DictReader(f):
   t=datetime.fromisoformat(r['timestamp']).replace(tzinfo=U)+timedelta(hours=5)
   b,a=round(float(r['bid'])*10000,5),round(float(r['ask'])*10000,5)
   if begin<=t<end and b<=a:z.append((t.timestamp(),b,a))
T,B,A=np.array(z).T
s0=load_settings(Path('local_settings.toml'),switches_from=Path('deploy/rebuild_v115.env.example')).for_pair('GBPUSD')
s=Settings(s0,_Hours(s0.market_hours),{})
st=CandleStore(Path('long_candles/GBPUSD'),10000)
hs=st.read_range('1h',datetime(2025,10,26,tzinfo=U),end)
ends=[h.end for h in hs]
qual=[]
for k,h in enumerate(hs):
 if h.end<begin:continue
 hr=HourlyTrendReader(s,hs[max(0,k+1-s.ema_pullback.hourly_history_candles):k+1]).at(h.end)
 qual.append((h.end.timestamp(),1 if hr.qualified and hr.direction=='buy' else -1 if hr.qualified and hr.direction=='sell' else 0))
r=json.load(open('research/failure_modes/ema_blue_sky_results.json'))
out=[];stamp=lambda x:datetime.fromtimestamp(x,U).isoformat(timespec='seconds')
for week,vs in sorted(r.items()):
 hi=(datetime.fromisoformat(week).replace(tzinfo=U)+timedelta(days=5)).timestamp()
 rows=vs['B:fixed:15']['trades'];seen=set();unique=[]
 for x in rows:
  key=(x['opened'],x['side'])
  if key in seen:continue
  seen.add(key);unique.append(x)
 for x in unique:
  d=1 if x['side']=='BUY' else -1
  t=datetime.fromisoformat(x['opened']).timestamp();stop=datetime.fromisoformat(x['closed_or_marked']).timestamp()
  i=np.searchsorted(T,t-0.000001);j=np.searchsorted(T,stop-0.000001)
  entry=A[i] if d==1 else B[i];px=B if d==1 else A
  first_break=next((a for a,q in qual if a>t and q!=d),hi)
  opposite=next((a for a,q in qual if a>t and q==-d),hi)
  k0=min(np.searchsorted(T,min(first_break,hi)),len(T)-1)
  k1=min(np.searchsorted(T,min(opposite,hi)),len(T)-1)
  weekend=np.searchsorted(T,hi)-1
  def measure(k):
   k=max(i,k);v=d*(px[i:k+1]-entry);top=i+np.argmax(v)
   return round(float(v.max()),1),round(float(v.min()),1),round(float(v[-1]),1),stamp(T[top]),int(top)
  def after(k):
   if k<=j:return None
   v=d*(px[j+1:k+1]-entry);p=j+1+np.argmax(v)
   return round(float(v.max()),1),stamp(T[p]),round(float(np.min(d*(px[i:p+1]-entry))),1)
  out.append({'week':week,'opened':x['opened'],'side':x['side'],'pips':x['pips'],'stop':x['closed_or_marked'],'first_break':stamp(first_break),'opposite':stamp(opposite),'qual_after':after(k0),'opp_after':after(k1),'week_after':after(weekend),'qual_mfe':measure(k0),'opp_mfe':measure(k1),'stopped_mfe':measure(j)}
  )
loss=[v for v in out if v['pips']<0]
print('unique',len(out),'losers',len(loss))
for key in ['qual_after','opp_after','week_after']:
 print(key, {n:sum(x[key] is not None and x[key][0]>=n for x in loss) for n in (0,10,20,30,50)})
for x in loss:
 print(x['opened'][:16],x['side'],x['pips'], 'stopped MFE',x['stopped_mfe'][0],'after qual',x['qual_after'],'after opp',x['opp_after'],'after week',x['week_after'])
Path('ema_diagnostic_user.json').write_text(json.dumps(out,indent=2))
