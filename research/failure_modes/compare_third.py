"""Read-only matched comparison using native triggers and repo's original research simulator.
Candidate late-entry veto: contraction + already beyond live hourly outer band;
not an assertion of exhaustion, no new tuned numeric threshold. Test only."""
from research.profitability.sim import Cfg,run,stats
from types import SimpleNamespace as NS
from datetime import datetime,date,timedelta,timezone
from pathlib import Path
import csv,gzip,json,os,numpy as np
from decimal import Decimal as D
from research.failure_modes.admission import late_extension, countertrend_room
start=date.fromisoformat(os.environ.get('FAILURE_TEST_START','2025-12-01'));end=start+timedelta(days=5)
assert start.isoformat()=='2025-12-01'
prefix=os.environ.get('FAILURE_PREFIX','third_week_before')
rows=json.loads(Path(f'{prefix}_audit.json').read_text())
ticks=[]
for path in sorted(Path(os.environ.get('FAILURE_RAW_TICKS','..')).glob('GBPUSD_2025-12-*.csv.gz')):
 with gzip.open(path,'rt') as f:
  for r in csv.DictReader(f):
   t=datetime.fromisoformat(r['timestamp']).replace(tzinfo=timezone.utc)+timedelta(hours=5)
   b,a=float(r['bid'])*10000,float(r['ask'])*10000
   if b<=a:ticks.append([t.timestamp(),b,a])
z=np.asarray(ticks)
news=json.load(open('research/profitability/results/news.json' if Path('research/profitability/results/news.json').exists() else 'research/profitability/news.json'))
data=NS(ticks=lambda a,b:(z[:,0],z[:,1],z[:,2]),nt=np.array([a for a,_ in news]))
def lifecycle(r):
 return r['ready'] and not r['governing_refusal'] and not r['local_refusal']
def own_life(r):
 return r['ready'] and not r['local_refusal']
def room(r):
 return countertrend_room(r['movement']['relation'],r['room']['room'],r['stop'])
def late(r):
 f=r['m5_fact'];b=r['hourly_band'];d='up' if r['direction']=='buy' else 'down'
 return late_extension(d,r['bid'],NS(**f) if f else None,NS(**b) if b else None)
def no_consolidation(r):return r['native_m5_state'][0]!='consolidation'
variants=[('EMA native', 'EMA pullback',lambda r:True),
 ('EMA prior B','EMA pullback',lifecycle),
 ('EMA own lifecycle + Fix B','EMA pullback',lambda r:own_life(r) and room(r)),
 ('EMA own lifecycle + Fix B + late veto','EMA pullback',lambda r:own_life(r) and room(r) and not late(r)),
 ('EMA prior B + late veto','EMA pullback',lambda r:lifecycle(r) and not late(r)),
 ('SG native','slow grind',lambda r:True),
 ('SG no consolidation','slow grind',no_consolidation),
 ('SG historical D1 confirmed trend','slow grind',lambda r:r['native_m5_state']==['trend','up' if r['direction']=='buy' else 'down']),
 ('SG historical D1 + Fix B','slow grind',lambda r:r['native_m5_state']==['trend','up' if r['direction']=='buy' else 'down'] and room(r)),
 ('SG D1 + own lifecycle + Fix B','slow grind',lambda r:r['native_m5_state']==['trend','up' if r['direction']=='buy' else 'down'] and own_life(r) and room(r)),
 ('SG own lifecycle + Fix B','slow grind',lambda r:no_consolidation(r) and own_life(r) and room(r)),
 ('SG own lifecycle + Fix B + late veto','slow grind',lambda r:no_consolidation(r) and own_life(r) and room(r) and not late(r))]
out={}
for label,strategy,pred in variants:
 entries=[];seen=set();src=2 if strategy=='EMA pullback' else 0
 for r in rows:
  if r['strategy']!=strategy:continue
  t=datetime.fromisoformat(r['time']).timestamp();d=1 if r['direction']=='buy' else -1
  k=(t,d) # MovementRuntime uses pair/name/native/direction/time; consume the first signal, even if refused later
  if k in seen:continue
  seen.add(k)
  if not r['native_allowed'] or not pred(r):continue
  if strategy=='EMA pullback' and not r['hourly_recheck']:continue
  entries.append([t,src,d,float(r['trigger']),r['stop'],r['target'],*(r['lock'] or [np.nan,np.nan])])
 data.trig=np.asarray(entries).reshape(-1,8)
 c=Cfg(source='EMA_B' if src==2 else 'SG',news=True)
 tr,ref=run(data,c,start,end)
 out[label]={'signals':len(entries),'stats':stats(tr),'refusals':ref,'trades':tr}
 print(label,len(entries),stats(tr),ref)
 for t in tr:print(t['opened'],t['side'],t['pips'],t['why'],t['mfe'])
Path(f'{prefix}_results.json').write_text(json.dumps(out,indent=2))
print('calendar for period',[(datetime.fromtimestamp(t,timezone.utc).isoformat(),n) for t,n in news if datetime.combine(start,datetime.min.time(),tzinfo=timezone.utc).timestamp()<=t<datetime.combine(end,datetime.min.time(),tzinfo=timezone.utc).timestamp()])
