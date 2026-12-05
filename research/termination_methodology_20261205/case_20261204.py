"""METHOD.md v1 applied at 4 Dec 2026 06:13 UTC (decision on the 06:05-06:10 candle). Sections 1-3 use only candles
finished by 06:13. Section 4 (marked AFTER THE FACT) shows confirmation and the actual end. Read-only."""
import sys, bisect
from datetime import datetime, timezone, timedelta
from tm import *
M = Market()
T = datetime(2026, 12, 4, 6, 13, tzinfo=timezone.utc)
t = bisect.bisect_right(M.T, T - timedelta(minutes=5)) - 1
f = lambda i: f"{M.T[i]:%a %d %b %H:%M}"
print(f"decision candle {f(t)} close {M.C[t]}; ADR {M.ADR(t):.1f}, AWR {M.AWR(t):.1f}\n")
SW = {k: zigzag(M, k) for k in (0.25, 1.0, 2.0)}
for deg, fac in (("PRIMARY (1 ADR zigzag)", 1.0), ("HIGHER (2 ADR zigzag)", 2.0)):
    sw = [s for s in SW[fac] if s[2] <= t]
    print(f"== {deg}: last swings confirmed by 06:13:")
    for i, k, c in sw[-5:]:
        print(f"   {k} {M.H[i] if k=='H' else M.L[i]:.1f} at {f(i)} (confirmed {f(c)})")
o, d = active_move(M, SW[fac], t)
for deg, fac in (("PRIMARY", 1.0), ("HIGHER", 2.0)):
    o, d = active_move(M, SW[fac], t)
    W = waves(M, o, t, d, M.ADR(t))
    print(f"\n== {deg} active move: {d} from {M.H[o] if d=='down' else M.L[o]:.1f} at {f(o)}; wave in progress: {W['wave']} ({W['state']})")
    for leg in W["legs"] + [W["cur"]]:
        st, sp, en, ep, kind = leg
        hrs = (M.T[en] - M.T[st]).total_seconds() / 3600 if en is not None else 0
        print(f"   {kind:10s} {sp:.1f} ({f(st)}) -> {ep:.1f} ({f(en) if en is not None else '-'}): {abs(sp-ep):.1f} pips, {hrs:.1f} h"
              + (f", retraces {abs(sp-ep)/abs(prev):.1%} of the impulse" if kind == "correction" else ""))
        if kind == "impulse": prev = sp - ep
    print("   Elliott checks:", elliott_checks(W, d))
    if deg == "PRIMARY": WP, dP, oP = W, d, o
    else: WH, dH_, oH = W, d, o
ext = WP["cur"][3]; a = M.ADR(t)
P = projections(WP, dP) + range_projections(M, t, dP)
if dH_ == dP: P += projections(WH, dH_, "_htf")
print(f"\n== A. PROJECTIONS (current extreme {ext:.1f}; kept if beyond it and within 1.5 ADR = {1.5*a:.1f} pips)")
for fam, name, px in sorted(P, key=lambda p: -p[2]):
    keep = (px - ext) * (-1 if dP == "down" else 1) > 0 and abs(px - ext) <= 1.5 * a
    print(f"   {fam:12s} {name:22s} {px:9.1f} {'' if keep else '(not used: behind the extreme or too far)'}")
Z = zone(P, dP, ext, a)
print("\n== TERMINATION ZONE:", None if Z is None else
      f"{Z['price']:.1f} (zone {Z['lo']:.1f}-{Z['hi']:.1f}); families {Z['families']}; sources {Z['sources']}; independent: {Z['independent']}")
if Z:
    for m in Z["members"]: print("     member", m[0], m[1], round(m[2], 1))
print("\n== B. EXHAUSTION READINGS at 06:13")
for k, v in exhaustion(M, WP, dP, t, oP).items(): print(f"   {k}: {v}")
print("\n== 4. AFTER THE FACT (not part of the prediction)")
end_i = next(i for i, k, c in SW[1.0] if i > t)
print(f"   the primary move ended at {M.L[end_i] if dP=='down' else M.H[end_i]:.1f} at {f(end_i)}")
if Z:
    c = confirmation(M, Z, dP, t, min(M.N, t + 288), SW[0.25])
    for k, v in c.items(): print(f"   {k}: {f(v) if v is not None else None}" + (f" price {M.C[v]:.1f}" if v is not None else ""))
