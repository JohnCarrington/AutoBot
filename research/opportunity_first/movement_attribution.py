"""Diagnostic (not a strategy): attribute hindsight opportunity lost to
confirmation latency and the causal signal families. Also test an independent
causal directional-change benchmark, selected only on 2024."""
import argparse,json
from pathlib import Path
import numpy as np
from movement_engines import load,movement_signals,entry_ceiling,stats,W,oracle

def benchmark(x,threshold,cost=.9,delay=0):
    """Directional change from running extremes; flip on confirmed counter move.
    Always flat at the end, starts flat, no future extrema. Same-close reverse
    pays both round-trip costs. Delay applies to all order signals."""
    ds=[];alltr=[]
    for p in x:
        hi=lo=p[0];state=0;desired=np.zeros(len(p),np.int8)
        for i,v in enumerate(p):
            if state==0:
                hi=max(hi,v);lo=min(lo,v)
                if v-lo>=threshold:state=1;hi=v
                elif hi-v>=threshold:state=-1;lo=v
            elif state==1:
                hi=max(hi,v)
                if hi-v>=threshold:state=-1;lo=v
            else:
                lo=min(lo,v)
                if v-lo>=threshold:state=1;hi=v
            desired[i]=state
        trades=[];pos=0;a=0;peak=0
        for i,v in enumerate(p):
            d=desired[i-delay] if i>=delay and i<len(p)-1 else 0
            if pos:
                move=pos*(v-p[a]);peak=max(peak,move)
                if d!=pos:
                    trades.append((a,i,pos,move-cost,peak-cost));pos=0
            if d and not pos:pos=int(d);a=i;peak=0
        alltr.append(trades);ds.append(sum(t[3] for t in trades))
    return np.asarray(ds),alltr

def lag_diagnostic(x,s):
    out={'legs':0,'oracle_pips':0,'entry_delay':{str(k):0. for k in (1,3,6)},
         'confirm_pips':{str(k):0. for k in (2,5,10,15)},
         'families':{k:{'match15':0,'match30':0,'any_match':0,'remaining':0.} for k in [*s,'union']},
         'classes':{k:{'legs':0,'pips':0.,'matched30':0,'remaining':0.} for k in ('fast reversal','fast other','slow reversal','slow other')}}
    for i,p in enumerate(x):
        _,legs=oracle(p,4)
        for d,a,b in legs:
            pnl=d*(p[b]-p[a])-.9
            if pnl<20:continue
            out['legs']+=1;out['oracle_pips']+=pnl
            for k in (1,3,6):
                out['entry_delay'][str(k)]+=max(0.,d*(p[b]-p[a+k])-.9) if a+k<b else 0.
            for k in (2,5,10,15):
                hits=np.flatnonzero(d*(p[a:b]-p[a])>=k)
                if len(hits):out['confirm_pips'][str(k)]+=max(0.,d*(p[b]-p[a+hits[0]])-.9)
            # descriptive classification: first 15 minutes after hindsight
            # entry and preceding 60 minutes (only inside session).
            fast=d*(p[min(a+3,b)]-p[a])>=10
            rev=a>=12 and d*(p[a]-p[a-12])<=-10
            cat=('fast' if fast else 'slow')+(' reversal' if rev else ' other')
            cl=out['classes'][cat];cl['legs']+=1;cl['pips']+=pnl
            individual={k:np.flatnonzero(v[i,a:b]==d) for k,v in s.items()}
            union=np.unique(np.concatenate(list(individual.values())))
            for kind,hit in {**individual,'union':union}.items():
                if len(hit):
                    t=int(hit[0]);r=max(0.,d*(p[b]-p[a+t])-.9)
                    f=out['families'][kind];f['any_match']+=1;f['match15']+=int(t<=3);f['match30']+=int(t<=6);f['remaining']+=r
                    if kind=='union':
                        cl['matched30']+=int(t<=6);cl['remaining']+=r
    return out

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--archive',required=True);ap.add_argument('--live',required=True);ap.add_argument('--selected',required=True);ap.add_argument('--output',required=True);args=ap.parse_args()
    da,a=load(args.archive);db,b=load(args.live);dates=np.array(da+db);p=np.concatenate([a,b]);x=p[:,W:]
    config=json.loads(Path(args.selected).read_text())['selected']
    s={k:movement_signals(p,k,v[0]) for k,v in config.items()}
    dev=np.array([d.year==2024 for d in dates])
    grid=(4,6,8,10,12,16,20,24,30)
    options={k:stats(*benchmark(x[dev],k)) for k in grid}
    selected=max(grid,key=lambda k:options[k]['net'])
    print('benchmark grid development',[(k,v['net']) for k,v in options.items()],'selected',selected,flush=True)
    out={'selected':selected,'dev_grid':options,'groups':{}}
    for name,m in [('2024',dev),('2025',np.array([d.year==2025 for d in dates])),('new2026',np.array([d.year==2026 and d.month not in (3,7,9) for d in dates]))]:
        y=x[m];sig={k:v[m] for k,v in s.items()}
        z=lag_diagnostic(y,sig)
        z['benchmark']=stats(*benchmark(y,selected));z['benchmark_delay5']=stats(*benchmark(y,selected,delay=1))
        z['benchmark_cost2']=stats(*benchmark(y,selected,cost=2))
        out['groups'][name]=z
        print(name,json.dumps(z),flush=True)
    Path(args.output).write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':main()
