"""Can an ordinary pullback be told from a genuine reversal? python pullback.py 2024|2025|broker
A 30-pip zigzag runs on the mid. Each time price first comes x pips back from the running extreme: does it reach 30
(a genuine reversal) or make a new extreme (a pullback) first? Without information the chance is x/30.
Also the directional-change overshoot: the pips gained after a DC(theta) signal before the next extreme. Without
information it averages theta, exactly what is given back at the next signal, so the edge is overshoot - theta - spread."""
import ctypes, json, sys
import numpy as np
import sar
from sar import P, D, N
which = sys.argv[1]; L = sar.lib()
m = sar.Market(*(sar.broker_days(["2026-12-%d" % d for d in (14, 15, 16, 17, 18, 20, 21, 22)]) if which == "broker" else sar.archive_year(which)))
print(f"## {which}\n\nback x | cases | reached 30 | no-information x/30 | swing broken: cases, reached | swing intact: cases, reached | fast (<=15 min): reached | slow (>60 min): reached | after a leg >=60 pips: reached")
cap = 500000
for F, r, lab in ((300, 1, "5m r1"), (300, 2, "5m r2"), (900, 2, "15m r2")):
    et, es, ep = m.swings(F, r); print("Williams swing =", lab)
    for x in (5, 8, 10, 12, 15, 20, 25):
        oi, rs, lg, mn, bk = np.empty(cap, np.int64), np.empty(cap, np.int32), np.empty(cap), np.empty(cap), np.empty(cap, np.int32)
        k = L.pullbacks(D(x), D(30), N(len(m.t)), P(m.t), P(m.mid), N(len(et)), P(et), P(es), P(ep), N(cap), P(oi), P(rs), P(lg), P(mn), P(bk))
        rs, lg, mn, bk = rs[:k], lg[:k], mn[:k], bk[:k]; g = rs >= 0; f = lambda q: f"{(q&g).sum():5d} {100*rs[q&g].mean():3.0f}%" if (q & g).any() else "    0   -"
        print(f"{x:3d} | {g.sum():5d} | {100*rs[g].mean():4.1f}% | {100*x/30:4.1f}% | {f(bk==1)} | {f(bk==0)} | {f(mn<=15)} | {f(mn>60)} | {f(lg>=60)}")
print("\nDC theta | signals | mean overshoot | overshoot/theta | overshoot - theta | median | share of legs with overshoot >= theta (no information: 37%)")
for th in (5, 8, 10, 12, 15, 20, 25, 30, 40, 50):
    i, d, ext = sar.signals(L, m, sar.SPECS[f"DC {th}"]); os_ = d[:-1] * (ext[1:] - m.mid[i[:-1]])   # ext[k+1] = the extreme that ended leg k
    print(f"{th:3d} | {len(os_):6d} | {os_.mean():6.2f} | {os_.mean()/th:5.3f} | {os_.mean()-th:+6.2f} (s.e. {os_.std()/len(os_)**.5:.2f}) | {np.median(os_):5.1f} | {100*(os_>=th).mean():4.1f}%")
