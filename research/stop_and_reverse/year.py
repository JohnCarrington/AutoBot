"""All settings on a set of days. python year.py 2024|2025|broker [start end] -> WORK/year_<x>[_start_end].json
The per-day net of every setting is kept, so the choice made on 2024 and its result on 2025 can be checked."""
import json, sys, time
import numpy as np
import sar
which = sys.argv[1]; hrs = sys.argv[2:4] or ['00:00', '20:30']; tag = which + ('_' + '_'.join(hrs).replace(':', '') if sys.argv[2:] else ''); L = sar.lib(); t0 = time.time()
if which == "broker":
    m = sar.Market(*sar.broker_days(["2026-12-%d" % d for d in (14, 15, 16, 17, 18, 20, 21)])); days = sar.trading_days(m, "2026-12-15", *hrs)
else: m = sar.Market(*sar.archive_year(which)); days = sar.trading_days(m, f"{which}-01-08", *hrs)
SP = m.ask - m.bid
legs = {d: sar.movements(m, a, b) for d, a, b in days}; avail = {d: sum(abs(x[2]) for x in v) for d, v in legs.items()}
print(which, len(m.t), "ticks", len(days), "whole days; movements a day", round(np.mean([len(v) for v in legs.values()]), 2),
      "pips available a day", round(np.mean(list(avail.values())), 1), "days >=100:", sum(v >= 100 for v in avail.values()), f"{time.time()-t0:.0f}s", flush=True)
out = dict(which=which, days=[d for d, *_ in days], available=avail, spread=float(np.median((m.ask - m.bid)[::50])), settings={})
for n, s in sar.SPECS.items():
    sig = sar.signals(L, m, s); r = {}
    for mode in ("prevailing", "fresh", "hold"):
        tr = sar.trades(m, sig, days, mode); pn = sar.pips(m, tr); w = pn[pn > 0].sum(); l = -pn[pn <= 0].sum()
        q = dict(net=round(float(pn.sum()), 1), trades=len(tr), pf=round(float(w / l), 3) if l else 99.0, win=round(float((pn > 0).mean()), 3) if len(tr) else 0,
                 dd=round(sar.drawdown(m, tr, pn), 1), spread=round(float(sum(SP[x[0]] + SP[x[1]] for x in tr) / 2), 1))
        if mode != "hold":
            daily = {d: 0.0 for d, *_ in days}; cap = {d: 0.0 for d in daily}; F = 0; R = 0; by = {}
            for x, p in zip(tr, pn): daily[x[4]] += float(p); by.setdefault(x[4], []).append(x)
            for d, v in by.items():
                F += sar.false_reversals(v, legs[d]); R += sum(x[3] for x in v)
                cap[d] = sum(sar.capture(m, v, g) * abs(g[2]) for g in legs[d])
            q.update(daily={k: round(v, 1) for k, v in daily.items()}, false=F, reversals=R, captured=round(100 * sum(cap.values()) / sum(avail.values()), 1),
                     hundred=sum(v >= 100 for v in daily.values()), losing=sum(v < 0 for v in daily.values()))
        r[mode] = q
    out["settings"][n] = r
json.dump(out, open(sar.WORK / f"year_{tag}.json", "w"))
print("done", f"{time.time()-t0:.0f}s")
