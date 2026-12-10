"""Read-only minute opportunity census for the owner's historical tick archive.

Use copied data/offline. No order, settings, broker or external network access.
Timestamps are UTC epoch nanoseconds in the source, London-local for session
and H4/day boundaries. Price units are pips (GBPUSD decimal * 10000).
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np

from minute_opportunity import oracle, payoff, events, label, fmt, intraday

UK = ZoneInfo("Europe/London")
UTC = timezone.utc
NS = 60_000_000_000


def ticks_to_minutes(path):
    """Aggregate a verified (epoch_ns,bid,ask) archive, retaining actual
    simultaneous closing quotes; no interpolation or fabricated missing bars."""
    ticks = np.load(path, mmap_mode="r", allow_pickle=False)
    if ticks.ndim != 2 or ticks.shape[1] != 3:
        raise ValueError(f"{path}: expected (N,3) epoch_ns,bid,ask")
    if not len(ticks):
        return []
    if not np.isfinite(ticks).all() or np.any(ticks[:, 1] <= 0) or np.any(ticks[:, 2] < ticks[:, 1]):
        raise ValueError(f"{path}: nonfinite or crossed/invalid quotes")
    if np.any(ticks[1:, 0] < ticks[:-1, 0]):
        raise ValueError(f"{path}: unordered timestamps")
    # Epoch ns stored as float64 in the existing source; rounding of the original
    # float is inherited. Integer boundary bucketing avoids local DST ambiguity.
    stamps = ticks[:, 0].astype(np.int64) // NS
    starts = np.r_[0, np.flatnonzero(stamps[1:] != stamps[:-1]) + 1]
    ends = np.r_[starts[1:], len(ticks)] - 1
    bid, ask = ticks[:, 1] * 10_000, ticks[:, 2] * 10_000
    mid = (bid + ask) / 2
    hi = np.maximum.reduceat(mid, starts)
    lo = np.minimum.reduceat(mid, starts)
    return [(datetime.fromtimestamp(int(stamps[a]+1)*60, UTC).astimezone(UK),
             float(bid[b]), float(ask[b]), float(mid[b]), float(h), float(l))
            for a,b,h,l in zip(starts,ends,hi,lo)]


def read_minute_csv(path):
    """Recorded minute bid/ask candles; timestamp marks interval start."""
    from minute_opportunity import rows
    return rows(path, 1)


def calendar_from_report(path):
    """Historical release times/tier only, not revised actuals or later
    rest-and-break information. Report is retrospective, not a PIT guarantee."""
    out=[]
    in_table=False
    for line in Path(path).read_text().splitlines():
        if line.startswith("## 10. Full per-release row table"):
            in_table=True
        if not in_table or not line.startswith("| GBPUSD |"):
            continue
        c=[v.strip() for v in line.split("|")[1:-1]]
        if len(c)<6:
            continue
        out.append((datetime.fromisoformat(c[1]).astimezone(UK),c[2],c[4]))
    return out


def context_at(history, t):
    """Prior completed London-aligned H4 and D1 candles. Never include current
    incomplete bar. No assumption that absent weekend/holiday bars are flat.
    Require all expected minutes of an H4/day; otherwise omit that candle.
    """
    h4,days=defaultdict(list),defaultdict(list)
    for r in history:
        if r[0]>t: break
        start=(r[0].astimezone(UTC)-timedelta(minutes=1)).astimezone(UK)
        h=start.replace(hour=(start.hour//4)*4,minute=0,second=0,microsecond=0)
        h4[h].append(r);days[start.date()].append(r)
    def full(group,start,end):
        expected=int((end.astimezone(UTC)-start.astimezone(UTC)).total_seconds()//60)
        return (len(group)==expected and len({r[0].astimezone(UTC) for r in group})==expected
                and group[0][0].astimezone(UTC)==start.astimezone(UTC)+timedelta(minutes=1)
                and group[-1][0].astimezone(UTC)==end.astimezone(UTC))
    def bar(g):
        return (max(r[4] for r in g),min(r[5] for r in g),g[-1][3])
    hs=[]
    for h,g in sorted(h4.items()):
        end=h+timedelta(hours=4)
        if end<=t and full(g,h,end):hs.append((h,bar(g)))
    ds=[]
    for d,g in sorted(days.items()):
        start=datetime.combine(d,time(0),UK);end=start+timedelta(days=1)
        if end<=t and full(g,start,end):ds.append((start,bar(g)))
    def direction(bars):
        if len(bars)<2:return "unavailable"
        a,b=(x[1] for x in bars[-2:])
        if b[0]>a[0] and b[1]>a[1]:return "up"
        if b[0]<a[0] and b[1]<a[1]:return "down"
        return "mixed"
    # A prior fully observed day may be earlier than immediately preceding
    # trading day; report source timestamps so stale context is detectable.
    return {"h4":direction(hs),"d1":direction(ds),
            "h4_levels":hs[-1][1][:2] if hs else None,
            "d1_levels":ds[-1][1][:2] if ds else None,
            "h4_source_starts":[x[0].isoformat() for x in hs[-2:]],
            "d1_source_starts":[x[0].isoformat() for x in ds[-2:]]}


def mask_oracle(rs,k,calendar):
    """Hindsight ceiling under documented blackouts (15m before,30m after).
    Positions never span blackout intervals. Close at start/reopen at end."""
    windows=[(t-timedelta(minutes=15),t+timedelta(minutes=30))
             for t,_,tier in calendar if tier=="BIG"]
    blocks=[]; cur=[]
    for r in rs:
        if any(a<r[0]<b for a,b in windows):
            if cur:blocks.append(cur);cur=[]
        else:cur.append(r)
    if cur:blocks.append(cur)
    vals=[0]*(k+1)
    for seg in blocks:
        score=[0]+[oracle(seg,i)[0] for i in range(1,k+1)]
        vals=[max(vals[j]+score[i-j] for j in range(i+1)) for i in range(k+1)]
    return vals[-1]


def analyse(history,d,calendar,calendar_covered):
    rs=intraday([r for r in history if r[0].date()==d])
    if len(rs)!=871 or len({r[0].astimezone(UTC) for r in rs})!=871:
        return {"date":str(d),"status":"incomplete","minutes":len(rs)}
    ceiling,legs=oracle(rs,4)
    details=[]
    for direction,a,b in legs:
        start=rs[a][0]
        context=context_at(history,start)
        details.append({"direction":"buy" if direction==1 else "sell",
                        "start":start.isoformat(),"end":rs[b][0].isoformat(),
                        "net_pips":round(payoff(rs,direction,a,b),1),
                        "first_minutes":fmt(rs,direction,a,b,calendar)[5],
                        "within_leg_pullback":fmt(rs,direction,a,b,calendar)[4],
                        "context":context,
                        "news_within_15m":fmt(rs,direction,a,b,calendar)[6]})
    candidate=[]
    for threshold in (1,2,3,4):
        cs=[(direction,i) for i in range(10,len(rs)-1) for direction in events(rs,i,threshold)]
        candidate.append({"threshold":threshold,"observations":len(cs),
                          "successes":sum(label(rs,direction,i) for direction,i in cs),
                          "oracle_legs_seen_within_5m":sum(any(dd==direction and a<=i<=min(a+5,b) for dd,i in cs)
                                                           for direction,a,b in legs)})
    covered=calendar_covered and any(t.date()==d for t,_,_ in calendar)
    return {"date":str(d),"status":"complete","minutes":len(rs),"oracle_4":round(ceiling,1),
            "oracle_4_with_big_news_blackouts":round(mask_oracle(rs,4,calendar),1) if covered else None,
            "calendar_event_present":covered,"legs":details,"candidate":candidate}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--ticks",type=Path,help="directory of daily YYYY-MM-DD.npy files")
    g.add_argument("--minute-csv",type=Path,help="one recorded bid/ask minute CSV")
    p.add_argument("--start",type=date.fromisoformat,required=True)
    p.add_argument("--end",type=date.fromisoformat,required=True)
    p.add_argument("--news-report",type=Path)
    p.add_argument("--news-json",type=Path,help="only archived event schedule, not future price results")
    args=p.parse_args()
    if args.end<args.start or (args.end-args.start).days>=31:
        p.error("select at most 31 consecutive days per read-only batch")
    if args.news_report and args.news_json:p.error("choose one calendar source")
    if args.news_report:
        calendar=calendar_from_report(args.news_report)
    elif args.news_json:
        from minute_opportunity import news_at
        calendar=news_at(args.news_json)
    else:calendar=[]
    history=[]
    if args.minute_csv:
        history=read_minute_csv(args.minute_csv)
    else:
        # 4-day warm-up plus extra UTC day covers UK midnight and weekends.
        d=args.start-timedelta(days=4)
        while d<=args.end+timedelta(days=1):
            path=args.ticks/f"{d}.npy"
            if path.is_file():history.extend(ticks_to_minutes(path))
            d+=timedelta(days=1)
    history.sort(key=lambda r:r[0].astimezone(UTC))
    if any(a[0].astimezone(UTC)==b[0].astimezone(UTC) for a,b in zip(history,history[1:])):
        p.error("duplicate minute timestamps; check archive daily boundaries")
    d=args.start
    while d<=args.end:
        print(json.dumps(analyse(history,d,calendar,bool(args.news_json or args.news_report)),sort_keys=True))
        d+=timedelta(days=1)

if __name__=="__main__":main()
