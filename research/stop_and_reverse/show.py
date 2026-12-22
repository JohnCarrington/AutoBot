import json, sys, sar
import numpy as np
which, only = sys.argv[1], sys.argv[2:]
Y = json.load(open(sar.WORK / f"year_{which}.json")); D = len(Y["days"])
print(f"{which}: {D} days, {np.mean(list(Y['available'].values())):.1f} pips available a day (hindsight), median spread {Y['spread']}")
print(f"{'':30s} net/day  t-stat trades/day before-spread/day   PF  win%   maxDD false/reversals captured  days>=100 losing | fresh/day | hold net")
for g, f in sar.GROUPS.items():
    print("--", g); rows = [(n, r) for n, r in Y["settings"].items() if f(n) and (not only or n in only)]
    for n, r in sorted(rows, key=lambda x: -x[1]["prevailing"]["net"]):
        p = r["prevailing"]; v = np.array(list(p["daily"].values())); se = v.std(ddof=1) / D ** .5 or 1
        print(f"{'*' if n in sar.STANDARD else ' '}{n:29s} {p['net']/D:+7.2f} {v.mean()/se:+6.2f} {p['trades']/D:8.1f} {(p['net']+p['spread'])/D:+12.2f} {p['pf']:9.2f} {100*p['win']:4.0f} {p['dd']:8.0f} {p['false']:5d}/{p['reversals']:<5d} {p['captured']:6.1f}% {p['hundred']:6d} {p['losing']:6d} | {r['fresh']['net']/D:+7.2f} | {r['hold']['net']:+9.0f}")
