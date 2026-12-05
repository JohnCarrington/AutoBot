"""Could 12925.6 (daily S1/S2 midpoint) and 12925.4 (equal leg) be computed before the external analyst's 06:13 call on 4 Dec?
Only 5m candles that had ENDED by 06:13 UTC are used. Read-only. Sell (chart) price unless stated."""
import sys
sys.path.insert(0, "/home/autobot/worktrees/autobot-host-exhaustion/research/trend_termination_analysis_20261204")
from load import *
T = P("2026-12-04T06:13:00Z")
c5 = [c for c in five(T) if c["t"] >= P("2026-11-25T00:00:00Z")]
assert c5[-1]["e"] <= T
print(f"candles used end at {c5[-1]['e']:%d %b %H:%M} UTC (last close {c5[-1]['sc']}); nothing later is read\n")

def ext(lo, hi, f, side="s"):
    w = [c for c in c5 if lo <= c["t"] < hi]
    h = max(w, key=lambda c: c[side + "h"]); l = min(w, key=lambda c: c[side + "l"])
    return h[side + "h"], h["t"], l[side + "l"], l["t"], w[-1][side + "c"], w[-1]["e"]

print("A. DAILY PIVOT S1/S2 MIDPOINT, by day definition and price side")
print("   midpoint = (S1+S2)/2 = L - (H-C)/2")
for name, lo, hi in (("UK/UTC midnight day 3 Dec (bot's)", "2026-12-03T00:00", "2026-12-04T00:00"),
                     ("New York close day (22:00 UTC)", "2026-12-02T22:00", "2026-12-03T22:00")):
    for side, lab in (("s", "sell"), ("b", "buy")):
        H, th, L, tl, C, tc = ext(P(lo + ":00Z"), P(hi + ":00Z"), None, side)
        p = (H + L + C) / 3; s1 = 2 * p - H; s2 = p - (H - L)
        print(f"   {name:36s} {lab}: H {H:.1f} ({th:%d %H:%M}) L {L:.1f} ({tl:%d %H:%M}) C {C:.1f} (at {tc:%d %H:%M})"
              f" -> S1 {s1:.1f} S2 {s2:.1f} mid {(s1+s2)/2:.1f}; known from {tc:%d %b %H:%M}")
    # mid price
    Hs, _, Ls, _, Cs, _ = ext(P(lo + ":00Z"), P(hi + ":00Z"), None, "s"); Hb, _, Lb, _, Cb, _ = ext(P(lo + ":00Z"), P(hi + ":00Z"), None, "b")
    H, L, C = (Hs + Hb) / 2, (Ls + Lb) / 2, (Cs + Cb) / 2; p = (H + L + C) / 3
    print(f"   {name:36s} mid (approx.): S1/S2 midpoint {((2*p-H)+(p-(H-L)))/2:.1f}")

print("\nB. EQUAL LEG: which points, when they were fixed, and whether any objective swing rule produces them")
H, th, L, tl, C, tc = ext(P("2026-12-03T00:00:00Z"), P("2026-12-04T00:00:00Z"), None)
cpt = max((c for c in c5 if tl < c["t"] < T), key=lambda c: c["sh"])
print(f"   leg A->B used: 13016.6 -> 12951.5 = the 3 Dec UK-day high ({th:%H:%M}) and low ({tl:%H:%M}): its daily RANGE, {H-L:.1f}")
print(f"   C = highest high after B and before 06:13: {cpt['sh']:.1f} at {cpt['t']:%d %H:%M}; D = C - range = {cpt['sh']-(H-L):.1f}")
lo_after = min(c["sl"] for c in c5 if cpt["t"] < c["t"])
print(f"   C was confirmed (price fell {cpt['sh']-lo_after:.1f} from it, broke B at 05:35) before 06:13; D not yet reached (low so far {lo_after:.1f})")
# the actual swing high before 13016.6
low2 = min((c for c in c5 if P("2026-12-02T12:00:00Z") <= c["t"] < P("2026-12-02T20:00:00Z")), key=lambda c: c["sl"])
pre = [c for c in c5 if low2["t"] < c["t"] < P("2026-12-03T01:00:00Z")]
hh = max(pre, key=lambda c: c["sh"]); print(f"   true high of that bounce: {hh['sh']:.1f} at {hh['t']:%d %H:%M} (the 3 Dec day high is the 00:00 open bar)")

def zigzag(bars, thr):
    """classic close-free zigzag on 5m highs/lows; returns confirmed swings (price, time, 'H'/'L', confirmed_at)"""
    sw = []; d = 0; hi = bars[0]; lo = bars[0]
    for c in bars:
        if c["sh"] > hi["sh"]: hi = c
        if c["sl"] < lo["sl"]: lo = c
        if d >= 0 and hi["sh"] - c["sl"] >= thr and (d == 0 or True) and (d == 1 or d == 0):
            if d == 1 or d == 0: sw.append((hi["sh"], hi["t"], "H", c["e"])); d = -1; lo = c
        elif d <= 0 and c["sh"] - lo["sl"] >= thr:
            sw.append((lo["sl"], lo["t"], "L", c["e"])); d = 1; hi = c
    return sw
print("\n   Zigzag swings (5m highs/lows) from 1 Dec, and the equal leg each scale gives at 06:13:")
z5 = [c for c in c5 if c["t"] >= P("2026-12-01T00:00:00Z")]
for thr in (10, 15, 17.5, 20, 25, 30, 35, 39, 40, 50):
    sw = zigzag(z5, thr)
    s = [x for x in sw if x[3] <= T]
    txt = " ".join(f"{p:.1f}{k}" for p, t, k, ce in s[-6:])
    # last completed down leg A(H)->B(L) followed by a confirmed C(H)
    legs = [(s[i], s[i+1], s[i+2]) for i in range(len(s) - 2) if s[i][2] == "H" and s[i+1][2] == "L"]
    if legs:
        A, B, Cc = legs[-1]; D = Cc[0] - (A[0] - B[0])
        print(f"   thr {thr:>4}: ...{txt} | A {A[0]:.1f} B {B[0]:.1f} C {Cc[0]:.1f}: equal leg {D:.1f}, 1.272x {Cc[0]-1.272*(A[0]-B[0]):.1f}, 1.618x {Cc[0]-1.618*(A[0]-B[0]):.1f}")
    else:
        print(f"   thr {thr:>4}: ...{txt} | no confirmed A-B-C")

print("\nC. ALL MEASURED-MOVE CANDIDATES AN ANALYST COULD FORM AT 06:13 (swings of thr 15-50 above, plus the day-range leg)")
cands = set()
for thr in (15, 20, 25, 30, 35, 39, 40, 50):
    s = [x for x in zigzag(z5, thr) if x[3] <= T]
    for i in range(len(s) - 2):
        if s[i][2] == "H" and s[i+1][2] == "L" and s[i+2][2] == "H":
            for k in (0.618, 1.0, 1.272, 1.618):
                for Cc in [x for x in s if x[2] == "H" and x[1] > s[i+1][1]][-1:]:
                    D = Cc[0] - k * (s[i][0] - s[i+1][0])
                    if 12850 <= D <= 12943:
                        cands.add(round(D, 1))
                        if abs(D - 12925) <= 3: print(f"   near 12925: thr {thr} A {s[i][0]:.1f} B {s[i+1][0]:.1f} C {Cc[0]:.1f} x{k} -> {D:.1f}")
cands = sorted(cands)
print(f"   {len(cands)} distinct levels between 12850 and 12943: {cands}")
print(f"   within 3 pips of 12925: {[x for x in cands if abs(x-12925) <= 3]}")
