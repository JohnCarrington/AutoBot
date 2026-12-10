"""Simple exploitation experiment. No new models, no termination classifier.

Run on 161 with the existing UTC tick cache and post_entry_paths.parquet:
    python v2/simple_profit_capture.py --self-test
    python v2/simple_profit_capture.py

Frozen ML signals: use the exact saved 630 fires, without retraining.
Session hypothesis: UK local 06/10/14/16, explicit provisional direction rules.
Independent entries are an opportunity experiment, not a capital-constrained
portfolio. A separate single-position result is included for comparison.
No-stop variants are research controls only, not live trading proposals.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import numpy as np
import pandas as pd

PIP = 0.0001
NS = 1_000_000_000
SLIP = 0.3
DELAY = 2
DEFAULT_RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")


def replay(ts, bid, ask, signal_idx, side, deadline, target, stop):
    """Enter after two ticks. First target/stop touch or time exit, then
    two-tick execution delay. All P&L uses executable quotes and slippage."""
    e = signal_idx + DELAY
    if e >= len(ts) or ts[e] >= deadline:
        return None
    last = min(int(np.searchsorted(ts, deadline, side="left")), len(ts)-1)
    if last <= e:
        return None
    entry = ask[e] if side == 1 else bid[e]
    px = bid if side == 1 else ask
    pnl = side * (px[e:last+1] - entry) / PIP - SLIP
    hit_tp = pnl >= target if target is not None else np.zeros(len(pnl), bool)
    hit_sl = pnl <= -stop if stop is not None else np.zeros(len(pnl), bool)
    hits = np.flatnonzero((hit_tp | hit_sl) & (ts[e:last+1] < deadline))
    k = int(hits[0]) if len(hits) else last-e
    reason = ("TP" if hit_tp[k] else "SL") if len(hits) else "TIME"
    x = min(e+k+DELAY, len(ts)-1)
    return dict(signal_ns=int(ts[signal_idx]), entry_ns=int(ts[e]), exit_ns=int(ts[x]), side=side,
                pnl=float(side*(px[x]-entry)/PIP-SLIP),
                mfe=float(np.max(pnl[:k+1])), mae=float(np.min(pnl[:k+1])),
                reason=reason, end_quote_limited=bool(e+k+DELAY >= len(ts) or (reason == "TIME" and ts[last] < deadline)))


def session_signals(date, ts, bid, ask):
    """Provisional, fixed, interpretable operational definitions.
    06: 04-06 grind >=5p, 5m path efficiency >=0.5.
    10: direction 08-10. 14: direction 13-14.
    16: trade only if 15:30-16 opposes 14-15:30.
    Hold to next checkpoint (16 to 20). All times Europe/London.
    No fitted thresholds or hindsight selection.
    """
    day = pd.Timestamp(date, tz="Europe/London")
    def stamp(h, m=0):
        # Construct wall-clock time rather than add hours across DST.
        return pd.Timestamp(f"{date} {h:02d}:{m:02d}", tz="Europe/London").value
    mid = (bid+ask)/2
    def samples(start, end):
        grid = np.arange(start, end+1, 300*NS, dtype=np.int64)
        ix = np.searchsorted(ts, grid, side="right")-1
        if np.any(ix < 0) or np.any(grid-ts[ix] > 60*NS):
            return None
        return mid[ix]
    def direction(start, end):
        a = samples(start, end)
        return 0 if a is None else int(np.sign(a[-1]-a[0]))
    a = samples(stamp(4), stamp(6))
    grind = 0
    if a is not None:
        move = (a[-1]-a[0])/PIP
        path = np.abs(np.diff(a)).sum()/PIP
        if abs(move) >= 5 and path > 0 and abs(move)/path >= 0.5:
            grind = int(np.sign(move))
    prior = direction(stamp(14), stamp(15,30))
    recent = direction(stamp(15,30), stamp(16))
    reversal = recent if prior*recent == -1 else 0
    for label, h, end, side in [
        ("06_grind",6,10,grind),
        ("10_london",10,14,direction(stamp(8),stamp(10))),
        ("14_new_york",14,16,direction(stamp(13),stamp(14))),
        ("16_reversal",16,20,reversal),
    ]:
        t = stamp(h)
        i = int(np.searchsorted(ts,t,side="left"))
        if side and i < len(ts) and ts[i]-t <= 60*NS:
            yield label,i,side,stamp(end)


def summarize(trades, dates, configs):
    rows = []
    for family, label, target, stop in configs:
        subset = trades[(trades.family==family)&(trades.label==label)&
                        (trades.target==target)&(trades.stop==stop)]
        for mode in ("independent","one_position"):
            chosen = []
            for date, group in subset.groupby("date",sort=True):
                until = -1
                for row in group.sort_values("entry_ns").itertuples(index=False):
                    if mode=="one_position" and row.entry_ns < until:
                        continue
                    chosen.append(row)
                    until = row.exit_ns
            df = pd.DataFrame(chosen,columns=subset.columns)
            for period, ds in [("all",dates)]+[(y,[d for d in dates if d.startswith(y)]) for y in sorted({d[:4] for d in dates})]:
                if not ds: continue
                p = df[df.date.isin(ds)] if len(df) else df
                daily = p.groupby("date").pnl.sum().reindex(ds,fill_value=0.0)
                wins = p.pnl[p.pnl>0]
                losses = p.pnl[p.pnl<0]
                rows.append(dict(family=family,label=label,target=target,stop=stop,
                    mode=mode,period=period,days=len(ds),trades=len(p),
                    wins=len(wins),losses=len(losses),total=round(float(daily.sum()),2),
                    net_per_day=round(float(daily.mean()),2),
                    median_day=round(float(daily.median()),2),
                    win_rate=round(len(wins)/len(p),4) if len(p) else 0,
                    profit_factor=round(float(wins.sum()/-losses.sum()),3) if len(losses) else None,
                    days_ge_100=int((daily>=100).sum()),
                    worst_day=round(float(daily.min()),2),
                    best_day=round(float(daily.max()),2)))
    return pd.DataFrame(rows)


def main(results):
    from timescale_bus import load_day
    sess = pd.read_csv(results/"session_classes.csv")
    dates = sorted(sess.loc[(sess.session_class=="COMPLETE")&
                   (sess.date>="2025-07-01")&(sess.date<="2026-03-31"),"date"].astype(str).unique())
    signals = pd.read_parquet(results/"post_entry_paths.parquet")
    signals["date"] = signals.date.astype(str)
    ml_grid = [(t,s) for t in (5,10,15,20,30) for s in (10,20,None)]
    session_grid = [(t,s) for t in (30,None) for s in (10,20,None)]
    rows = []
    counts = {"ML":0,"session":0}
    configs = set()
    for date in dates:
        ts,bid,ask = load_day(date)
        if len(ts)<3: raise ValueError(f"missing tick data: {date}")
        def add(family,label,i,side,deadline,grid):
            counts[family]+=1
            for target,stop in grid:
                tkey = str(target) if target is not None else "TIME"
                skey = str(stop) if stop is not None else "NONE"
                configs.add((family,label,tkey,skey))
                tr = replay(ts,bid,ask,i,side,deadline,target,stop)
                if tr is not None:
                    rows.append(dict(date=date,family=family,label=label,
                                     target=tkey,stop=skey,**tr))
        for fire in signals[signals.date==date].itertuples():
            i=int(fire.entry_idx)
            if not 0<=i<len(ts) or int(ts[i])!=int(fire.entry_ns):
                raise ValueError(f"frozen signal mismatch: {date} {i}")
            add("ML","frozen",i,int(fire.side),int(ts[i])+4*3600*NS,ml_grid)
        for label,i,side,deadline in session_signals(date,ts,bid,ask):
            add("session",label,i,side,deadline,session_grid)
        if dates.index(date)%25==0: print(date,counts,flush=True)
    if not rows: raise RuntimeError("no trades")
    trades=pd.DataFrame(rows)
    combined=trades[trades.family=="session"].copy()
    combined["label"]="all_four"
    trades=pd.concat([trades,combined],ignore_index=True)
    configs.update(("session","all_four",str(t) if t is not None else "TIME",
                    str(s) if s is not None else "NONE") for t,s in session_grid)
    out=summarize(trades,dates,sorted(configs))
    trades.to_csv(results/"simple_profit_capture_trades.csv",index=False)
    out.to_csv(results/"simple_profit_capture_summary.csv",index=False)
    print("Days:",len(dates),"Frozen signals and session signals:",counts)
    print(out[out.period=="all"].to_string(index=False))
    print("Historical diagnostic only: existing ML model and these dates were previously examined.")


def self_test():
    ts=np.arange(12,dtype=np.int64)*NS
    bid=1.2+np.array([0,50,0,2,8,12,12,12,12,12,12,12])*PIP
    ask=bid+PIP
    r=replay(ts,bid,ask,0,1,11*NS,5,10)
    assert r["entry_ns"]==2*NS and r["exit_ns"]==6*NS and r["reason"]=="TP"
    assert abs(r["pnl"]-10.7)<1e-8
    # Mirror price path for a short, preserving one-pip spread.
    sb=2.4-ask; sa=2.4-bid
    r=replay(ts,sb,sa,0,-1,11*NS,5,10)
    assert r["reason"]=="TP" and abs(r["pnl"]-10.7)<1e-8
    r=replay(ts,bid,ask,0,1,2*NS,5,10)
    assert r is None
    r=replay(ts,bid,ask,0,1,5*NS,None,None)
    assert r["reason"]=="TIME" and r["exit_ns"]==7*NS
    print("Simple execution self-tests passed.")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--results",type=Path,default=DEFAULT_RESULTS)
    parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args()
    if args.self_test: self_test()
    else: main(args.results)
