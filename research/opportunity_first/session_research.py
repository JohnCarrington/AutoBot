from opportunity_research import *
def session_replay(rs):
    """One opening-drive decision per 06:00/10:00/14:00 observation period,
    plus sudden >=10 pip displacements. Range fixed after first 15 minutes.
    New sessions observe again; do not mechanically close an existing winner.
    """
    trades=[];pos=None;anchor=None;low=high=None;used=False
    for i,r in enumerate(rs):
        if not session(r):continue
        tm=r[0].time();p=r[3];h=r[4];l=r[5]
        a=14 if tm>=time(14) else 10 if tm>=time(10) else 6
        if a!=anchor:
            anchor=a;high=low=p;used=False
        early=(tm.hour==a and tm.minute<=15)
        if early:high=max(high,h);low=min(low,l)
        direction=0;delta=p-rs[i-1][3] if i else 0
        if not early and not used:
            direction=1 if p>high else -1 if p<low else 0
        impulse=1 if delta>=10 else -1 if delta<=-10 else 0
        if impulse:direction=impulse
        if pos:
            d,j,peak,kind=pos
            peak=max(peak,d*p)
            # 15-minute range failure / sustained move monitored across sessions.
            if tm>=time(20,30) or peak-d*p>=12 or (impulse==-d):
                trades.append((j,i,d,payoff(rs,d,j,i),kind));pos=None
            else:pos=(d,j,peak,kind)
        if not pos and tm<time(20,30) and direction:
            pos=(direction,i,direction*p,'shock' if impulse else 'opening drive')
            used=True
        elif direction and pos:used=True
    return trades
if __name__=='__main__':
 for group,fs in [('dev',sorted(glob.glob(str(DEVELOPMENT_DIR / '*.csv')))[:5]),('comparison',sorted(glob.glob(str(DEVELOPMENT_DIR / '*.csv')))[5:]),('25 Sep',glob.glob(str(HOLDOUT_DIR / '*minute_bidask.csv'))),('March',sorted(glob.glob(str(HOLDOUT_DIR / '2026-03*.csv'))))]:
  v=[]
  for f in fs:
   rs=read(f)
   if len([r for r in rs if session(r)])!=175:continue
   ts=session_replay(rs);v.append((Path(f).name[:10],len(ts),round(sum(t[3] for t in ts),1)))
  print(group,sum(x[1] for x in v),round(sum(x[2] for x in v),1),v)
