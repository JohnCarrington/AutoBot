"""Standalone historical opportunity imitation experiment; no runtime integration."""
import csv, os, statistics as st
from datetime import datetime,timedelta,time
from pathlib import Path
from zoneinfo import ZoneInfo
from collections import defaultdict
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import balanced_accuracy_score
UK=ZoneInfo('Europe/London')
ARCHIVE_DIR=Path(os.environ.get('OPPORTUNITY_ARCHIVE', 'data/archive'))

def read_all(folder):
 days=defaultdict(list)
 for path in sorted(Path(folder).glob('*.csv')):
  with open(path) as f:
   for r in csv.DictReader(f):
    t=(datetime.fromisoformat(r['timestamp'])+timedelta(minutes=5)).astimezone(UK)
    bid=float(r['close'])
    days[t.date()].append((t,bid,float(r['high']),float(r['low'])))
 for d,rs in days.items():
  days[d]=sorted(rs,key=lambda r:r[0].timestamp())
 return days

def oracle(prices,k,spread=.9):
 p=[(0,[]) for _ in prices]
 for _ in range(k):
  q=[];buy=sell=None
  for j,x in enumerate(prices):
   if j:
    i=j-1; base=p[i];a=prices[i]
    b=(base[0]-a-spread,base[1],i);s=(base[0]+a,base[1],i)
    if buy is None or b[0]>buy[0]:buy=b
    if sell is None or s[0]>sell[0]:sell=s
   best=q[-1] if q else (0,[])
   if j:
    for val,d,rec in [(buy[0]+x,1,buy),(sell[0]-x-spread,-1,sell)]:
     if val>best[0]:best=(val,rec[1]+[(d,rec[2],j)])
   q.append(best)
  p=q
 return p[-1]

def as_session(rs):
 return [i for i,r in enumerate(rs) if time(6)<=r[0].time()<=time(20,30)]

def features(rs,inds,j,prior):
 i=inds[j]; t,p,_,_=rs[i];x=[]
 for n in [1,2,3,6,12,24,48]:
  if i<n or (t-rs[i-n][0])!=timedelta(minutes=n*5):
   x.extend([np.nan]*4);continue
  rr=rs[i-n:i+1];delta=p-rr[0][1];h=max(r[2] for r in rr);l=min(r[3] for r in rr)
  effort=sum(abs(a[1]-b[1]) for a,b in zip(rr,rr[1:]))
  x.extend([delta,p-l,h-p,delta/effort if effort else 0])
 now=rs[inds[0]:i+1]
 x.extend([p-now[0][1],p-min(r[3] for r in now),max(r[2] for r in now)-p,(t.hour+t.minute/60),j])
 overnight=[r for r in rs[:inds[0]+1]]
 if overnight:x.extend([p-min(r[3] for r in overnight),max(r[2] for r in overnight)-p,p-overnight[0][1]])
 else:x.extend([np.nan]*3)
 if prior:
  h,l,c=prior
  x.extend([p-h,p-l,p-c,(h-l)])
 else:x.extend([np.nan]*4)
 return x

def dataset(folder,spread=.9):
 days=read_all(folder);out=[];prior=None
 for d,rs in sorted(days.items()):
  inds=as_session(rs)
  if len(inds)!=175 or len({rs[i][0].timestamp() for i in inds})!=175:continue
  prices=np.array([rs[i][1] for i in inds])
  val,legs=oracle(prices,4,spread)
  y=np.zeros(len(inds),dtype=int)
  for direction,a,b in legs:y[a:b]=direction
  X=np.array([features(rs,inds,j,prior) for j in range(len(inds))])
  out.append((d,prices,X,y,val,legs))
  prior=(max(rs[i][2] for i in inds),min(rs[i][3] for i in inds),prices[-1])
 return out

def replay(prices,prob,entry=.6,exit=.6,loss=20,spread=.9):
 pos=0;fill=0;trades=[];peak=None;last_exit=-1
 for i,(p,pp) in enumerate(zip(prices,prob)):
  d=-1 if pp[0]>=entry and pp[0]>pp[2] else 1 if pp[2]>=entry and pp[2]>pp[0] else 0
  if pos:
   peak=max(peak,pos*p)
   pnl=pos*(p-fill)-spread
   opp=pp[0] if pos==1 else pp[2]
   if i==len(prices)-1 or opp>=exit or pnl<=-loss:
    trades.append(pnl);pos=0;last_exit=i
  if not pos and i<len(prices)-1 and d and i>last_exit:
   pos=d;fill=p;peak=pos*p
 return trades

def score(group,probs,entry,exit,loss,spread=.9):
 ts=[replay(r[1],p,entry,exit,loss,spread) for r,p in zip(group,probs)]
 days=np.array([sum(t) for t in ts])
 return (sum(len(t) for t in ts),float(days.sum()),float(days.mean()),float((days>=100).mean()),float((days>0).mean()))
def main():
 data=dataset(ARCHIVE_DIR)
 print('complete days',len(data),flush=True)
 for year in [2024,2025]:
  g=[r for r in data if r[0].year==year];v=np.array([r[4] for r in g]);v3=np.array([oracle(r[1],3)[0] for r in g])
  print(year,len(g),'oracle3/4',round(v3.mean(),1),round(v.mean(),1),'median',round(np.median(v),1),'days >=100/199',int(sum(v>=100)),int(sum(v>=199)),flush=True)
 groups=[[r for r in data if r[0].year==2024],[r for r in data if r[0].year==2025 and r[0].month<=3],[r for r in data if r[0].year==2025 and r[0].month>=4]]
 tr,va,te=groups
 model=HistGradientBoostingClassifier(max_iter=100,max_leaf_nodes=15,min_samples_leaf=100,learning_rate=.08,random_state=7)
 model.fit(np.concatenate([r[2] for r in tr]),np.concatenate([r[3] for r in tr]))
 print('classes',model.classes_,flush=True)
 probs=[[model.predict_proba(r[2]) for r in g] for g in groups]
 print('balanced accuracy',[round(balanced_accuracy_score(np.concatenate([r[3] for r in g]),np.concatenate([p.argmax(axis=1)-1 for p in ps])),3) for g,ps in zip(groups,probs)],flush=True)
 options=[]
 for entry in [.5,.6,.7,.8]:
  for exit in [.5,.6,.7]:
   for loss in [15,25]:
    v=score(va,probs[1],entry,exit,loss)
    options.append((v[1],entry,exit,loss,v))
 print('calibration grid',len(options),flush=True)
 for item in sorted(options,reverse=True)[:5]:print(item,flush=True)
 best=max(options);_,a,b,c,_=best
 print('chosen',a,b,c,flush=True)
 for name,g,ps in zip(['train2024','calibration2025Q1','holdout2025AprDec'],groups,probs):
  print(name,len(g),score(g,ps,a,b,c),'oracle mean',round(st.mean(r[4] for r in g),1),flush=True)
  for spr in [0,1.5,2]:print('spread',spr,score(g,ps,a,b,c,spr),flush=True)
 # compare entry drift on each year, not chosen based on holdout
if __name__=='__main__': main()
