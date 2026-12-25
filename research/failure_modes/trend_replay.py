"""Native ATR x8 and H1 channel swing, genuine archive. Import adapter only."""
from research.profitability.sim import *
from research.profitability.gates import swing_steps
from market_structure.channel import H1Channel
from decimal import Decimal
from types import SimpleNamespace as NS
import csv,gzip,os
from pathlib import Path
os.environ['SAR_WORK']=str(Path.cwd()/'research/stop_and_reverse')
from research.stop_and_reverse import sar
# Only replace the import of the server-dependent batch module; exact follower intact.
code=Path('research/profitability/trend.py').read_text().replace('from research.profitability.batch import *','from research.profitability.sim import *\nimport csv')
exec(compile(code,'research/profitability/trend.py','exec'))
ticks=[]
for p in sorted(Path(os.environ.get('FAILURE_RAW_TICKS','..')).glob('GBPUSD_2025-*.csv.gz')):
 with gzip.open(p,'rt') as f:
  for r in csv.DictReader(f):
   t=datetime.fromisoformat(r['timestamp']).replace(tzinfo=U)+timedelta(hours=5)
   b,a=float(r['bid'])*10000,float(r['ask'])*10000
   if b<=a:ticks.append((t.timestamp(),b,a))
z=np.array(ticks); z=z[np.argsort(z[:,0],kind='stable')]
print('ticks',len(z),flush=True)
m=sar.Market(z[:,0],z[:,1],z[:,2]);i,d,level=sar.signals(sar.lib(),m,sar.SPECS['ATR trail 1h x8'])
atr=list(zip(m.t[i],d));print('ATR flips',[(iso(t),int(d)) for t,d in atr],flush=True)
from prices.store import CandleStore
st=CandleStore(Path.cwd()/'long_candles/GBPUSD',10000)
a=date.fromisoformat(os.environ.get('FAILURE_TEST_START','2025-12-08')); b=a+timedelta(days=5)
hour=st.read_range('1h',datetime(2025,11,2,tzinfo=U),datetime.combine(b,datetime.min.time(),U))
h=np.array([[c.start.timestamp(),c.end.timestamp(),float(c.sell_open),float(c.sell_high),float(c.sell_low),float(c.sell_close)] for c in hour])
sw=swing_steps(h)
ch=H1Channel(Decimal(1));slow=[]
for r in h:
 ch.close(datetime.fromtimestamp(r[1],U),Decimal(str(r[3])),Decimal(str(r[4])),Decimal(str(r[5])))
 if not slow or ch.slow!=slow[-1][1]:slow.append((r[1],ch.slow))
print('SWING flips',[(iso(t),int(d)) for t,d in zip(sw.at,sw.v)],'slow',[(iso(t),int(d)) for t,d in slow],flush=True)
data=NS(ticks=lambda a,b:(z[:,0],z[:,1],z[:,2]))
assert a.isoformat() in ('2025-12-08','2025-12-15')
lo,hi=[datetime(x.year,x.month,x.day,tzinfo=U).timestamp() for x in (a,b)]
# Original follower, fresh ATR and full-history carry for swing; for each swing calculate weekly equity change via
# executable mark of the entering carried position vs actual exits and final executable mark.
def mark(t,d):
 j=min(np.searchsorted(z[:,0],t),len(z)-1)
 return z[j,1] if d>0 else z[j,2]
def week_value(tr,op):
 total=0;closed=[]
 for x in tr+([op] if op else []):
  aa,bb=[datetime.fromisoformat(x[k]).timestamp() for k in ('opened','closed')]
  if bb<lo or aa>=hi:continue
  d=1 if x['side']=='BUY' else -1
  initial=x['entry'] if aa>=lo else mark(lo,d)
  final=x['exit']
  total+=d*(final-initial)
  closed.append((x['opened'],x['closed'],x['side'],round(d*(final-initial),1),x['why'],x['mfe'],x['mae']))
 return round(total,1),closed
from bisect import bisect_right
from trading.movement_campaign import governing
sn=json.load(open('failure_mode_snapshots.json' if a.day==8 else 'holdout_snapshots.json'))
stimes=[datetime.fromisoformat(r['time']).timestamp() for r in sn]
def gate(t):
 k=bisect_right(stimes,t)-1
 if k<0:return 0
 r=sn[k]
 # Existing governing rule evaluated for the actual native ATR signal; no redefinition of direction.
 d=next((int(d) for x,d in atr if x==t),0)
 if not d:return 0
 c=NS(h1_move=NS(**r['h1']) if r['h1'] else None,h4_move=NS(**r['h4']) if r['h4'] else None)
 m,no=governing(c,'up' if d>0 else 'down')
 return d if r['ready'] and not no else 0
for t,d in atr:
 if lo<=t<hi:print('ATR gate',iso(t),int(d),gate(t))
tr,op=follow(data,atr,a,b,('00:00','20:30'),gate)
print('ATR8 day governing',week_value(tr,op),flush=True)
# Exact research simulator's published news window: 15 min before to 30 after.
news_times=sorted(set(t for t,_ in json.load(open('research/profitability/results/news.json' if Path('research/profitability/results/news.json').exists() else 'research/profitability/news.json'))))
def news_open(t):return not any(n-900<=t<n+1800 for n in news_times)
ev=sorted(atr+[(n-900,0) for n in news_times if lo<=n-900<hi])
tr,op=follow(data,ev,a,b,('00:00','20:30'),lambda t: next((d for x,d in atr if x==t),0) if news_open(t) else 0)
print('ATR8 day existing news admission and close',week_value(tr,op),flush=True)
# Complete intrabar H1 band from the original chart class, evaluated at the actual historical quote.
from prices.hourly_chart import HourlyChart
from financial.seven.market import Settings,Switches,_Hours
from config.settings_loader import load_settings
s0=load_settings(Path('local_settings.toml'),switches_from=Path('deploy/rebuild_v115.env.example')).for_pair('GBPUSD')
s=Settings(s0,_Hours(s0.market_hours),{})
chart=HourlyChart(s)
cs=st.read_range('5m',datetime(2025,11,2,tzinfo=U),datetime(b.year,b.month,b.day,tzinfo=U))
from research.failure_modes.admission import late_extension
j=0;sw_orig=list(zip(sw.at,sw.v));filtered=[]
slow_times={t for t,d in slow}
for t,d in sw_orig:
 if not lo<=t<hi or t in slow_times or not d:
  filtered.append((t,d));continue
 at=datetime.fromtimestamp(t,U)
 while j<len(cs) and cs[j].end<=at:chart.add(cs[j]);j+=1
 k=bisect_right(stimes,t)-1
 q=min(np.searchsorted(z[:,0],t),len(z)-1)
 bid=Decimal(str(z[q,1]))
 f=sn[k]['m5'] if k>=0 else None
 veto=late_extension('up' if d>0 else 'down',bid,NS(**f) if f else None,chart.band_at(at,bid))
 print('swing early late check',iso(t),d,str(bid),veto,flush=True)
 filtered.append((t,0 if veto else d))
tr,op=follow(data,filtered,date(2025,11,2),b,None)
print('swing early late veto (close old, remain flat)',week_value(tr,op),flush=True)
for label,f,day in [('ATR8 day',atr,('00:00','20:30')),('ATR8 held',atr,None),('swing original',list(zip(sw.at,sw.v)),None),('swing slow only',slow,None)]:
 tr,op=follow(data,f,a if day else date(2025,11,2),b,day)
 print(label,'week value',week_value(tr,op),flush=True)
 if label.startswith('swing'):
  print(label,'earlier actual reversals',[x for x in tr if '2025-12-01'<=x['closed']<'2025-12-08'],flush=True)
