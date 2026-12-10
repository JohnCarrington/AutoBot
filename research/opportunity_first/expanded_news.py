"""Repeat the unchanged news-reaction experiment on complete 2026 live OHLC.
All costs are modelled, not observed. Previously studied months are not blind."""
import argparse,json
from pathlib import Path
from datetime import datetime
from collections import defaultdict
from opportunity_research import read,session
from news_policy_research import reaction,ceiling,UK
def main():
    p=argparse.ArgumentParser();p.add_argument('--live',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    calendar=defaultdict(set)
    for n in json.loads(Path(__file__).with_name('news_march_july_sept.json').read_text()):
        if n['tier']=='BIG':
            t=datetime.fromisoformat(n['time_utc']).astimezone(UK);calendar[t.date()].add(t)
    data=defaultdict(list)
    for f in sorted(Path(a.live).glob('*.csv')):
        rs=[r for r in read(f) if session(r)]
        if len(rs)!=175 or len({r[0].timestamp() for r in rs})!=175:continue
        d=rs[0][0].date()
        es=sorted(t for t in calendar[d] if rs[0][0]<=t<=rs[-1][0])
        if es:data[d.month].append((d,rs,es))
    out={}
    for month,ds in sorted(data.items()):
        z={'days':[str(d) for d,_,_ in ds],'events':sum(len(es) for _,_,es in ds),'reaction':{},'ceilings':{}}
        for wait in (5,15,30):
            ts=[(str(d),t[-1]) for d,rs,es in ds for t in reaction(rs,es,wait)]
            z['reaction'][wait]={'trades':len(ts),'net':round(sum(v for _,v in ts),1),'per_trade':[(d,round(v,2)) for d,v in ts]}
        for before,after in [(15,30),(5,5),(0,5),(None,None)]:
            z['ceilings'][f'{before}/{after}']=round(sum(ceiling(rs,4,es,before,after) for _,rs,es in ds),1)
        out[month]=z
    print(json.dumps(out,indent=2))
    Path(a.output).write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':main()
