"""4 Dec 06:13: chronological structure and competing wave interpretations. Candles finished by 06:13 only.
Prints swing points of every degree used, leg sizes/ratios/durations, momentum (EWO 5/35 on median price, MACD 12/26/9,
RSI14) at each wave extreme on 4h and 1h, and the Elliott base channel. Read-only."""
from datetime import datetime, timezone, timedelta
from tm import *
T = datetime(2026, 12, 4, 6, 13, tzinfo=timezone.utc)
M = Market(until=T); t = M.N - 1
f = lambda i: f"{M.T[i]:%a %d %b %y %H:%M}"
def at(px, lo, hi, kind):
    """index of the candle holding price extreme px between two times (kind 'H' or 'L')."""
    a = next(i for i in range(M.N) if M.T[i] >= lo); b = next((i for i in range(M.N) if M.T[i] >= hi), M.N)
    rng = range(a, b)
    return max(rng, key=lambda i: M.H[i]) if kind == "H" else min(rng, key=lambda i: M.L[i])
P = lambda s: datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
# higher-degree context: rally low/high and the decline since
top = at(None, P("2025-06-01"), P("2026-12-01"), "H"); lo25 = at(None, P("2024-06-01"), P("2025-06-01"), "L")
print(f"context: 2025 low {M.L[lo25]:.1f} {f(lo25)}; top {M.H[top]:.1f} {f(top)}")
for name, fac in (("2 ADR", 2.0), ("1 ADR", 1.0), ("0.5 ADR", 0.5)):
    sw = [s for s in zigzag(M, fac) if s[2] <= t and s[0] >= top - 5]
    print(f"\nzigzag {name} swings since the top (price, time, confirmed):")
    prev = None
    for i, k, c in sw:
        px = M.H[i] if k == "H" else M.L[i]
        extra = f"  leg {abs(px-prev[0]):6.1f} pips {(M.T[i]-M.T[prev[1]]).total_seconds()/3600:6.1f} h" if prev else ""
        print(f"   {k} {px:8.1f} {f(i)} (conf {f(c)}){extra}"); prev = (px, i)
# momentum
def osc(B):
    med = [(h + l) / 2 for h, l in zip(B["h"], B["l"])]
    s5 = [sum(med[max(0, k-4):k+1]) / min(5, k+1) for k in range(len(med))]
    s35 = [sum(med[max(0, k-34):k+1]) / min(35, k+1) for k in range(len(med))]
    return [a - b for a, b in zip(s5, s35)]
for B in (M.h4, M.h1): B["ewo"] = osc(B)
def mom(i, label):
    out = []
    for nm, B in (("4h", M.h4), ("1h", M.h1)):
        k = min(M.bar_at(B, i), M.last_closed(B, t))
        out.append(f"{nm}: EWO {B['ewo'][k]:6.1f} MACDh {B['hist'][k]:6.2f} line {B['hist'][k]*0:.0f}RSI {B['rsi'][k]:4.1f}")
    print(f"   {label:34s} " + " | ".join(out))
pts = [("top", P("2025-06-01"), P("2026-12-01"), "H")]
named = [("13503.1 high (4 Nov)", "2026-11-04", "2026-11-05", "H"), ("13334.0 low (8 Nov)", "2026-11-06", "2026-11-09", "L"),
         ("13458.6 high (10 Nov)", "2026-11-10", "2026-11-11", "H"), ("13010.1 low (23 Nov)", "2026-11-23", "2026-11-24", "L"),
         ("13134.7 high (27 Nov)", "2026-11-27", "2026-11-28", "H"), ("13013.9 low (30 Nov)", "2026-11-30", "2026-12-01", "L"),
         ("13092.4 high (1 Dec)", "2026-12-01", "2026-12-01T18:00", "H"), ("13000.4 low (2 Dec)", "2026-12-02", "2026-12-02T20:00", "L"),
         ("12951.5 low (3 Dec)", "2026-12-03", "2026-12-03T12:00", "L"), ("12990.5 high (3 Dec)", "2026-12-03T10:00", "2026-12-03T20:00", "H"),
         ("12943.1 low (4 Dec)", "2026-12-04", "2026-12-04T06:10", "L")]
print("\nmomentum at each candidate wave extreme (bar containing it; capped at the last finished bar)")
IDX = {}
for lab, a, b, k in named:
    i = at(None, P(a), P(b), k); IDX[lab.split()[0]] = i; mom(i, lab + f" [{M.H[i] if k=='H' else M.L[i]:.1f}]")
# Elliott base channel for the intermediate count: line W2 end -> W4 end, parallel through W3 end
i2, i4, i3 = IDX["13458.6"], IDX["13134.7"], IDX["13010.1"]
slope = (M.H[i4] - M.H[i2]) / (M.T[i4] - M.T[i2]).total_seconds()
def line_at(ts, base_i, base_px): return base_px + slope * (ts - M.T[base_i]).total_seconds()
for hh in ("2026-12-04T06:00", "2026-12-04T10:00", "2026-12-04T14:00", "2026-12-07T08:00"):
    print(f"   channel lower line (parallel to W2-W4 through W3) at {hh}: {line_at(P(hh), i3, M.L[i3]):.1f}")
# the same for the sub-count of wave 5: (ii) 13092.4 -> (iv) 12990.5, parallel through (iii) 12951.5
j2, j4, j3 = IDX["13092.4"], IDX["12990.5"], IDX["12951.5"]
slope = (M.H[j4] - M.H[j2]) / (M.T[j4] - M.T[j2]).total_seconds()
for hh in ("2026-12-04T06:00", "2026-12-04T10:00", "2026-12-04T14:00"):
    print(f"   sub-channel ((ii)-(iv), through (iii)) at {hh}: {line_at(P(hh), j3, M.L[j3]):.1f}")
