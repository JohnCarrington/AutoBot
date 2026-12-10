"""Candidate-specific learned discriminator: reverse-engineered target starts
vs lookalikes, no future inputs at decision time. An offline diagnostic."""
import argparse,csv,json
from pathlib import Path
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from target_100_recognition import candidate,measures,first_passage,unlimited
from movement_engines import load,W,N,stats,replay

def features(p,i,d,kind):
    q=p[:W+i+1]*d;z=q[-1];f=[i,kind]
    for n in (1,2,3,6,12,24):
        a=q[-n-1:];diff=np.diff(a)
        eff=np.abs(diff).sum()
        f.extend([z-a[0],z-a.min(),a.max()-z,a.max()-a.min(),eff,
                  (z-a[0])/eff if eff else 0,
                  np.mean(diff>0),np.std(diff),np.max(diff),np.min(diff)])
    day=q[W:]
    f.extend([z-day[0],z-day.min(),day.max()-z,day.max()-day.min()])
    return f

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--archive',required=True);ap.add_argument('--live',required=True);ap.add_argument('--census',required=True);ap.add_argument('--output',required=True);a=ap.parse_args()
    da,x=load(a.archive);db,y=load(a.live);dates=da+db;p=np.concatenate([x,y]);q=p[:,W:]
    by={str(d):[] for d in dates}
    for r in csv.DictReader(open(Path(a.census)/'target100_legs.csv')):
        by[r['date']].append((int(r['direction']),int(r['start_bar']),int(r['end_bar']),float(r['pips'])))
    alllegs=[by[str(d)] for d in dates]
    selected=json.loads((Path(a.census)/'recognition.json').read_text())['selected']
    tr=candidate(p,'turn',*selected['turn']);co=candidate(p,'compression',*selected['compression'])
    s=np.where(tr!=0,tr,co)
    X=[];Y=[];meta=[]
    for j,i in zip(*np.nonzero(s)):
        d=s[j,i];kind=int(tr[j,i]!=0)
        X.append(features(p[j],i,d,kind));meta.append((j,i))
        Y.append(any(d==dd and st<=i<=min(st+3,end-1) for dd,st,end,_ in alllegs[j]))
    X=np.asarray(X);Y=np.asarray(Y);meta=np.asarray(meta)
    groups={'train':np.array([d.year==2024 and d.month<=6 for d in dates]),
            'calibration':np.array([d.year==2024 and d.month>=7 for d in dates]),
            '2025':np.array([d.year==2025 for d in dates]),
            '2026':np.array([d.year==2026 for d in dates])}
    train=groups['train'][meta[:,0]]
    model=HistGradientBoostingClassifier(max_iter=80,max_leaf_nodes=9,min_samples_leaf=80,l2_regularization=2,random_state=8)
    model.fit(X[train],Y[train]);prob=model.predict_proba(X)[:,1]
    def signals(th):
        ss=np.zeros_like(s)
        ind=meta[prob>=th];ss[ind[:,0],ind[:,1]]=s[ind[:,0],ind[:,1]]
        return ss
    cal=groups['calibration'];ls=[l for l,b in zip(alllegs,cal) if b]
    grid=[.05,.075,.1,.125,.15,.2,.25,.3,.4]
    opts=[(measures(q[cal],signals(t)[cal],ls),t) for t in grid];z,threshold=max(opts,key=lambda a:a[0]['f1'])
    ss=signals(threshold)
    res={'threshold':threshold,'calibration_grid':[{**m,'threshold':t} for m,t in opts],'groups':{}}
    for name,m in groups.items():
        ls=[l for l,b in zip(alllegs,m) if b]
        z=measures(q[m],ss[m],ls);z['first_passage']=first_passage(q[m],ss[m])
        vals=[unlimited(x,v) for x,v in zip(q[m],ss[m])]
        z['oracle_no_cap']={'avg':round(float(np.mean(vals)),2),'days100':int(sum(v>=100 for v in vals))}
        z['replay_trail8']=stats(*replay(q[m],ss[m],8,8,36));z['replay_trail16']=stats(*replay(q[m],ss[m],16,16,72))
        res['groups'][name]=z;print(name,z,flush=True)
    print('threshold',threshold)
    Path(a.output).write_text(json.dumps(res,indent=2)+'\n')
if __name__=='__main__':main()
