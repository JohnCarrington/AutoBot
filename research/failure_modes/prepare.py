from pathlib import Path
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from collections import defaultdict
import gzip,csv,json,os
from config.settings_loader import load_settings
from financial.seven.market import Settings,Switches,_Hours
from prices.calendar import MarketHours,Boundaries
from prices.store import CandleStore
from prices.model import Candle,build_from
from market_structure.h4_direction import H4Direction,four_hours
ROOT=Path.cwd();U=timezone.utc
cfg=ROOT/'local_settings.toml'
cfg.write_text((ROOT/'config/settings.toml').read_text().replace('/opt/autobot/',str(ROOT/'sandbox')+'/'))
s0=load_settings(cfg,switches_from=ROOT/'deploy/rebuild_v115.env.example').for_pair('GBPUSD')
s=Settings(s0,_Hours(s0.market_hours),{'switches':Switches(s0.switches,{'ema_pullback_trend_only':True})})
hours=MarketHours(s.market_hours); bounds=Boundaries(s.candles,hours)
m5=[];count=0;last=None; v=None
def seal(t,v):
 if v:
  m5.append(Candle('5m',t,t+timedelta(minutes=5),*v))
for path in sorted(Path(os.environ.get('FAILURE_RAW_TICKS',str(ROOT.parent))).glob('GBPUSD_2025-*.csv.gz')):
 with gzip.open(path,'rt') as f:
  for r in csv.DictReader(f):
   t=datetime.fromisoformat(r['timestamp']).replace(tzinfo=U)+timedelta(hours=5)
   c=t.replace(minute=t.minute//5*5,second=0,microsecond=0)
   if c!=last:
    seal(last,v);last=c;v=None
   b,a=D(r['bid'])*10000,D(r['ask'])*10000
   if b>a or not hours.is_open(t):continue
   count+=1
   if v is None:v=[a,a,a,a,b,b,b,b]
   else:
    v[1]=max(v[1],a);v[2]=min(v[2],a);v[3]=a;v[5]=max(v[5],b);v[6]=min(v[6],b);v[7]=b
seal(last,v)
st=CandleStore(ROOT/'long_candles'/'GBPUSD',10000)
allbars={'5m':m5}
for tf in ('1h','4h','1d','1w'):
 groups=defaultdict(list)
 for c in m5:groups[bounds.bucket(tf,c.start)].append(c)
 allbars[tf]=[build_from(tf,a,b,v,bounds.expected_parts(a,b)) for (a,b),v in sorted(groups.items()) if b<=m5[-1].end]
for tf,bars in allbars.items():
 ds=defaultdict(list)
 for c in bars:ds[c.start.date()].append(c)
 for day,v in ds.items():st._write_day(tf,day,v)
before=datetime(2025,12,8,tzinfo=U)
h4=H4Direction('sell');h4.feed(four_hours(allbars['1h'],'sell',hours.open_slots,before))
meta={'tick_count':count,'bars':{k:len(v) for k,v in allbars.items()},'first':str(m5[0].start),'last':str(m5[-1].end),'h1_warmup':sum(c.end<=before for c in allbars['1h']),'h4_at_test_start':h4.reading()}
print(meta,flush=True);(ROOT/'long_data_meta.json').write_text(json.dumps(meta,indent=2))
