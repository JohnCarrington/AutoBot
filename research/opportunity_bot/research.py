"""Train, calibrate and replay a standalone opportunity-led bot; offline only."""
from __future__ import annotations
import argparse,csv,json
from pathlib import Path
from dataclasses import asdict
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from data import candles,ticks,sessions
from engine import observe,simulate,replay,hindsight,KINDS

def target_legs(s,target=100.):
    """Minimum positions needed to reach target, retrospective only."""
    b=s.bid;a=s.ask;start=s.first;limit=hindsight(s)
    pp=[(0.,[])]*(len(b)-start)
    for k in range(1,len(pp)):
        qq=[];long=short=None
        for j,idx in enumerate(range(start,len(b))):
            best=qq[-1] if qq else (0.,[])
            if j:
                i=idx-1;p,legs=pp[j-1]
                l=(p-a[i],legs,i);r=(p+b[i],legs,i)
                if long is None or l[0]>long[0]:long=l
                if short is None or r[0]>short[0]:short=r
                for value,side,rec in [(long[0]+b[idx],1,long),(short[0]-a[idx],-1,short)]:
                    if value>best[0]:best=(value,rec[1]+[(side,rec[2],idx)])
            qq.append(best)
        pp=qq
        if pp[-1][0]>=target-1e-8 or pp[-1][0]>=limit-1e-8:break
    return pp[-1]

def prepare(s):
    cs=observe(s);mid=s.mid
    ts=[simulate(s,c,mid=mid) for c in cs]
    return cs,np.asarray([0. if t is None else t.net for t in ts])

def metrics(days,trades):
    t=[x for ts in trades for x in ts]
    days=np.asarray(days);equity=np.r_[0.,np.cumsum(days)]
    gains=sum(max(0.,x.net) for x in t);losses=-sum(min(0.,x.net) for x in t)
    return {'sessions':len(days),'trades':len(t),'net_pips':round(float(days.sum()),2),
            'average_daily_pips':round(float(days.mean()),3),'positive_days':int(sum(days>0)),
            'days_100':int(sum(days>=100)),'win_trades':int(sum(x.net>0 for x in t)),
            'profit_factor':round(float(gains/losses),3) if losses else None,
            'max_daily_equity_drawdown':round(float(max(np.maximum.accumulate(equity)-equity)),2),
            'by_strategy':{k:{'trades':sum(x.kind==k for x in t),'net_pips':round(sum(x.net for x in t if x.kind==k),2)}
                           for k in KINDS}}

def ledger(s,cs,scores,trades,threshold):
    total,legs=target_legs(s);out=[]
    for d,a,b in legs:
        available=d*((s.bid[b]-s.ask[a]) if d==1 else (s.ask[b]-s.bid[a]))
        matching=[(c,score) for c,score in zip(cs,scores) if c.side==d and a<=c.index<=min(b-1,a+15//s.minutes)]
        entered=[t for t in trades if t.side==d and t.entry<b and t.exit>a]
        eligible=[c for c,v in matching if v>=threshold]
        # Hindsight attribution only; don't confuse an unmatched signal with
        # an actual losing proposal. Earlier overlapping exposure is allowed.
        reason=('overlapping_trade' if entered else 'no_early_candidate' if not matching else
                'below_value_threshold' if not eligible else 'position_or_execution_conflict')
        net=sum(t.net for t in entered)
        # Trade net is not allocated to the leg; overlap indicator only.
        out.append({'date':s.date,'start':s.stamps[a].isoformat(),'end':s.stamps[b].isoformat(),
                    'direction':d,'hindsight_pips':round(float(available),3),'early_candidates':len(matching),
                    'eligible_candidates':len(eligible),'overlapping_trades':len(entered),'attribution':reason})
    return total,legs,out

def run_group(ss,prepared,model,threshold,output=None,extra_cost=0.,delay=1,mode='value',enabled=KINDS):
    daily=[];alltr=[];logs=[];legs=[]
    for s,(cs,_) in zip(ss,prepared):
        scores=model.predict(np.array([c.features for c in cs])) if cs and model is not None else np.zeros(len(cs))
        if mode=='unfiltered':scores=np.zeros(len(cs))
        ts=replay(s,cs,scores,threshold,delay,extra_cost,enabled)
        pnl=sum(t.net for t in ts);daily.append(pnl);alltr.append(ts)
        if output is not None:
            oracle=hindsight(s);target,selected,rows=ledger(s,cs,scores,ts,threshold);legs.extend(rows)
            logs.append({'date':s.date,'source':s.source,'net_pips':round(pnl,3),'trades':len(ts),
                         'candidates':len(cs),'eligible':sum(v>=threshold for v in scores),
                         'oracle_unlimited':round(oracle,3),'target_sequence_pips':round(target,3),
                         'target_positions':len(selected),'target_legs_overlap':sum(r['overlapping_trades']>0 for r in rows),
                         'target_legs_early_detected':sum(r['early_candidates']>0 for r in rows)})
    if output is not None:
        output.mkdir(parents=True,exist_ok=True)
        def write(name,rows):
            if rows:
                with (output/name).open('w') as f:
                    w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
        write('daily.csv',logs);write('leg_attribution.csv',legs)
        write('trades.csv',[{'date':s.date,**asdict(t),'signal_time':s.stamps[t.signal].isoformat(),
                             'entry_time':s.stamps[t.entry].isoformat(),'exit_time':s.stamps[t.exit].isoformat()}
                             for s,ts in zip(ss,alltr) for t in ts])
    return metrics(daily,alltr)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archive',required=True);ap.add_argument('--live',required=True)
    ap.add_argument('--bidask',help='folder of recorded 5m bid/ask CSVs (exclude minute files)')
    ap.add_argument('--minute-bidask',help='folder of recorded 1m bid/ask CSVs')
    ap.add_argument('--ticks',help='optional daily NPY tick archive (epoch_ns,bid,ask; sampled to 1m)')
    ap.add_argument('--output',required=True);args=ap.parse_args();out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    ss=sessions(candles(args.archive,side='bid'))+sessions(candles(args.live,side='mid'))
    ss=sorted(ss,key=lambda s:s.date)
    prepared=[prepare(s) for s in ss]
    print('prepared sessions',len(ss),'candidates',sum(len(c) for c,_ in prepared),flush=True)
    masks={'train':lambda d:d[:4]=='2024' and int(d[5:7])<=6,
           'calibration':lambda d:d[:4]=='2024' and int(d[5:7])>=7,
           'comparison2025':lambda d:d[:4]=='2025','comparison2026':lambda d:d[:4]=='2026'}
    groups={k:([s for s in ss if f(s.date)],[p for s,p in zip(ss,prepared) if f(s.date)]) for k,f in masks.items()}
    tr,pr=groups['train'];X=np.array([c.features for cs,_ in pr for c in cs]);y=np.concatenate([v for _,v in pr])
    model=HistGradientBoostingRegressor(max_iter=70,max_leaf_nodes=12,min_samples_leaf=80,l2_regularization=3,random_state=19)
    model.fit(X,y)
    cal,cp=groups['calibration']
    grid=[0.,1.,2.,3.,5.,8.]
    opts=[(t,run_group(cal,cp,model,t)) for t in grid]
    threshold,best=max(opts,key=lambda tv:tv[1]['net_pips'])
    print('calibration',[(t,m['net_pips'],m['trades']) for t,m in opts],'chosen',threshold,flush=True)
    # Unfiltered is a baseline only; learned value filter frozen after calibration.
    res={'selected_threshold':threshold,'calibration_grid':opts,'groups':{}}
    for name,(g,p) in groups.items():
        res['groups'][name]={'value':run_group(g,p,model,threshold,out/name),
                             'unfiltered':run_group(g,p,None,0.,mode='unfiltered'),
                             'extra_1pip':run_group(g,p,model,threshold,extra_cost=1.),
                             'delay_2_samples':run_group(g,p,model,threshold,delay=2),
                             'isolated_unfiltered':{k:run_group(g,p,None,0.,mode='unfiltered',enabled=(k,)) for k in KINDS}}
        print(name,res['groups'][name],flush=True)
    # Separate recorded quote checks; overlapping 2026 dates must not be
    # summed with modelled close results. 1m is a resolution-shift diagnostic.
    for name,folder,period,tick in [('recorded5m',args.bidask,5,False),('recorded1m',args.minute_bidask,1,False),('tick_sampled1m',args.ticks,1,True)]:
        if not folder:continue
        rows=ticks(folder,period) if tick else candles(folder,period)
        g=sessions(rows,period)
        if not g:continue
        p=[prepare(s) for s in g]
        res['groups'][name]={'value':run_group(g,p,model,threshold,out/name),
                             'unfiltered':run_group(g,p,None,0.,mode='unfiltered')}
        print(name,res['groups'][name],flush=True)
    (out/'summary.json').write_text(json.dumps(res,indent=2)+'\n')
if __name__=='__main__':main()
