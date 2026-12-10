from datetime import date,datetime,timedelta,time
import glob,json,os,statistics
from opportunity_research import read,session,oracle,payoff,DEVELOPMENT_DIR,HOLDOUT_DIR
from collections import defaultdict
from pathlib import Path
from zoneinfo import ZoneInfo
UK=ZoneInfo('Europe/London')
def ceiling(rs,k,events,before,after):
 if not events or before is None:return oracle(rs,k)[0]
 windows=[(t-timedelta(minutes=before),t+timedelta(minutes=after)) for t in events]
 blocks=[];cur=[]
 for r in rs:
  if any(a<r[0]<b for a,b in windows):
   if cur:blocks.append(cur);cur=[]
  else:
   # A 5-minute blackout may have zero interior sample points; still split
   # so holdings cannot cross from the permitted start quote to the end quote.
   if cur and any(cur[-1][0]<=a and r[0]>=b for a,b in windows):
    blocks.append(cur);cur=[]
   cur.append(r)
 if cur:blocks.append(cur)
 vals=[0]*(k+1)
 for block in blocks:
  ov=[0]+[oracle(block,i)[0] for i in range(1,k+1)]
  vals=[max(vals[j]+ov[i-j] for j in range(i+1)) for i in range(k+1)]
 return vals[-1]
def reaction(rs,events,wait,trail=12):
 ts=[];prev_end=-1
 for n,t in enumerate(events):
  # At least wait full minutes after release. No actual/forecast direction used.
  idx=next((i for i,r in enumerate(rs) if r[0]>=t+timedelta(minutes=wait)),None)
  base=next((i for i in range(len(rs)-1,-1,-1) if rs[i][0]<=t),None)
  if idx is None or base is None or idx<=prev_end or idx>=len(rs)-1:continue
  move=rs[idx][3]-rs[base][3]
  if abs(move)<2:continue
  d=1 if move>0 else -1;peak=d*rs[idx][3]
  end_time=min(rs[-1][0],rs[idx][0]+timedelta(hours=2),events[n+1] if n+1<len(events) else rs[-1][0])
  if end_time<=rs[idx][0]:continue
  for j in range(idx+1,len(rs)):
   p=d*rs[j][3];peak=max(peak,p)
   if peak-p>=trail or rs[j][0]>=end_time or j==len(rs)-1:
    ts.append((idx,j,d,payoff(rs,d,idx,j)));prev_end=j;break
 return ts
def main():
 cal=defaultdict(set);covered=set()
 for n in json.load(open(os.environ.get('OPPORTUNITY_CALENDAR', 'news_march_july_sept.json'))):
  t=datetime.fromisoformat(n['time_utc']).astimezone(UK);covered.add(t.date())
  if n['tier']=='BIG':cal[t.date()].add(t)
 groups=[('March assumed',glob.glob(str(HOLDOUT_DIR / '2026-03*.csv'))),('July assumed',glob.glob(str(Path(os.environ.get('OPPORTUNITY_JULY','data/july')) / '*.csv'))),('September recorded',glob.glob(str(DEVELOPMENT_DIR / '*.csv')))]
 for name,files in groups:
  data=[]
  for f in sorted(files):
   rs=[r for r in read(f) if session(r)]
   if len(rs)!=175:continue
   es=sorted(t for t in cal[rs[0][0].date()] if rs[0][0]<=t<=rs[-1][0])
   if es:data.append((rs,es))
  print(name,len(data),'BIG days',sum(len(e) for _,e in data))
  for before,after in [(15,30),(5,5),(0,5),(0,15),(None,None)]:
   print('policy',before,after,round(sum(ceiling(r,4,e,before,after) for r,e in data),1))
  for wait in [5,15,30]:
   t=[v for r,e in data for v in reaction(r,e,wait)]
   print('reaction',wait,len(t),round(sum(x[-1] for x in t),1),[round(x[-1],1) for x in t])
if __name__=='__main__':main()
