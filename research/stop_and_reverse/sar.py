"""Six stop-and-reverse mechanisms on ticks: data, bars, signals, trades and measures. Research only.
Rules and settings: PREREGISTRATION.md. Reuses market_structure/swing_ledger.py (Williams) and the frozen clock manifest."""
import csv, ctypes, datetime as dt, hashlib, os, subprocess, sys, zoneinfo
from decimal import Decimal
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
from market_structure.swing_ledger import Bar, SwingLedger
UTC, UK = dt.timezone.utc, zoneinfo.ZoneInfo("Europe/London")
WORK = Path(os.environ.get("SAR_WORK", Path.home() / "research/stop_and_reverse_20261222"))
ARCHIVE = Path("/opt/autobot/data/research/ig161/ticks_2024_2026/GBPUSD")
SPREADS = Path("/opt/autobot/data/research/ig_spread/GBPUSD_spread_by_half_hour.csv")
MANIFEST = Path.home() / "autobot_reports/tick_correction_manifest_3e51faf/tick_correction_manifest.csv"
MANIFEST_SHA = "16701ce7a150a51e743b88b2ee4737dd1ff930cbfb374bcbbfe0127c0626acdc"
DC, WCONF, WBREAK, COMBO, ATRT, SUPER, PSAR = 1, 2, 3, 4, 5, 6, 7

def lib():
    so = WORK / "engine.so"; src = HERE / "engine.c"
    if not so.exists() or so.stat().st_mtime < src.stat().st_mtime:
        tmp = so.with_suffix(f".{os.getpid()}"); subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-o", tmp, src, "-lm"], check=True)
        os.replace(tmp, so)
    L = ctypes.CDLL(str(so)); L.run.restype = L.pullbacks.restype = ctypes.c_long
    return L
P = lambda a: a.ctypes.data_as(ctypes.c_void_p)
D, N = ctypes.c_double, ctypes.c_long

# ---------------------------------------------------------------- data
def broker_days(days):
    """The live bot's own recorded ticks (private copy under WORK/ticks): t seconds UTC, bid, ask in pips."""
    a = np.concatenate([np.loadtxt(WORK / f"ticks/{d}.csv", delimiter=",", ndmin=2) for d in days])
    return a[:, 0] / 1000, a[:, 1], a[:, 2]

def spread_at(t):
    """Broker's typical spread for the UK half hour of the week, per tick."""
    tab = {r["uk_half_hour_normal_week"]: float(r["typical_points"]) for r in csv.DictReader(open(SPREADS))}
    k = (t // 1800).astype(np.int64); u, inv = np.unique(k, return_inverse=True); v = []
    for x in u:
        z = dt.datetime.fromtimestamp(int(x) * 1800, UK); v.append(tab.get(z.strftime("%a %H:%M"), np.nan))
    return np.array(v)[inv]

def manifest_days(year):
    assert hashlib.sha256(MANIFEST.read_bytes()).hexdigest() == MANIFEST_SHA
    rows = [r for r in csv.DictReader(open(MANIFEST)) if r["status"] == "ok" and r["regime_match"] == r["is_unique"] == "True"]
    assert len(rows) == 636
    return [r for r in rows if r["date"][:4] == str(year)]

def archive_year(year):
    T, B, A = [], [], []
    for r in manifest_days(year):
        a = np.load(ARCHIVE / (r["date"] + ".npy")); t = a[:, 0] / 1e9 - int(r["expected_regime_lag_s"])
        m = (np.round(a[:, 1] * 1e5) + np.round(a[:, 2] * 1e5)) / 2 / 10; s = spread_at(t); ok = ~np.isnan(s)
        t, m, s = t[ok], m[ok], s[ok]
        T.append(t); B.append(np.floor((m - s / 2) * 10 + 1e-6) / 10); A.append(np.ceil((m + s / 2) * 10 - 1e-6) / 10)
    t, b, a = map(np.concatenate, (T, B, A)); assert (np.diff(t) >= 0).all()
    return t, b, a

# ---------------------------------------------------------------- bars, ATR, Williams (all with the time they became known)
class Market:
    def __init__(self, t, bid, ask):
        self.t, self.bid, self.ask = (np.ascontiguousarray(x, float) for x in (t, bid, ask))
        self.mid = (self.bid + self.ask) / 2; self._b, self._w = {}, {}
    def bars(self, F):
        if F not in self._b:
            k = (self.t // F).astype(np.int64); i = np.flatnonzero(np.r_[True, np.diff(k) != 0]); j = np.r_[i[1:], len(k)] - 1
            self._b[F] = ((k[i] + 1.0) * F, np.maximum.reduceat(self.mid, i), np.minimum.reduceat(self.mid, i), self.mid[j])
        return self._b[F]
    def atr(self, F, n):
        e, h, l, c = self.bars(F); pc = np.r_[c[0], c[:-1]]; tr = np.maximum(h, pc) - np.minimum(l, pc); o = np.full(len(tr), np.nan)
        if len(tr) >= n:
            o[n - 1] = v = tr[:n].mean()
            for i in range(n, len(tr)): o[i] = v = (v * (n - 1) + tr[i]) / n
        return o
    def swings(self, F, rank):
        """Promotions to `rank` from the existing swing ledger; in one bar only the later-formed swing counts last."""
        if F not in self._w:
            e, h, l, _ = self.bars(F); L = SwingLedger(f"{F}s"); out = []
            for x, hh, ll in zip(e, h, l):
                z = dt.datetime.fromtimestamp(x, UTC)
                for p in sorted(L.update(Bar(z, Decimal(repr(float(hh))), Decimal(repr(float(ll))), z)), key=lambda p: p.ref.formation):
                    out.append((x, 1 if p.ref.side == "high" else -1, float(p.ref.price), p.rank))
            self._w[F] = out
        r = [x for x in self._w[F] if x[3] == rank]
        return np.array([x[0] for x in r], float), np.array([x[1] for x in r], np.int32), np.array([x[2] for x in r], float)

def signals(L, m, spec):
    """spec = (mechanism, p1, p2, frame, rank/ATR length) -> tick index, direction, level of every reversal."""
    mech, p1, p2, F, r = spec; z = np.zeros(1)
    e = h = l = c = at = z; nb = 0; et, es, ep = z, np.zeros(1, np.int32), z; ne = 0
    if mech in (ATRT, SUPER, PSAR) or (mech == DC and F):
        e, h, l, c = m.bars(F); nb = len(e); at = m.atr(F, r) if mech != PSAR else np.full(nb, np.nan)
    if mech in (WCONF, WBREAK, COMBO):
        et, es, ep = m.swings(F, r); ne = len(et)
    cap = 2_000_000; oi, od, of = np.empty(cap, np.int64), np.empty(cap, np.int32), np.empty(cap)
    k = L.run(mech, D(p1), D(p2), N(len(m.t)), P(m.t), P(m.mid), N(nb), P(e), P(h), P(l), P(c), P(at),
              N(ne), P(et), P(es), P(ep), N(cap), P(oi), P(od), P(of))
    assert k <= cap
    return oi[:k].copy(), od[:k].copy(), of[:k].copy()

SPECS = {f"DC {x}": (DC, x, 0, 0, 0) for x in (5, 8, 10, 12, 15, 20, 25, 30, 40, 50)}
SPECS.update({f"DC {k:.2f}xATR": (DC, k, 0, 86400, 14) for k in (.10, .15, .20, .30, .40, .50)})
FR = {"5m": 300, "15m": 900, "1h": 3600}
for f, F in FR.items():
    for r in (1, 2, 3):
        SPECS[f"Williams confirm {f} r{r}"] = (WCONF, 0, 0, F, r); SPECS[f"Williams break {f} r{r}"] = (WBREAK, 0, 0, F, r)
for x in (8, 10, 15, 20, 30):
    for f, r in (("5m", 1), ("5m", 2), ("5m", 3), ("15m", 1), ("15m", 2), ("1h", 1)): SPECS[f"DC {x} + Williams {f} r{r}"] = (COMBO, x, 0, FR[f], r)
for f, F in FR.items():
    for k in (2, 3, 4, 6, 8): SPECS[f"ATR trail {f} x{k}"] = (ATRT, k, 0, F, 14)
    for k in (2, 3, 4, 6): SPECS[f"Supertrend {f} x{k}"] = (SUPER, k, 0, F, 10)
    for s in (.01, .02, .03): SPECS[f"PSAR {f} {s}"] = (PSAR, s, .2, F, 0)
GROUPS = {"1 Directional Change": lambda n: n.startswith("DC") and "+" not in n, "2 Williams hierarchy": lambda n: n.startswith("Will"),
          "3 DC + Williams": lambda n: "+" in n, "4 ATR trailing stop": lambda n: n.startswith("ATR"),
          "5 Supertrend": lambda n: n.startswith("Super"), "6 Parabolic SAR": lambda n: n.startswith("PSAR")}
STANDARD = ["DC 15", "Williams confirm 5m r2", "DC 15 + Williams 5m r2", "ATR trail 15m x3", "Supertrend 15m x3", "PSAR 15m 0.02"]

# ---------------------------------------------------------------- trades
def trading_days(m, first=None, start="00:00", end="20:30", whole=True):
    """[(date, first tick, last tick)] for UK weekdays; `whole`: only sessions covered end to end with no gap over 30 minutes."""
    out = []; d = dt.datetime.fromtimestamp(m.t[0], UK).date(); last = dt.datetime.fromtimestamp(m.t[-1], UK).date()
    hm = lambda s: dt.time(*map(int, s.split(":")))
    while d <= last:
        if d.weekday() < 5 and (first is None or str(d) >= first):
            a = dt.datetime.combine(d, hm(start), UK).timestamp(); b = dt.datetime.combine(d, hm(end), UK).timestamp()
            i, j = np.searchsorted(m.t, (a, b))
            full = j - i > 5000 and (not whole or (m.t[i] - a < 600 and b - m.t[j - 1] < 600 and np.diff(m.t[i:j]).max() < 1800))
            if full: out.append((str(d), int(i), int(j) - 1))
        d += dt.timedelta(1)
    return out

def trades(m, sig, days, mode="prevailing"):
    """Every trade as (entry tick, exit tick, direction, reversal?, day). Decisions fill on the next tick."""
    oi, od, _ = sig; out = []
    if mode == "hold": days = [("all", days[0][1], days[-1][2])]
    for day, i0, i1 in days:
        a, b = np.searchsorted(oi, (i0, i1)); q = [(int(oi[x]) + 1, int(od[x]), True) for x in range(a, b)]
        if mode != "fresh" and a > 0: q.insert(0, (i0 + 1, int(od[a - 1]), False))
        elif q: q[0] = (q[0][0], q[0][1], False)
        q = [x for x in q if x[0] <= i1]
        for n, (i, d, rev) in enumerate(q):
            j = q[n + 1][0] if n + 1 < len(q) else i1
            if j > i: out.append((i, j, d, rev, day))
    return out

def pips(m, tr):
    i, j, d = (np.array([x[k] for x in tr], np.int64) for k in (0, 1, 2))
    return np.where(d > 0, m.bid[j] - m.ask[i], m.bid[i] - m.ask[j]) if len(tr) else np.zeros(0)

def drawdown(m, tr, pn):
    """Largest fall of the running total, marked on every tick at the price the open trade could be closed at."""
    eq = peak = dd = 0.0
    for (i, j, d, *_), p in zip(tr, pn):
        x = eq + (m.bid[i:j + 1] - m.ask[i] if d > 0 else m.bid[i] - m.ask[i:j + 1])
        pk = np.maximum(np.maximum.accumulate(x), peak); dd = max(dd, float((pk - x).max())); peak = float(pk[-1]); eq += p
        peak = max(peak, eq)
    return dd

def movements(m, i0, i1, rev=30.0):
    """Hindsight only: zigzag legs [(tick, tick, signed pips)] on the mid inside [i0, i1]."""
    x = m.mid[i0:i1 + 1]; hi = lo = 0; d = 0; piv = []
    keep = np.flatnonzero(np.r_[True, np.diff(x) != 0])
    for k in keep.tolist():
        v = x[k]
        if v > x[hi]: hi = k
        if v < x[lo]: lo = k
        if d >= 0 and x[hi] - v >= rev and (d == 1 or hi > lo):
            if d == 0: piv.append(lo) if lo < hi and x[hi] - x[lo] >= rev else None
            piv.append(hi); d = -1; lo = k
        elif d <= 0 and v - x[lo] >= rev and (d == -1 or lo > hi):
            if d == 0: piv.append(hi) if hi < lo and x[hi] - x[lo] >= rev else None
            piv.append(lo); d = 1; hi = k
    if d: piv.append(hi if d == 1 else lo)
    return [(i0 + a, i0 + b, float(x[b] - x[a])) for a, b in zip(piv, piv[1:])]

def capture(m, tr, leg):
    """Pips (mid) held with the movement less pips held against it, as a share of its size."""
    a, b, size = leg; s = 0.0
    for i, j, d, *_ in tr:
        u, v = max(i, a), min(j, b)
        if v > u: s += d * (m.mid[v] - m.mid[u])
    return s / abs(size)

def false_reversals(tr, legs):
    n = 0
    for i, j, d, rev, _ in tr:
        if rev and not any(a <= i <= b and d * s > 0 for a, b, s in legs): n += 1
    return n
def hms(t): return dt.datetime.fromtimestamp(t, UTC).strftime("%H:%M:%S")
