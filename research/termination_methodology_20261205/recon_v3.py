"""Recommended method (METHOD_V3.md) applied to 4 Dec 06:13: wave nesting by counter-move rank, the two competing
fourth-wave readings, rule bounds, projections by extension status, and momentum on the timeframe each degree's
oscillator guideline selects (the wave spans about 100-150 bars). Candles finished by 06:13 only. Read-only."""
from datetime import datetime, timezone
from tm import Market
P = lambda s: datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
T = P("2026-12-04T06:13"); M = Market(until=T); t = M.N - 1
print(f"ADR20 at 4 Dec: {M.ADR(t):.1f} pips; low so far 12943.1 (05:40)")
idx = lambda s: next(i for i in range(M.N) if M.T[i] >= P(s))
def ewo(minutes):
    B = M._bars(minutes); med = [(h + l) / 2 for h, l in zip(B["h"], B["l"])]
    s = lambda n, k: sum(med[max(0, k-n+1):k+1]) / min(n, k+1)
    B["ewo"] = [s(5, k) - s(35, k) for k in range(len(med))]; return B
def at(B, s):  # oscillator value of the bar holding time s, if closed by 06:13
    k = M.bar_at(B, idx(s)); kc = M.last_closed(B, t); k = min(k, kc); return B["ewo"][k]
# 1. timeframe each wave's oscillator guideline selects: bars spanned on 30m / 1h / 4h
waves = {"intermediate five from 13503.1": ("2026-11-04T13:10", None),
         "minor five from 13134.7 (count B)": ("2026-11-27T12:15", None),
         "wave 5 from 13092.4 (count E)": ("2026-12-01T10:30", None)}
print("\nbars spanned to 06:13 (guideline: about 100-150 bars on the chart used for that wave's oscillator)")
for nm, (s, _) in waves.items():
    n5 = t - idx(s) + 1
    print(f"   {nm:36s} 5m {n5:5d}  30m {n5/6:6.0f}  1h {n5/12:5.0f}  4h {n5/48:4.0f}")
# 2. momentum at the impulse extremes, per degree
pts = {"intermediate W1 13334.0": "2026-11-08T21:55", "intermediate W3 13010.1": "2026-11-23T17:45",
       "B (i) 13013.9": "2026-11-30T15:00", "B (iii) / E 3 12951.5": "2026-12-03T09:10",
       "E 1 13007.4": "2026-12-01T22:00", "newest low 12943.1": "2026-12-04T05:40"}
O = {m: ewo(m) for m in (30, 60, 240)}
print("\n5/35 oscillator (median price) at each impulse extreme")
for nm, s in pts.items():
    print(f"   {nm:26s} 30m {at(O[30], s):7.1f}   1h {at(O[60], s):7.1f}   4h {at(O[240], s):7.1f}")
# 3. counts and projections
def show(name, w1, w3, s4, ext_low, rules):
    print(f"\n{name}: wave 1 {w1:.1f}, wave 3 {w3:.1f} ({w3/w1:.3f} x 1), wave 5 from {s4:.1f}; {rules}")
    pr = [("0.618 x 1", s4 - 0.618*w1), ("1.0 x 1", s4 - w1), ("1.618 x 1", s4 - 1.618*w1)]
    return pr
B1, B2s, B3s, B3e, B4e = 13134.7, 13013.9, 13092.4, 12951.5, 12990.5
w1, w3 = B1 - B2s, B3s - B3e; net = B1 - B3e
print(f"\nCOUNT B  W4 ended 13134.7 (27 Nov, simple); minor five from it: (i) {w1:.1f}, (ii) 78.5, (iii) {w3:.1f} = {w3/w1:.3f} x (i), (iv) 39.0, (v) from 12990.5")
print("   rules: (ii) < 100% of (i); (iii) > (i); (iv) high 12990.5 below (i) low 13013.9: all met")
print("   extension status: (iii) is not extended (1.17 x (i)); neither (i) nor (iii) extended -> the guideline expects (v) to extend")
for nm, v in [("non-extended (v): 0.618 x (i)", B4e - 0.618*w1), ("0.382 x net (i)-(iii)", B4e - 0.382*net),
              ("1.0 x (i) (equality)", B4e - w1), ("0.618 x net (i)-(iii)", B4e - 0.618*net),
              ("extended (v): 1.0 x net (i)-(iii)", B4e - net), ("extended (v): 1.618 x net (i)-(iii)", B4e - 1.618*net)]:
    print(f"      {nm:40s} {v:8.1f}")
E1s, E1e, E2e, E3e, E4e = 13092.4, 13007.4, 13035.6, 12951.5, 12990.5
e1, e3 = E1s - E1e, E2e - E3e; enet = E1s - E3e
print(f"\nCOUNT E  W4 a sideways flat 13010.1 -> 13134.7 -> 13013.9 -> 13092.4 (B = {((13134.7-13013.9)/124.6)*100:.0f}% of A; C = {78.5/124.6*100:.0f}% of A)")
print(f"   wave 5 from 13092.4: 1 {e1:.1f}, 2 28.2 ({28.2/e1*100:.0f}%), 3 {e3:.1f} = {e3/e1:.3f} x 1, 4 39.0 ({39.0/e3*100:.0f}% of 3), 5 from 12990.5")
print(f"   rules: 4 high 12990.5 below 1 low 13007.4: met; 3 ({e3:.1f}) < 1 ({e1:.1f}) so 5 must stay shorter than 3: hard limit {E4e - e3:.1f}")
for nm, v in [("0.618 x 1", E4e - 0.618*e1), ("0.382 x net 1-3", E4e - 0.382*enet), ("1.0 x 1 (equality)", E4e - e1),
              ("0.618 x net 1-3", E4e - 0.618*enet), ("rule limit (5 < 3)", E4e - e3)]:
    print(f"      {nm:40s} {v:8.1f}")
print("\nINTERMEDIATE (both counts): W1 169.1, W3 448.5 (2.65 x W1, extended) -> W5 guideline 1.0 x W1 / 0.618 x W1")
for s4, nm in ((13134.7, "B: W4 end 13134.7"), (13092.4, "E: W4 end 13092.4")):
    print(f"   {nm}: 0.618 x W1 {s4-0.618*169.1:.1f}  1.0 x W1 {s4-169.1:.1f}  1.272 x W1 {s4-1.272*169.1:.1f}  0.382 x W1-W3 {s4-0.382*(13503.1-13010.1):.1f}")
print("\nHIGHER DEGREE from 13675.5 (21 Aug): A 13675.5->13135.9 = 539.6, B -> 13503.1 = 367.2 (68%), C from 13503.1")
for r in (1.0, 1.272, 1.618): print(f"   C = {r} x A: {13503.1 - r*539.6:.1f}")
# 4. oscillator retracement during each corrective wave (wave 4 should pull the oscillator back toward or through zero)
def rng(B, s, e):
    k0 = M.bar_at(B, idx(s)); k1 = min(M.bar_at(B, idx(e)), M.last_closed(B, t)); return max(B["ewo"][k0:k1+1])
print("\noscillator during corrections: the impulse's peak reading, and the highest reading during the correction")
for nm, m, peak, s, e in [("intermediate W2 (4h)", 240, "2026-11-08T21:55", "2026-11-08T21:55", "2026-11-10T08:30"),
                          ("intermediate W4, B: to 13134.7 (4h)", 240, "2026-11-23T17:45", "2026-11-23T17:45", "2026-11-27T12:15"),
                          ("intermediate W4, E: to 13092.4 (4h)", 240, "2026-11-23T17:45", "2026-11-23T17:45", "2026-12-01T10:30"),
                          ("B (ii) (1h)", 60, "2026-11-30T15:00", "2026-11-30T15:00", "2026-12-01T10:30"),
                          ("B (iv) (1h)", 60, "2026-12-03T09:10", "2026-12-03T09:10", "2026-12-03T12:50"),
                          ("E 2 (30m)", 30, "2026-12-01T22:00", "2026-12-01T22:00", "2026-12-02T11:45"),
                          ("E 4 (30m)", 30, "2026-12-03T09:10", "2026-12-03T09:10", "2026-12-03T12:50")]:
    print(f"   {nm:38s} impulse end {at(O[m], peak):7.1f}  highest in correction {rng(O[m], s, e):7.1f}")
k = M.last_closed(O[240], t); print(f"   4h oscillator, last closed bar at 06:13: {O[240]['ewo'][k]:.1f}; lowest since 13 Nov: {min(O[240]['ewo'][M.bar_at(O[240], idx('2026-11-13T00:00')):k+1]):.1f}")
# 5. the oscillator's own extreme inside each impulse wave (the guideline compares these extremes, not the reading at the price low)
def lo(B, s, e):
    k0 = M.bar_at(B, idx(s)); k1 = min(M.bar_at(B, idx(e)), M.last_closed(B, t)); return min(B["ewo"][k0:k1+1])
print("\nlowest oscillator reading inside each impulse wave (wave 3 should hold the extreme; wave 5 a smaller one = divergence)")
for nm, m, segs in [("intermediate (4h)", 240, [("W1", "2026-11-04T13:10", "2026-11-08T21:55"), ("W3", "2026-11-10T08:30", "2026-11-23T17:45"),
                                                ("W5 so far, B", "2026-11-27T12:15", "2026-12-04T06:05"), ("W5 so far, E", "2026-12-01T10:30", "2026-12-04T06:05")]),
                    ("minor B (1h)", 60, [("(i)", "2026-11-27T12:15", "2026-11-30T15:00"), ("(iii)", "2026-12-01T10:30", "2026-12-03T09:10"),
                                          ("(v) so far", "2026-12-03T12:50", "2026-12-04T06:05")]),
                    ("wave 5, E (30m)", 30, [("1", "2026-12-01T10:30", "2026-12-01T22:00"), ("3", "2026-12-02T11:45", "2026-12-03T09:10"),
                                             ("5 so far", "2026-12-03T12:50", "2026-12-04T06:05")])]:
    print(f"   {nm:18s} " + "   ".join(f"{a} {lo(O[m], s, e):7.1f}" for a, s, e in segs))
