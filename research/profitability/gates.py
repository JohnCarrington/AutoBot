"""Direction readings for GBP/USD, each using only what had finished by the moment asked. Each returns +1, -1 or 0 (mixed or not known)."""
from bisect import bisect_right
from decimal import Decimal
import os
import numpy as np
from research.profitability.sim import *
SIX = ("EURUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF"); SEVEN = ("GBPUSD",) + SIX

class Steps:
    """A reading that changes at known moments."""
    def __init__(self, at, v): self.at, self.v = list(at), list(v)
    def __call__(self, t): k = bisect_right(self.at, t) - 1; return self.v[k] if k >= 0 else 0

def dollar(D, tf, n, pairs=SIX):
    """Each pair's log return over n finished candles, + for GBP/USD up (a weaker dollar): (candle ends, [returns by pair])."""
    c = {p: dict(map(tuple, D.z[f"{p}_{tf}"].tolist())) for p in SEVEN}; ends = sorted(set().union(*c.values())); at, v = [], []
    for k in range(n, len(ends)):
        a, b = ends[k], ends[k - n]
        r = [np.log(c[p][a] / c[p][b]) * (-1 if p.startswith("USD") else 1) if a in c[p] and b in c[p] else None for p in pairs]
        at.append(a); v.append(r)
    return at, v
def breadth(D, tf, n):
    at, v = dollar(D, tf, n); return Steps(at, [0 if None in r else int(np.sign(sum(r))) for r in v])
def swing_steps(hour, agree=None):
    from market_structure.channel import H1Channel
    ch, at, v = H1Channel(Decimal(1)), [], []
    for r in hour:
        ch.close(datetime.fromtimestamp(r[1], U), Decimal(str(r[3])), Decimal(str(r[4])), Decimal(str(r[5])), agree(r[1]) if agree else None)
        x = {"up": 1, "down": -1, None: 0}[ch.direction]
        if not v or x != v[-1]: at.append(r[1]); v.append(x)
    return Steps(at, v)
def gates(D):
    d5, h46, h16 = breadth(D, "1d", 5), breadth(D, "4h", 6), breadth(D, "1h", 6)
    at, v = dollar(D, "1d", 5, ("EURUSD", "USDJPY")); eu = Steps(at, [0 if None in r else 1 if min(r) > 0 else -1 if max(r) < 0 else 0 for r in v])
    g = {"six_d5": d5, "six_h4": h46, "six_h1": h16, "original_pair": eu, "six": lambda t: d5(t) if d5(t) == h46(t) else 0}
    g["swing"] = swing_steps(D.hour); g["swing_original_pair"] = swing_steps(D.hour, eu)
    f = STUDY / "data/atr_x8.npz"
    if f.exists(): z = np.load(f); g["atr"] = Steps(z["t"], z["d"].tolist())
    return g
