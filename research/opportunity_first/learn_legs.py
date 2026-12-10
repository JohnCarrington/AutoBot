from opportunity_research import *
from sklearn.tree import DecisionTreeClassifier, export_text
import numpy as np
NAMES=['change5','change10','change15','change30','change60','change120',
       'from30low','from30high','from60low','from60high','from120low','from120high',
       'from_day_start','from_day_low','from_day_high','local_hour','efficiency30','efficiency60']
def feats(rs,i,d):
 if i<24:return None
 if rs[i][0]-rs[i-24][0]!=timedelta(hours=2):return None
 xs=np.array([r[3]*d for r in rs[i-24:i+1]]);p=xs[-1]
 sl=[r[3]*d for r in rs[:i+1] if session(r)]
 if not sl:return None
 out=[p-xs[-1-k] for k in (1,2,3,6,12,24)]
 for k in (6,12,24):
  out.extend([p-min(xs[-1-k:]),max(xs[-1-k:])-p])
 out.extend([p-sl[0],p-min(sl),max(sl)-p,rs[i][0].hour+rs[i][0].minute/60])
 for k in (6,12):
  z=sum(abs(np.diff(xs[-1-k:])));out.append((p-xs[-1-k])/z if z else 0)
 return out
def data(fs):
 X=[];Y=[]
 for f in fs:
  rs=read(f)
  if len([r for r in rs if session(r)])<170:continue
  for i,r in enumerate(rs):
   if not session(r) or r[0].time()>=time(20,30):continue
   for d in (1,-1):
    x=feats(rs,i,d)
    if x is None:continue
    X.append(x);Y.append(future_label(rs,i,d))
 return np.array(X),np.array(Y)
def rplay(rs,model,threshold):
 pos=None;trades=[];prev=0
 for i,r in enumerate(rs):
  if not session(r):continue
  t=r[0].time();p=r[3]
  f=[feats(rs,i,d) for d in (1,-1)]
  if f[0] is None:continue
  probs=model.predict_proba(f)[:,1]
  buy,sell=probs
  nextd=1 if buy>=threshold and buy>sell else -1 if sell>=threshold and sell>buy else 0
  if pos:
   d,a,peak=pos;peak=max(peak,d*p)
   if t>=time(20,30) or peak-d*p>=12 or (nextd==-d and peak-d*p>=5):
    trades.append((d,a,i,payoff(rs,d,a,i)));pos=None
   else:pos=(d,a,peak)
  if not pos and t<time(20,30) and nextd and nextd!=prev:
   pos=(nextd,i,nextd*p)
  prev=nextd
 if pos:
  d,a,peak=pos;j=max(i for i,r in enumerate(rs) if session(r));trades.append((d,a,j,payoff(rs,d,a,j)))
 return trades
if __name__=='__main__':
 fs=sorted(glob.glob(str(DEVELOPMENT_DIR / '*.csv')));dev=fs[:5]
 X,Y=data(dev);m=DecisionTreeClassifier(max_depth=3,min_samples_leaf=40,random_state=0).fit(X,Y)
 print(export_text(m,feature_names=NAMES,show_weights=True))
 for th in [.4,.5,.6,.7]:
  selected=m.predict_proba(X)[:,1]>=th
  print('train threshold',th,'selected',sum(selected),'precision',Y[selected].mean() if sum(selected) else 0)
  ts=[t for f in dev for t in rplay(read(f),m,th)]
  print('train trades',len(ts),round(sum(t[-1] for t in ts),1))
