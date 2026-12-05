"""Counter-moves inside a down move, ranked by size (no threshold). A counter-move is a rise from a running low to the
highest high before that low is broken again. Prints each with its size, duration and position, from candles
finished by the decision time. Read-only."""
import sys
from datetime import datetime, timezone
from tm import Market
P = lambda s: datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
T = P(sys.argv[3]) if len(sys.argv) > 3 else P("2026-12-04T06:13")
S, E = P(sys.argv[1]), P(sys.argv[2])
M = Market(until=T)
a = next(i for i in range(M.N) if M.T[i] >= S); b = next((i for i in range(M.N) if M.T[i] > E), M.N)
H, L = M.H, M.L
f = lambda i: f"{M.T[i]:%a %d %H:%M}"
cms = []; lo = a; hi = None
for i in range(a, b):
    if L[i] < L[lo]:
        if hi is not None and H[hi] - L[lo] > 0: cms.append((H[hi] - L[lo], lo, hi))
        lo, hi = i, None
    elif i > lo and (hi is None or H[i] > H[hi]): hi = i
if hi is not None: cms.append((H[hi] - L[lo], lo, hi, "open"))
print(f"move {H[a]:.1f} {f(a)} -> low {min(L[a:b]):.1f}; counter-moves ranked:")
for c in sorted(cms, reverse=True)[:12]:
    print(f"   {c[0]:6.1f} pips  low {L[c[1]]:.1f} {f(c[1])} -> high {H[c[2]]:.1f} {f(c[2])}  {c[2]-c[1]:4d} bars{'  (open)' if len(c)>3 else ''}")
