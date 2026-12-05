"""Competing wave counts at 4 Dec 06:13 and every standard projection each one gives. The counts use swing points
fixed before 06:13 (recon_waves.py). Section 'after' uses later candles and is labelled. Read-only."""
from datetime import datetime, timezone, timedelta
from tm import *
r = lambda x: round(x, 1)
def proj(start, legs, ratios, s=-1): return [(f"{k}x{n}", r(start + s * k * L)) for n, L in legs for k in ratios]
print("A. INTERMEDIATE COUNT from 13503.1 (1 ADR swings): W1 13503.1->13334.0 = 169.1; W2 -> 13458.6 (73.7%, 34.6 h, sharp);"
      "\n   W3 13458.6->13010.1 = 448.5 (2.65 x W1: extended); W4 -> 13134.7 (27.8% of W3, 90.5 h, sideways: alternation);"
      " W4 high below W1 low (13334.0): no overlap")
W1, W13 = 169.1, 13503.1 - 13010.1
print("   W5 from 13134.7, guideline 'W3 extended -> W5 = W1 or 0.618 W1':", proj(13134.7, [("W1", W1)], (0.618, 1.0)))
print("   other standard W5 ratios:", proj(13134.7, [("W1", W1)], (1.272, 1.618)) + proj(13134.7, [("W1..W3", W13)], (0.382, 0.618)))
print("\nB. SUB-COUNT OF W5 from 13134.7: (i) ->13013.9 = 120.8 (74.8 h); (ii) ->13092.4 = 78.5 (65.0%, 19.5 h);"
      "\n   (iii) 13092.4->12951.5 = 140.9 (1.166 x (i), 67.5 h); (iv) ->12990.5 = 39.0 (27.7% of (iii), 3.7 h); (iv) high below (i) low 13013.9: no overlap;"
      "\n   (v) in progress from 12990.5 (low so far 12943.1 = 47.4)")
print("   (v) by the equality guideline:", proj(12990.5, [("(i)", 120.8)], (0.618, 1.0)))
print("   (v) by the (i)-(iii) guideline:", proj(12990.5, [("(i)..(iii)", 13134.7 - 12951.5)], (0.382, 0.618)))
print("   (v) as an extended fifth:", proj(12990.5, [("(iii)", 140.9)], (1.0, 1.618)))
print("   sub-channel line ((ii)-(iv), parallel through (iii)) 06:00 12909.3, 10:00 12901.2  [recon_waves.py]")
print("\nC. (iii) STILL IN PROGRESS (0.5 ADR swings: 12951.5->12990.5 = 39.0 < 0.5 ADR 39.5, so no (iv) yet)")
print("   (iii) from 13092.4:", proj(13092.4, [("(i)", 120.8)], (1.618, 2.618)), "-> then (iv) and (v) still to come")
print("\nD. LAST SEGMENT AS AN ENDING DIAGONAL from 13018.0: 1 = 61.3, 2 -> 12981.2, 3 = 29.7, 4 -> 12990.5")
print("   contracting needs 3<1 (yes), 4<2 (24.5 vs 39.0: NO); expanding needs 3>1 (NO) -> neither: rejected by rule")
print("\nE. HIGHER DEGREE (2 ADR swings): top 13868.5 (27 Jan 26); 10-month range 13135.9-13711.6 (lows 13256.8, 13157.7, 13139.9, 13135.9);"
      "\n   Nov: decline from 13503.1 broke the range floor 13135.9 on 18 Nov")
print("   2025-26 rally 12099.2 -> 13868.5 (1769.3) retracements:", [(k, r(13868.5 - k * 1769.3)) for k in (0.382, 0.5, 0.618)])
print("   range breakdown measured move (floor - height):", r(13135.9 - (13711.6 - 13135.9)))
# after the fact
M = Market(); f = lambda i: f"{M.T[i]:%a %d %b %H:%M}"
a = next(i for i in range(M.N) if M.T[i] >= datetime(2026, 12, 4, 6, 10, tzinfo=timezone.utc))
lo = min(range(a, M.N), key=lambda i: M.L[i])
first = lambda cond: next((i for i in range(a, M.N) if cond(i)), None)
print("\nAFTER THE FACT (not used above)")
print(f"   low {M.L[lo]:.1f} at {f(lo)}")
for lab, lvl in (("(iv) high 12990.5 exceeded (five complete)", 12990.5), ("(i) low 13013.9 regained", 13013.9), ("13000", 13000.0)):
    i = first(lambda i: M.H[i] > lvl and i > lo); print(f"   {lab}: {f(i) if i else 'not by end of data'}")
print(f"   last candle in the data: {f(M.N-1)} close {M.C[-1]:.1f}; high after the low {max(M.H[lo:]):.1f}")
k = M.bar_at(M.h4, lo)
for kk in range(k - 3, min(k + 4, len(M.h4['c']))):
    s = td_state(M.h4, kk)
    print(f"   4h bar {datetime.fromtimestamp(M.h4['ep'][kk], timezone.utc):%d %H:%M}: setup {s['setup']['buy']}, Combo {s['combo']['buy']}, Sequential {s['seq']['buy']}")
