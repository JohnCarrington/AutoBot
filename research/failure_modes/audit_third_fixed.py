"""Local, matched replay of the approved native EMA B source. No production access."""
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from bisect import bisect_right
from types import SimpleNamespace as NS
import gzip,csv,json,os
from config.settings_loader import load_settings
from financial.seven.market import Settings,Switches,_Hours,Dollar
from prices.calendar import MarketHours,Boundaries
from prices.store import CandleStore
from prices.indicators import ema,macd,bollinger
from market_structure.htf import Live,StatMemoStore
from market_structure.context_assessment import ContextAssessment, context_line
from strategies.ema_pullback.strategy import HourlyTrendReader,EmaPullback
from structure_watch.classify import EST_UP,EST_DOWN
from analyser.market_state import StateTracker
from analyser.states import TREND
from analyser import context
from trading.movement_campaign import governing,m5_refusal,currency
from strategies.common import allowed,EMA_PULLBACK,SLOW_GRIND, stop_loss_pips, take_profit_pips, profit_lock
from strategies.slow_grind.strategy import SlowGrind
from trading.movement_campaign import record
from dataclasses import asdict
from levels.current import build
from levels.rules import PIVOT
ROOT=Path.cwd();U=timezone.utc
s0=load_settings(ROOT/'local_settings.toml',switches_from=ROOT/'deploy/rebuild_v115.env.example').for_pair('GBPUSD')
s=Settings(s0,_Hours(s0.market_hours),{'switches':Switches(s0.switches,{'ema_pullback_trend_only':True})})
hours=MarketHours(s.market_hours); bounds=Boundaries(s.candles,hours)
st=StatMemoStore(CandleStore(ROOT/'long_candles'/'GBPUSD',10000))
window_start=datetime.fromisoformat(os.environ.get('FAILURE_TEST_START','2025-12-01')).replace(tzinfo=U)
finish=window_start+timedelta(days=4,hours=22)
prefix=os.environ.get('FAILURE_PREFIX','third_week_fixed')
assert window_start.date().isoformat() =='2025-12-01'
week_start=hours.session(window_start)[0]; anchor=hours.session(week_start-timedelta(minutes=1))[0]
old=datetime(2025,10,26,tzinfo=U)
allm5=st.read_range('5m',old,finish); allh1=st.read_range('1h',old,finish)
closes={'GBPUSD':{tf:[(c.end,float((c.buy_close+c.sell_close)/2)) for c in st.read_range(tf,old,finish) if c.parts==c.expected_parts] for tf in ('1d','4h','1h')}}
dollar=Dollar(closes) # Real GBP/USD data only; no invented other pairs.
# The existing seven-pair assessment's published 48-bar compression calculation.
context.FEATURE_WINDOW=48
live=Live(anchor,settings=s,store=st,evidence=False)
a=ContextAssessment(s,hours)
for hc in allh1:
 if hc.end<=anchor:a.hour(hc)
print('H4 READY AT ANCHOR',a.h4.reading(),flush=True)
tracker=StateTracker(s,st,record=False)
tracker.advance(finish-timedelta(seconds=1))
state={f.candle.end:(ss,dr) for f,ss,dr,*_ in tracker.history}
print('NATIVE M5 STATE COUNT',len(state),'H1 WARMUP',sum(h.end<=week_start for h in allh1), 'M5 WARMUP',sum(c.end<=week_start for c in allm5),flush=True)
# The native trigger exporter uses 3 weeks of M5 warm-up.
cs=[c for c in allm5 if c.start>=week_start-timedelta(weeks=3)]
fast=ema(cs,'sell',s.ema_pullback.fast_ema_periods);slow=ema(cs,'sell',s.ema_pullback.slow_ema_periods)
ema100=ema(cs,'sell',s.analyser.direction_ema_periods)
hist=macd(allm5,'sell',s.indicators.macd_fast_periods,s.indicators.macd_slow_periods,s.indicators.macd_signal_periods)
sgema=ema(cs,'sell',s.slow_grind.ema_periods)
bands=bollinger(cs,'sell',s.indicators.bollinger_periods,s.indicators.bollinger_std_devs)
# All observed bid/ask quotes of the test week, no synthetic paths for it.
buckets=defaultdict(list)
for p in sorted(Path(os.environ.get('FAILURE_RAW_TICKS',str(ROOT.parent))).glob('GBPUSD_2025-1[12]-*.csv.gz')):
 with gzip.open(p,'rt') as f:
  for r in csv.DictReader(f):
   t=datetime.fromisoformat(r['timestamp']).replace(tzinfo=U)+timedelta(hours=5)
   if not week_start<=t<finish:continue
   b,ask=D(r['bid'])*10000,D(r['ask'])*10000
   if b<=ask:buckets[bounds.bucket('5m',t)[0]].append((t,b,ask))
hi={x.end:x for x in allh1}; ends=[x.end for x in allh1]
pb=EmaPullback(s,None);pb.live=True
sg=SlowGrind(s)
# Use the native precise tick entry machine. Preserve original detector rules and rolling 600 completed H1 candles.
outer={'buy':None,'sell':None}; armed={}; records=[]; last_h=-1
lastc=None; notes=[]; snapshots=[]
for n,c in enumerate(x for x in allm5 if x.start>=anchor):
 before=a.context()
 if c.start>=week_start:
  k=bisect_right(ends,c.start)
  if k!=last_h:
   pb.hourly=HourlyTrendReader(s,allh1[max(0,k-s.ema_pullback.hourly_history_candles):k]);last_h=k
  used=set()
  for t,b,ask in buckets[c.start]:
   band=bands.get(lastc.start) if lastc is not None else None
   line=fast.get(lastc.start) if lastc is not None else None
   # A conservative, observable instance of the user's band-to-stack description;
   # no additional numerical proximity threshold is assumed.
   if band is not None:
    if b>=band.upper:outer['buy']=(t,b,band.upper)
    if b<=band.lower:outer['sell']=(t,b,band.lower)
   prev_set={id(x) for x in pb.setups}
   candidates=[(EMA_PULLBACK,x) for x in pb.on_live_tick(t,b,120)]
   for w in sg.watch.values():
    if w.direction in used or w.ref is None or len(w.row)<sg.need:continue
    sell=w.direction=='sell'
    edge=min(sg._l(x) for x in w.row) if sell else max(sg._h(x) for x in w.row)
    if (b<edge if sell else b>edge):
     used.add(w.direction)
     candidates.append((SLOW_GRIND,NS(time=t,direction=w.direction,entry_price=edge,steps=[f'first quote beyond pause {edge}'])))

   for setup in pb.setups:
    if id(setup) not in prev_set and setup.armed_at==t:
     armed[(setup.direction,t.replace(microsecond=0))]=outer[setup.direction]
   if line is not None:
    if b<=line:outer['buy']=None
    if b>=line:outer['sell']=None
   for strategy,x in candidates:
    if not (window_start<=x.time and 6<=x.time.hour<=20 and (x.time.hour<20 or x.time.minute<30)):continue
    d='up' if x.direction=='buy' else 'down'
    arm=datetime.fromisoformat(x.context['intrabar']['armed_utc'].replace('Z','+00:00')) if strategy==EMA_PULLBACK else None
    evidence=armed.get((x.direction,arm))
    ms=state.get(lastc.end) if lastc else None
    mstate=NS(state=ms[0],direction=ms[1]) if ms else NS(state='unknown',direction='none')
    pivot=next((lv.price for lv in build(s,st,c.start).levels if lv.type==PIVOT),None)
    why,rule=allowed(s,strategy,x.direction,x.entry_price,mstate,pivot,ema100.get(lastc.start) if lastc else None,x.time)
    gm,no=governing(before,d);loc=m5_refusal(before,d)
    cb=dollar.says('GBPUSD',d,x.time);cc=currency('usd_breadth',d,cb,None)
    actual_entry=ask if d=='up' else b
    rr=a.fix_b_room(x.direction,actual_entry,b,t)
    movement=record(a,before,d,gm,actual_entry,t)
    obs=a.obstacle(d,actual_entry)
    hr=pb.hourly.at(t)
    hourly_recheck=hr.qualified and hr.direction==x.direction
    band_h=a.chart.band_at(t,b)
    r={'obstacle':obs,'hourly_recheck':hourly_recheck,'strategy':strategy,'stop':stop_loss_pips(s,strategy),'target':take_profit_pips(s,strategy),'lock':profit_lock(s,strategy),'room':rr,'movement':movement,'m5_fact':asdict(before.m5) if before.m5 else None,'hourly_band':asdict(band_h) if band_h else None,'bid':b,'ask':ask,'time':x.time.isoformat(),'direction':x.direction,'trigger':str(x.entry_price),'native_m5_state':ms,
       'native_allowed':not why,'native_refusals':why,'outer_band':None if evidence is None else [str(z) for z in evidence],
       'hourly_state':before.hourly_state,'h1':None if before.h1_move is None else [before.h1_move.direction,before.h1_move.state,before.h1_move.why],
       'h4':before.h4,'h4_phase':None if before.h4_move is None else [before.h4_move.direction,before.h4_move.state],
       'm5_phase':before.m5_phase,'governing':None if gm is None else [gm.scale,gm.direction,gm.state,gm.why],
       'governing_refusal':no,'local_refusal':loc,'ready':before.ready,'not_ready':before.reasons,
       'currency_reading':cb,'currency_refusal':cc,
       'lifecycle_notes':a.life.notes[-4:],
       'steps':x.steps}
    records.append(r);print('SIGNAL',json.dumps(r,default=str),flush=True)
    (ROOT/f'{prefix}_audit.json').write_text(json.dumps(records,indent=2,default=str))
  pb.on_candle(c,fast.get(c.start),slow.get(c.start))
  sg.on_candle(c,sgema.get(c.start))
 live.step(c)
 row=context_line(live,c,s.chart.price)
 a.candle(c,row,hist[c.start].histogram if c.start in hist else None)
 if c.end in hi:a.hour(hi[c.end])
 lastc=c
 if c.end>=window_start:
  cc=a.context(); snapshots.append({'time':c.end,'close':cc.close,'phase':cc.m5_phase,'m5':asdict(cc.m5) if cc.m5 else None,
    'stops':dict(cc.m5_refused),'h1':asdict(cc.h1_move) if cc.h1_move else None,'h4':asdict(cc.h4_move) if cc.h4_move else None,
    'ready':cc.ready,'hourly_state':cc.hourly_state,'protected':dict(cc.protected),'relation_up':cc.relation('up'),
    'h1_band':asdict(hb) if (hb:=a.chart.band_at(c.end,cc.close)) else None})
 if n%288==0:print('PROGRESS',n,c.end.isoformat(), 'ready',a.context().ready,flush=True)
(ROOT/f'{prefix}_audit.json').write_text(json.dumps(records,indent=2,default=str))
(ROOT/f'{prefix}_snapshots.json').write_text(json.dumps(snapshots,indent=2,default=str))
print('FINISHED',len(records),flush=True)
