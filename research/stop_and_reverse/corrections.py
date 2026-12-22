"""Corrections to the swing break. python corrections.py 2024|2025|broker|2026-12-22 -> WORK/corr_<x>.json"""
import itertools, json, sys, time
import numpy as np
import sar
from sar import P, D, N
which = sys.argv[1] if len(sys.argv) > 1 else ""; L = sar.lib(); L.run2.restype = L.opening.restype = sar.ctypes.c_long; I = sar.ctypes.c_int
BR = ["2026-12-%d" % d for d in (14, 15, 16, 17, 18, 20, 21, 22)]
one = which.startswith("2026-12"); broker = which == "broker" or one
CAP = 1_000_000; HOURS = (("00:00", "20:30"), ("07:00", "20:30"), ("07:00", "17:00"))
BASES = {"15m r2": (0, 900, 2), "DC15+15m r1": (15, 900, 1)}

def signals(m, base, cap, mat, fail):
    th, F, r = BASES[base]; a = m.swings(F, r); b = m.swings(300, 2)
    o, d, f, w = np.empty(CAP, np.int64), np.empty(CAP, np.int32), np.empty(CAP), np.empty(CAP, np.int32)
    k = L.run2(D(th), D(cap), D(mat), I(fail), N(len(m.t)), P(m.t), P(m.mid), N(len(a[0])), *map(P, a), N(len(b[0])), *map(P, b), N(CAP), P(o), P(d), P(f), P(w))
    assert k <= CAP; return o[:k].copy(), d[:k].copy(), f[:k].copy(), w[:k].copy()

def opening(m, x, days):
    a, b = (np.array([q[k] for q in days], np.int64) for k in (1, 2)); o, d, f = np.empty(CAP, np.int64), np.empty(CAP, np.int32), np.empty(CAP)
    k = L.opening(D(x), N(len(days)), P(a), P(b), P(m.mid), N(CAP), P(o), P(d), P(f)); return o[:k].copy(), d[:k].copy(), f[:k].copy()

def retest(m, tr, x):
    """Reversal trades open only once the mid has come back x pips from the decision price; filled on the next tick."""
    if not x: return tr
    out = []
    for i, j, d, rev, day in tr:
        if rev:
            h = np.flatnonzero(d * (m.mid[i:j] - m.mid[i - 1]) <= -x)
            if not len(h): continue
            i = i + int(h[0]) + 1
        if j > i: out.append((i, j, d, rev, day))
    return out

def measure(m, tr, days, legs):
    pn = sar.pips(m, tr); daily = {d: 0.0 for d, *_ in days}; by = {}
    for x, p in zip(tr, pn): daily[x[4]] += float(p); by.setdefault(x[4], []).append(x)
    w, l = pn[pn > 0].sum(), -pn[pn <= 0].sum(); av = sum(abs(g[2]) for v in legs.values() for g in v)
    return dict(net=round(float(pn.sum()), 1), trades=len(tr), pf=round(float(w / l), 3) if l else 99.0, dd=round(sar.drawdown(m, tr, pn), 1),
                false=sum(sar.false_reversals(v, legs[d]) for d, v in by.items()), reversals=sum(x[3] for x in tr),
                captured=round(100 * sum(sar.capture(m, v, g) * abs(g[2]) for d, v in by.items() for g in legs[d]) / av, 1),
                hundred=sum(v >= 100 for v in daily.values()), losing=sum(v < 0 for v in daily.values()), daily={k: round(v, 1) for k, v in daily.items()})

def grid():
    for b, c, mt, f in itertools.product(BASES, (0, 20, 25, 30, 35), (0, 30, 45, 60), (0, 1)): yield b, c, mt, f
if __name__ == "__main__":
    m = sar.Market(*(sar.broker_days(BR) if broker else sar.archive_year(which))); out = {}
    first = which if one else "2026-12-15" if broker else f"{which}-01-08"; lab = lambda h: "-".join(h)
    D_ = {h: [d for d in sar.trading_days(m, first, *h, whole=not one) if one or d[0] != "2026-12-22"] for h in HOURS}
    G_ = {h: {d: sar.movements(m, a, b) for d, a, b in v} for h, v in D_.items()}
    for b, c, mt, f in grid():
        s = signals(m, b, c, mt, f)
        for h in HOURS:
            for md in ("prevailing", "fresh"):
                tr = sar.trades(m, s[:3], D_[h], md)
                for x in (0, 5, 10): out[f"{b} | cap {c} | mat {mt} | fail {f} | retest {x} | {lab(h)} {md}"] = measure(m, retest(m, tr, x), D_[h], G_[h])
    for x in (10, 15, 20, 30, 40):
        for h in HOURS[1:]: out[f"opening move {x} | {lab(h)} fresh"] = measure(m, sar.trades(m, opening(m, x, D_[h]), D_[h], "fresh"), D_[h], G_[h])
    json.dump(dict(days={lab(h): len(v) for h, v in D_.items()}, results=out), open(sar.WORK / f"corr_{which}.json", "w"))
    print(which, len(out), "combinations", {lab(h): len(v) for h, v in D_.items()})
