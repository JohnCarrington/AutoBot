from broad_research import *
from sklearn.ensemble import HistGradientBoostingRegressor
# Label a *realizable fixed horizon* return, not hindsight selected oracle direction.
# Horizon 60,180 minutes. Fits 2024 only, chooses entries on Q1 2025, tests Q2-Q4.
def actual_return(r,n):
 p=r[1]
 return np.array([p[min(i+n,len(p)-1)]-x for i,x in enumerate(p)])
def trade(p,est,horizon,threshold,loss=15,spread=.9):
 pos=0;at=0;tr=[]
 for i,x in enumerate(p):
  if pos:
   pnl=pos*(x-p[at])-spread
   if i==len(p)-1 or i-at>=horizon or pnl<=-loss or pos*est[i]<-threshold:
    tr.append(pnl);pos=0
    continue
  if i<len(p)-1 and abs(est[i])>=threshold:
   pos=1 if est[i]>0 else -1;at=i
 return tr
def calc(g,pred,h,th,loss=15,spread=.9):
 ts=[trade(r[1],p,h,th,loss,spread) for r,p in zip(g,pred)]
 totals=np.array([sum(t) for t in ts])
 return sum(len(t) for t in ts),round(sum(totals),1),round(totals.mean(),2),int(sum(totals>=100))
def main():
 data=dataset(ARCHIVE_DIR)
 tr=[r for r in data if r[0].year==2024];va=[r for r in data if r[0].year==2025 and r[0].month<=3];te=[r for r in data if r[0].year==2025 and r[0].month>=4]
 for h in [12,36]:
  X=np.concatenate([r[2] for r in tr]);Y=np.concatenate([actual_return(r,h) for r in tr])
  m=HistGradientBoostingRegressor(max_iter=100,max_leaf_nodes=15,min_samples_leaf=100,learning_rate=.08,random_state=7).fit(X,Y)
  pr=[m.predict(r[2]) for r in tr];pv=[m.predict(r[2]) for r in va];pt=[m.predict(r[2]) for r in te]
  choices=[(calc(va,pv,h,th)[1],th) for th in (2,4,6,8,10)]
  print('horizon',h,'calibration',choices,flush=True)
  v,th=max(choices)
  print('selected',th,'train',calc(tr,pr,h,th),'cal',calc(va,pv,h,th),'holdout',calc(te,pt,h,th),'holdout no spread',calc(te,pt,h,th,spread=0),flush=True)
if __name__=='__main__':main()
