"""Do projected turning levels, fixed before the day starts, mark where moves end more often than nearby levels?
Analytical, not a trading test: no entries, no P&L. Read-only.

Data: GBPUSD 5m sell prices, Jan 2024 - 4 Dec 2026 (Research 5 loader: 2024 - Feb 2026 are vendor prices close
to IG; 2 - 4 Dec from production). Days are UK midnight to midnight (the bot's); Sunday evening joins Monday.

For each day, each family gives a support level (below the open) and a resistance level (above), using only
candles finished before the day began:
  MS12   daily pivot S1/S2 midpoint (R1/R2 for resistance)        - candidate 1 on 4 Dec
  S1, S2 daily pivots;  CamL4 Camarilla L4/H4
  EqDay  equal leg: previous day's range, measured from the highest high since the previous day's low
         (lowest low since its high for resistance)                - candidate 2 on 4 Dec, exactly as built
  EqZZ   structural equal leg: last zigzag leg (threshold 0.4 ADR) measured from the latest zigzag point
Test 1 (profile): shift each level by an offset (-30..+30 pips, negative = further in the move's direction).
  On first touch, does price turn (0.4 ADR back) before running 0.15 ADR beyond, within 24h? If the projection
  carries information, the turn rate peaks at offset 0. If not, the profile is flat.
Test 2 (recall): of the major turns (zigzag 1 ADR), what share lies within 3 pips of the level + offset?
Context split: 'stretched' = previous daily close with RSI14 <= 30 (support) / >= 70 (resistance), or 1.5 ADR
beyond the daily EMA20 - the 4 Dec 06:13 condition."""
import csv, gzip, sys, math
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
sys.path.insert(0, "/home/autobot/research/pivot_continuation_20261204")
import data
UK = ZoneInfo("Europe/London")
files = data._files("5m") + ["/opt/autobot/data/candles/GBPUSD/5m/2026-12-04.csv"]
T, Hh, Ll, Cc, DK = [], [], [], [], []
seen = set()
for f in files:
    op = gzip.open if f.endswith(".gz") else open
    with op(f, "rt") as fh:
        for r in csv.DictReader(fh):
            if not r.get("sell_high"): continue
            t = data.P(r["start_utc"])
            if t in seen: continue
            seen.add(t)
            u = t.astimezone(UK).date()
            if u.weekday() == 5: continue
            if u.weekday() == 6: u = u + timedelta(days=1)
            T.append(t); Hh.append(float(r["sell_high"])); Ll.append(float(r["sell_low"])); Cc.append(float(r["sell_close"])); DK.append(u)
o = sorted(range(len(T)), key=lambda i: T[i])
T = [T[i] for i in o]; Hh = [Hh[i] for i in o]; Ll = [Ll[i] for i in o]; Cc = [Cc[i] for i in o]; DK = [DK[i] for i in o]
del seen
N = len(T)
days = []  # (key, i0, i1)
for i in range(N):
    if not days or days[-1][0] != DK[i]: days.append([DK[i], i, i + 1])
    else: days[-1][2] = i + 1
days = [d for d in days if d[2] - d[1] >= 150]
print(f"{N} candles, {len(days)} days {days[0][0]} .. {days[-1][0]}", file=sys.stderr)

def rsi(cl, n=14):
    g = l = 0.0; out = [None] * len(cl)
    for i in range(1, len(cl)):
        ch = cl[i] - cl[i - 1]; up, dn = max(ch, 0), max(-ch, 0)
        if i <= n: g += up / n; l += dn / n
        else: g = (g * (n - 1) + up) / n; l = (l * (n - 1) + dn) / n
        if i >= n: out[i] = 100 if l == 0 else 100 - 100 / (1 + g / l)
    return out
dH = [max(Hh[a:b]) for _, a, b in days]; dL = [min(Ll[a:b]) for _, a, b in days]; dC = [Cc[b - 1] for _, a, b in days]
dHi = [max(range(a, b), key=lambda i: Hh[i]) for _, a, b in days]; dLi = [min(range(a, b), key=lambda i: Ll[i]) for _, a, b in days]
dR = rsi(dC); k = 2 / 21; e = dC[0]; dE = []
for x in dC: e = x * k + e * (1 - k); dE.append(e)

# zigzag on 5m with a per-day threshold; swings carry their confirmation index
def zigzag(fac):
    sw = []; d = 0; hi = lo = 0; di = 0; thr_of = {}
    for j, (_, a, b) in enumerate(days):
        if j >= 21: thr = fac * sum(dH[m] - dL[m] for m in range(j - 20, j)) / 20
        else: thr = fac * 80
        for i in range(a, b): thr_of[i] = thr
    for i in range(days[0][1], N):
        if i not in thr_of: continue
        thr = thr_of[i]
        if Hh[i] > Hh[hi]: hi = i
        if Ll[i] < Ll[lo]: lo = i
        if d >= 0 and Hh[hi] - Ll[i] >= thr:
            sw.append((hi, "H", i)); d = -1; lo = i
        elif d <= 0 and Ll[i] - Ll[lo] >= 0 and Hh[i] - Ll[lo] >= thr:
            sw.append((lo, "L", i)); d = 1; hi = i
    return sw
zz04 = zigzag(0.4); zz10 = zigzag(1.0)

OFFS = list(range(-30, 31, 5))
FAM = ["MS12", "S1", "S2", "CamL4", "EqDay", "EqZZ"]
prof = {(f, s, ctx): {o_: [0, 0] for o_ in OFFS} for f in FAM for s in ("all", "stretched") for ctx in (0,)}
recall = {(f, s): {o_: [0, 0] for o_ in OFFS} for f in FAM for s in ("all", "stretched")}
case = []
zi = 0
for j in range(21, len(days)):
    key, a, b = days[j]; p = j - 1
    H, L, C = dH[p], dL[p], dC[p]; adr = sum(dH[m] - dL[m] for m in range(j - 20, j)) / 20
    piv = (H + L + C) / 3; rng = H - L
    sup = dict(S1=2 * piv - H, S2=piv - rng, MS12=(2 * piv - H + piv - rng) / 2, CamL4=C - 1.1 * rng / 2)
    res = dict(S1=2 * piv - L, S2=piv + rng, MS12=(2 * piv - L + piv + rng) / 2, CamL4=C + 1.1 * rng / 2)
    # EqDay: highest high from previous day's low to the day start; lowest low from previous day's high
    pa, pb = days[p][1], days[p][2]
    cH = max(Hh[dLi[p]:a]); cL = min(Ll[dHi[p]:a])
    if cH < H: sup["EqDay"] = cH - rng
    if cL > L: res["EqDay"] = cL + rng
    # EqZZ: swings confirmed before a
    known = [s for s in zz04 if s[2] < a]
    if len(known) >= 3:
        A, B, Cp = known[-3:]
        if A[1] == "H" and Cp[1] == "H": sup["EqZZ"] = Hh[Cp[0]] - (Hh[A[0]] - Ll[B[0]])
        if A[1] == "L" and Cp[1] == "L": res["EqZZ"] = Ll[Cp[0]] + (Hh[B[0]] - Ll[A[0]])
    op = Cc[a - 1] if a > 0 else Cc[a]
    st_s = (dR[p] is not None and dR[p] <= 30) or C <= dE[p] - 1.5 * adr
    st_r = (dR[p] is not None and dR[p] >= 70) or C >= dE[p] + 1.5 * adr
    R, E = 0.4 * adr, 0.15 * adr
    end = min(N, b + 288)
    for side, lv, st in (("sup", sup, st_s), ("res", res, st_r)):
        for f, L0 in lv.items():
            for off in OFFS:
                lev = L0 + off if side == "sup" else L0 - off
                if side == "sup" and lev > op - 5: continue
                if side == "res" and lev < op + 5: continue
                ti = next((i for i in range(a, b) if (Ll[i] <= lev if side == "sup" else Hh[i] >= lev)), None)
                if ti is None: continue
                turn = 0
                for i in range(ti, end):
                    if side == "sup":
                        if Ll[i] <= lev - E: break
                        if i > ti and Hh[i] >= lev + R: turn = 1; break
                    else:
                        if Hh[i] >= lev + E: break
                        if i > ti and Ll[i] <= lev - R: turn = 1; break
                for s in (["all", "stretched"] if st else ["all"]):
                    c_ = prof[(f, s, 0)][off]; c_[0] += 1; c_[1] += turn
                if key == datetime(2026, 12, 4).date() and off == 0 and side == "sup":
                    case.append((f, round(lev, 1), T[ti].strftime("%H:%M"), turn))
    # recall: major turns (zigzag 1 ADR) whose extreme falls on this day
    for s_ in zz10:
        i, kind, ci = s_
        if not (a <= i < b): continue
        lv, st = (sup, st_s) if kind == "L" else (res, st_r)
        x = Ll[i] if kind == "L" else Hh[i]
        for f, L0 in lv.items():
            for off in OFFS:
                lev = L0 + off if kind == "L" else L0 - off
                hit = abs(x - lev) <= 3
                for s in (["all", "stretched"] if st else ["all"]):
                    c_ = recall[(f, s)][off]; c_[0] += 1; c_[1] += hit

def wil(k, n):
    if n == 0: return (0, 0, 0)
    pp = k / n; z = 1.96; d = 1 + z * z / n; c = (pp + z * z / (2 * n)) / d; h = z * math.sqrt(pp * (1 - pp) / n + z * z / (4 * n * n)) / d
    return pp, c - h, c + h
print("4 Dec support levels at offset 0 (level, first touch, turned?):", case)
for title, tab in (("TEST 1 - turn rate on first touch, by offset from the projected level (pips)", prof),):
    print("\n" + title)
    print("family    ctx        " + " ".join(f"{o_:>6}" for o_ in OFFS))
    for f in FAM:
        for s in ("all", "stretched"):
            row = tab[(f, s, 0)]
            print(f"{f:8s}  {s:9s}  " + " ".join(f"{(row[o_][1]/row[o_][0]*100 if row[o_][0] else 0):5.1f}%" for o_ in OFFS))
            print(f"{'':8s}  {'n':9s}  " + " ".join(f"{row[o_][0]:>6}" for o_ in OFFS))
            z = row[0]; far = [row[o_] for o_ in OFFS if abs(o_) >= 15]
            fk = sum(x[1] for x in far); fn = sum(x[0] for x in far)
            p0, lo0, hi0 = wil(z[1], z[0]); pf, lof, hif = wil(fk, fn)
            print(f"{'':8s}  -> at 0: {p0*100:.1f}% [{lo0*100:.1f}-{hi0*100:.1f}] vs |offset|>=15: {pf*100:.1f}% [{lof*100:.1f}-{hif*100:.1f}]")
print("\nTEST 2 - share of major turns (1 ADR zigzag) within 3 pips of level + offset")
print("family    ctx        " + " ".join(f"{o_:>6}" for o_ in OFFS))
for f in FAM:
    for s in ("all", "stretched"):
        row = recall[(f, s)]
        print(f"{f:8s}  {s:9s}  " + " ".join(f"{(row[o_][1]/row[o_][0]*100 if row[o_][0] else 0):5.1f}%" for o_ in OFFS) + f"   (n turns {row[0][0]})")

# TEST 3 - does the 06:13-type context at the day's start make a major turn that day more likely?
# Contexts known at the open: S = stretched (as above); W = the week had already used >= 95% of its 10-week
# average range at the open. Outcome: the day holds a major (1 ADR zigzag) low for down-contexts / high for up.
zl = {i for i, k_, _ in zz10 if k_ == "L"}; zh = {i for i, k_, _ in zz10 if k_ == "H"}
wk = {}
for j, (key, a, b) in enumerate(days):
    wk.setdefault(key.isocalendar()[:2], []).append(j)
wkeys = sorted(wk)
rows = {}
for j in range(70, len(days)):
    key, a, b = days[j]; p = j - 1; adr = sum(dH[m] - dL[m] for m in range(j - 20, j)) / 20
    wkk = key.isocalendar()[:2]; wi = wkeys.index(wkk)
    prev_w = [wk[w_] for w_ in wkeys[max(0, wi - 10):wi]]
    awr = sum(max(dH[m] for m in js) - min(dL[m] for m in js) for js in prev_w) / len(prev_w)
    sofar = [m for m in wk[wkk] if m < j]
    wused = (max(dH[m] for m in sofar) - min(dL[m] for m in sofar)) / awr if sofar else 0
    C = dC[p]
    for side in ("down", "up"):
        st = ((dR[p] <= 30) or C <= dE[p] - 1.5 * adr) if side == "down" else ((dR[p] >= 70) or C >= dE[p] + 1.5 * adr)
        trend = C < dE[p] if side == "down" else C > dE[p]
        if not trend: continue
        W = wused >= 0.95
        hit = any(i in (zl if side == "down" else zh) for i in range(a, b))
        for lab, cond in (("in a trend (close beyond daily EMA20)", True), ("stretched", st), ("week range >= 95%", W),
                          ("stretched AND week range >= 95%", st and W), ("neither", not st and not W)):
            if cond:
                r_ = rows.setdefault(lab, [0, 0]); r_[0] += 1; r_[1] += hit
print("\nTEST 3 - share of days (in the trend's direction) that hold a major 1-ADR turn, by context at the open")
for lab, (n_, k_) in rows.items():
    p0, lo0, hi0 = wil(k_, n_); print(f"  {lab:40s} {k_:>4}/{n_:<4} = {p0*100:5.1f}%  [{lo0*100:.1f}-{hi0*100:.1f}]")
