"""Wave structure by the Rule of Similarity and Balance (Neely, Mastering Elliott Wave), no size threshold.

1. Monowaves: a one-bar swing chart (Gann) of 5-minute highs and lows. A bar with a higher high and a higher low
   turns the swing up; a lower high and a lower low turns it down; inside bars are ignored; an outside bar continues
   the current swing. Each swing is one monowave.
2. Similarity: adjacent waves can be the same degree only if the smaller is at least 1/3 of the larger in price OR in
   time (time = number of 5-minute bars, so weekends do not count). A wave failing both against a neighbour is of a
   lower degree than that neighbour.
3. Compaction: the smallest wave that is smaller in price than both neighbours and fails similarity against BOTH is a
   lower-degree link inside the larger move: it and its neighbours are joined into one wave. Repeat until none is left.
   The newest wave is unfinished, so the last counter-wave is only compared with the wave before it (flagged).
Only candles finished by the decision time are used. Read-only.
"""
import sys
from datetime import datetime, timezone
from tm import Market
T = datetime(2026, 12, 4, 6, 13, tzinfo=timezone.utc) if len(sys.argv) < 2 else datetime.fromisoformat(sys.argv[1]).replace(tzinfo=timezone.utc)
START = datetime(2026, 11, 4, 13, 10, tzinfo=timezone.utc)   # 13503.1, the intermediate origin (1 ADR and 2 ADR swing)
M = Market(until=T)
a = next(i for i in range(M.N) if M.T[i] >= START); b = M.N
H, L = M.H, M.L
# 1. monowaves: list of (index, price, kind) turning points
pts = [(a, H[a], "H")]; d = -1; ext = (a, L[a])
for i in range(a + 1, b):
    up = H[i] > H[i-1] and L[i] >= L[i-1]; dn = L[i] < L[i-1] and H[i] <= H[i-1]
    if H[i] > H[i-1] and L[i] < L[i-1]:  # outside bar continues the swing
        up, dn = d == 1, d == -1
    if d == -1:
        if L[i] <= ext[1]: ext = (i, L[i])
        if up and i > ext[0]:
            pts.append((ext[0], ext[1], "L")); d = 1; ext = (i, H[i])
    else:
        if H[i] >= ext[1]: ext = (i, H[i])
        if dn and i > ext[0]:
            pts.append((ext[0], ext[1], "H")); d = -1; ext = (i, L[i])
pts.append((ext[0], ext[1], "L" if d == -1 else "H"))   # unfinished last wave
n0 = len(pts) - 1
def W(p):  # waves from points
    return [(p[k], p[k+1], abs(p[k+1][1]-p[k][1]), p[k+1][0]-p[k][0]) for k in range(len(p)-1)]
def fails(x, y):  # x smaller wave fails similarity against y
    return x[2] < y[2] / 3 and x[3] < y[3] / 3
merges = 0
while True:
    w = W(pts); cand = []
    for k in range(1, len(w) - 1):
        if w[k][2] < w[k-1][2] and w[k][2] < w[k+1][2] and fails(w[k], w[k-1]) and fails(w[k], w[k+1]):
            cand.append((w[k][2], k))
    if not cand: break
    _, k = min(cand)
    del pts[k:k+2]; merges += 1
f = lambda i: f"{M.T[i]:%a %d %H:%M}"
w = W(pts)
print(f"decision time {T:%a %d %b %H:%M}; {n0} monowaves since 13503.1, {merges} compactions, {len(w)} waves left\n")
print("   start                 end                     pips   bars  ratio to previous (price, time)  similar?")
for k, x in enumerate(w):
    r = ""
    if k:
        y = w[k-1]; rp, rt = x[2]/y[2], x[3]/max(y[3],1)
        sm, lg = (x, y) if x[2] < y[2] else (y, x)
        ok = not fails(sm, lg)
        r = f"{rp:6.3f} {rt:6.3f}   {'yes' if ok else 'NO (lower degree)'}"
    last = "  <- unfinished" if k == len(w) - 1 else ""
    print(f"   {x[0][2]} {x[0][1]:8.1f} {f(x[0][0])}  {x[1][2]} {x[1][1]:8.1f} {f(x[1][0])}  {x[2]:6.1f} {x[3]:5d}  {r}{last}")
