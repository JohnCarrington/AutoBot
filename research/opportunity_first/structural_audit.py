from opportunity_research import *
def level_map(rs,i,prior):
    t=rs[i][0]; now=rs[i][3]
    levels={}
    intraday=[r for r in rs[:i+1] if r[0].date()==t.date() and r[0].time()<=time(6)]
    if intraday:
        levels['overnight high']=max(r[4] for r in intraday)
        levels['overnight low']=min(r[5] for r in intraday)
    if i>=48 and rs[i][0]-rs[i-48][0]==timedelta(hours=4):
        levels['4h high']=max(r[4] for r in rs[i-48:i])
        levels['4h low']=min(r[5] for r in rs[i-48:i])
    if prior:
        h=max(r[4] for r in prior); l=min(r[5] for r in prior); c=prior[-1][3]
        p=(h+l+c)/3
        levels.update({'prev high':h,'prev low':l,'pivot':p,'R1':2*p-l,'S1':2*p-h,'R2':p+h-l,'S2':p-h+l})
    return levels
def getprior(rows,prev):
    d=next(r[0].date() for r in rows if session(r))
    # Previous available trading day's bars; exclude incomplete Sunday sessions.
    dd=defaultdict(list)
    for r in prev:
        if r[0].date()<d:dd[r[0].date()].append(r)
    days=[x for x,v in dd.items() if len(v)>=260]
    return dd[max(days)] if days else None
def audit(files):
    history=[]; total=defaultdict(lambda:[0,0]);legstats=defaultdict(lambda:[0,0]);matches=[]
    for f in files:
        rs=read(f); inds=[i for i,r in enumerate(rs) if session(r)]
        pr=getprior(rs,history) if inds else None
        if len(inds)==175:
            ss=[rs[i] for i in inds]; val,legs=oracle(ss)
            for d,a,b in legs:
                if payoff(ss,d,a,b)<20:continue
                i=inds[a];levels=level_map(rs,i,pr)
                near=[(n,abs(rs[i][3]-p)) for n,p in levels.items() if abs(rs[i][3]-p)<=3]
                legstats['near any'][1]+=1;legstats['near any'][0]+=bool(near)
                for n,dist in near:legstats[n][0]+=1
                matches.append((rs[i][0].strftime('%m-%d %H:%M'),round(payoff(ss,d,a,b),1),[n for n,_ in near]))
            for i in inds[:-1]:
                levels=level_map(rs,i,pr)
                near=any(abs(rs[i][3]-p)<=3 for p in levels.values())
                # Compare base and all candidate events conditional on contemporaneous level proximity.
                for d in (1,-1):
                    y=future_label(rs,i,d)
                    for n in {'all'}|events(rs,i,d):
                        key=n+('/near' if near else '/far');total[key][0]+=y;total[key][1]+=1
        history.extend(rs)
    print(dict(legstats),dict(total))
    for m in matches:print(m)
if __name__=='__main__':
 fs=sorted(glob.glob(str(DEVELOPMENT_DIR / '*.csv')))
 print('September');audit(fs)
 print('March');audit(sorted(glob.glob(str(HOLDOUT_DIR / '2026-03-*.csv'))))
