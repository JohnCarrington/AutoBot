import csv, json, math, statistics as st, glob
from datetime import datetime, timedelta, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from collections import defaultdict
UK=ZoneInfo('Europe/London')
def rows(path, minutes):
 with open(path) as f:
  return [(datetime.fromisoformat(r['timestamp']).astimezone(UK)+timedelta(minutes=minutes),float(r['bid_close']),float(r['ask_close']), (float(r['bid_close'])+float(r['ask_close']))/2, (float(r['bid_high'])+float(r['ask_high']))/2,(float(r['bid_low'])+float(r['ask_low']))/2) for r in csv.DictReader(f)]
def intraday(rs):return [r for r in rs if time(6)<=r[0].time()<=time(20,30)]
def payoff(r,d,i,j):return r[j][1]-r[i][2] if d==1 else r[i][1]-r[j][2]
def oracle(rs,k):
 p=[(0,[]) for r in rs]
 for _ in range(k):
  new=[];bu=se=None
  for j,r in enumerate(rs):
   if j:
    i=j-1;cp,ts=p[i];b=cp-rs[i][2];s=cp+rs[i][1]
    if bu is None or b>bu[0]:bu=(b,ts,i)
    if se is None or s>se[0]:se=(s,ts,i)
   best=new[-1] if new else (0,[])
   if j:
    for val,d,rec in ((bu[0]+r[1],1,bu),(se[0]-r[2],-1,se)):
     if val>best[0]:best=(val,rec[1]+[(d,rec[2],j)])
   new.append(best)
  p=new
 return p[-1]
def news_at(path):
 return [(datetime.fromisoformat(n['time_utc']).astimezone(UK),n['event'],n['tier']) for n in json.load(open(path))]
def fmt(rs,d,a,b,news):
 s=rs[a][0];e=rs[b][0];n=[(t.strftime('%H:%M'),nm,tier) for t,nm,tier in news if t.date()==s.date() and abs((s-t).total_seconds())<=15*60]
 after=[(k,round(payoff(rs,d,a,min(a+k,b)),1)) for k in [1,3,5,10]]
 peak=d*rs[a][3];dd=0
 for r in rs[a:b+1]:peak=max(peak,d*r[3]);dd=max(dd,peak-d*r[3])
 return s.strftime('%m-%d %H:%M'),e.strftime('%H:%M'),'BUY' if d==1 else 'SELL',round(payoff(rs,d,a,b),1),round(dd,1),after,n
def events(rs,i,threshold):
 # Candidate opposite excursion after recent 10-minute low/high (midpoint)
 if i<10:return []
 out=[]
 for d in (1,-1):
  p=d*rs[i][3];hist=[d*r[3] for r in rs[i-10:i]]
  low=min(hist)
  if p-low>=threshold and hist[-1]-low<threshold and low<=hist[0]-threshold:out.append(d)
 return out
def label(rs,d,i):
 for j in range(i+1,min(len(rs),i+361)):
  p=payoff(rs,d,i,j)
  if p>=20:return 1
  if p<=-8:return 0
 return 0
