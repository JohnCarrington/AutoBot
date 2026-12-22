"""One broker-tick day: every setting of every mechanism. python day22.py [2026-12-22]"""
import json, sys
import numpy as np
import sar
day = sys.argv[1] if len(sys.argv) > 1 else "2026-12-22"
allday = [d for d in ("2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18", "2026-12-20", "2026-12-21", "2026-12-22") if d <= day]
L = sar.lib(); m = sar.Market(*sar.broker_days(allday)); days = sar.trading_days(m, day, whole=False)
_, i0, i1 = days[0]; legs = sar.movements(m, i0, i1); tot = sum(abs(x[2]) for x in legs)
print("session ticks", i1 - i0 + 1, sar.hms(m.t[i0]), "->", sar.hms(m.t[i1]), "median spread", np.median((m.ask - m.bid)[i0:i1]).round(2))
for a, b, s in legs: print(f"movement {sar.hms(m.t[a])} {m.mid[a]:.1f} -> {sar.hms(m.t[b])} {m.mid[b]:.1f}  {s:+.1f}")
res = []
for n, s in sar.SPECS.items():
    sig = sar.signals(L, m, s); r = dict(name=n)
    for mode in ("prevailing", "fresh"):
        tr = sar.trades(m, sig, days, mode); pn = sar.pips(m, tr)
        r[mode] = dict(net=round(float(pn.sum()), 1), trades=len(tr), dd=round(sar.drawdown(m, tr, pn), 1), false=sar.false_reversals(tr, legs),
                       cap=[round(100 * sar.capture(m, tr, x)) for x in legs], capall=round(100 * sum(sar.capture(m, tr, x) * abs(x[2]) for x in legs) / tot) if tot else 0,
                       list=[(sar.hms(m.t[i]), "BUY" if d > 0 else "SELL", float(m.ask[i] if d > 0 else m.bid[i]), sar.hms(m.t[j]), float(m.bid[j] if d > 0 else m.ask[j]), round(float(p), 1), rev) for (i, j, d, rev, _), p in zip(tr, pn)])
    res.append(r)
json.dump(dict(day=day, legs=[(sar.hms(m.t[a]), float(m.mid[a]), sar.hms(m.t[b]), float(m.mid[b]), s) for a, b, s in legs], results=res), open(sar.WORK / f"day_{day}.json", "w"), indent=1)
print(f"{'setting':30s} | prevailing: net trades dd false captured per movement all | fresh: net trades")
for g, f in sar.GROUPS.items():
    print("--", g)
    for r in sorted((r for r in res if f(r["name"])), key=lambda r: -r["prevailing"]["net"]):
        p, q = r["prevailing"], r["fresh"]
        print(f"{'*' if r['name'] in sar.STANDARD else ' '}{r['name']:29s} | {p['net']:+7.1f} {p['trades']:3d} {p['dd']:6.1f} {p['false']:3d} {p['cap']} {p['capall']}% | {q['net']:+7.1f} {q['trades']}")
