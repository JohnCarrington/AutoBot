"""DeMark price projections available at each decision point on 3-4 December 2026 (bars closed by then only).
Writes projections_output.txt. Status of each rule (published / secondary / own interpretation): METHOD.md 3.

1. TD Range Projection (published, DeMark 1994): next bar's projected low and high from the last closed bar.
2. TD Relative Retracement and Magnet Price (published, DeMark 2007): for a reference high, look left to the last
   bar whose high exceeded it, take the lowest low between, retrace by 0.382 / 0.618; magnet = close of the low bar.
   Levels below 100% (extensions) are not published for Relative Retracement; 1.382 / 1.618 shown as interpretation.
3. TD Lines (construction and objective from secondary sources; qualifiers published): Level-1 TD point lows; the
   demand line joins the most recent TD point low to the most recent LOWER TD point low to its left. Downside break =
   a close below the line. Objective = break value minus the greatest distance from a high above the line to the
   line, between the two points (Projector 1). Qualifiers (DeMark): (1) the bar before the break closed up (or down
   but above its open); (2) the break bar opened below the line and traded below its open; (3) the line value is
   below prior close minus prior selling pressure (true high - close).
4. TD Propulsion (secondary sources only): down swing X -> Y, bounce Z retracing more than 23.6% of X-Y;
   Propulsion Down = Z - 0.236 (X - Y); target = Z - 0.472 (X - Y). Variant 25% / 50%.
   X, Y and Z are not defined mechanically in any source read: every TD point high (Level 1-4) on 1h before Y that
   is above Z is shown as a candidate X (own interpretation).
"""
import sys
from datetime import datetime, timedelta, timezone
import bars, td

UTC = timezone.utc
OUT = []
MAXSPAN = 3      # a demand line whose earlier point is more than 3 days back is outside this intraday study


def p(*a): OUT.append(" ".join(str(x) for x in a))
def T(d, h, m=0): return datetime(2026, 12, d, h, m, tzinfo=UTC)
def ft(t): return t.strftime("%a %d %b %H:%M")


def range_projection(b):
    o, h, l, c = b["o"], b["h"], b["l"], b["c"]
    X = (h + 2 * l + c) / 2 if c < o else ((2 * h + l + c) / 2 if c > o else (h + l + 2 * c) / 2)
    return X - h, X - l


def td_points(B, level, kind):
    """indices j with `level` bars on each side all lower (highs) / higher (lows); known only `level` bars later."""
    out = []
    for j in range(level, len(B) - level):
        if kind == "high":
            if all(B[j]["h"] > B[j - k]["h"] and B[j]["h"] > B[j + k]["h"] for k in range(1, level + 1)): out.append(j)
        else:
            if all(B[j]["l"] < B[j - k]["l"] and B[j]["l"] < B[j + k]["l"] for k in range(1, level + 1)): out.append(j)
    return out


def demand_line_breaks(B, at, level=1, since=None):
    """Downside breaks of TD demand lines, using only bars known by `at`. Returns list of dicts."""
    Bk = [b for b in B if b["known"] <= at]
    pts = td_points(Bk, level, "low")
    res = []
    for n in range(len(Bk)):
        # TD points known by bar n (a point at j is confirmed at j + level)
        known = [j for j in pts if j + level <= n]
        if len(known) < 2: continue
        p2 = known[-1]
        lower = [j for j in known[:-1] if Bk[j]["l"] < Bk[p2]["l"]]
        if not lower: continue
        p1 = lower[-1]
        if Bk[p2]["t"] - Bk[p1]["t"] > timedelta(days=MAXSPAN): continue   # own scope limit, METHOD.md 3.3
        slope = (Bk[p2]["l"] - Bk[p1]["l"]) / (p2 - p1)
        line = lambda j: Bk[p1]["l"] + slope * (j - p1)
        if n <= p2: continue
        if Bk[n]["c"] < line(n) and Bk[n - 1]["c"] >= line(n - 1):
            if since and Bk[n]["known"] < since: continue
            dist = max(Bk[j]["h"] - line(j) for j in range(p1, p2 + 1))
            jd = max(range(p1, p2 + 1), key=lambda j: Bk[j]["h"] - line(j))
            prev, cur = Bk[n - 1], Bk[n]
            q1 = prev["c"] > Bk[n - 2]["c"] or (prev["c"] < Bk[n - 2]["c"] and prev["c"] > prev["o"])
            q2 = cur["o"] < line(n) and cur["l"] < cur["o"]
            th = max(prev["h"], Bk[n - 2]["c"])
            q3 = line(n) < prev["c"] - (th - prev["c"])
            res.append(dict(n=n, known=cur["known"], p1=Bk[p1]["t"], p1l=Bk[p1]["l"], p2=Bk[p2]["t"], p2l=Bk[p2]["l"],
                            line=line(n), objective=line(n) - dist, dist=dist, dist_at=Bk[jd]["t"], q=(q1, q2, q3)))
    return res


def relative_retracement(B, j_high):
    """For the high at bar j_high: last bar to its left whose high exceeded it; lowest low between."""
    h = B[j_high]["h"]
    k = next((k for k in range(j_high - 1, -1, -1) if B[k]["h"] > h), None)
    if k is None: return None
    jl = min(range(k, j_high + 1), key=lambda j: B[j]["l"])
    lo = B[jl]["l"]; R = h - lo
    return dict(high=h, high_t=B[j_high]["t"], left_t=B[k]["t"], low=lo, low_t=B[jl]["t"], magnet_low=B[jl]["c"],
                lv={r: h - r * R for r in (0.382, 0.5, 0.618, 1.0, 1.382, 1.618)})


def main():
    c5 = bars.load5("2026-06-01")
    B = {tf: bars.build(c5, tf) for tf in ("15m", "30m", "1h", "2h", "4h", "1d", "1w")}

    p("# 1. TD Range Projection (published): projected range of the next bar\n")
    for b in B["1d"][-6:]:
        lo, hi = range_projection(b)
        nxt = next((x for x in B["1d"] if x["t"] == b["known"]), None)
        act = f"actual next day low {nxt['l']} high {nxt['h']}" if nxt else ""
        p(f"FX day ending {ft(b['known'])}: O {b['o']} H {b['h']} L {b['l']} C {b['c']} -> next day projected low "
          f"{lo:.1f}, high {hi:.1f}  ({act})")
    p("\nUK-midnight day of 3 Dec (the bot's daily candle) gives 12925.6 / 12990.8 (structural projection study, same formula).")
    p("\n4-hour bars (next 4h bar's projected low / high):")
    for b in B["4h"]:
        if T(3, 16) <= b["t"] <= T(4, 12):
            lo, hi = range_projection(b)
            nxt = next((x for x in B["4h"] if x["t"] == b["known"]), None)
            p(f"  bar ending {ft(b['known'])}: next projected low {lo:.1f} high {hi:.1f}; actual low {nxt['l']} high {nxt['h']}")

    p("\n# 2. TD Relative Retracement (published 0.382/0.618 and magnet; others interpretation)\n")
    for tf, hi_list in (("1d", None), ("4h", None)):
        Bt = [b for b in B[tf] if b["known"] <= T(4, 0)]
        pts = td_points(Bt, 1, "high")
        recent = [j for j in pts if Bt[j]["t"] >= datetime(2026, 10, 20, tzinfo=UTC)][-6:]
        for j in recent:
            r = relative_retracement(Bt, j)
            if not r: continue
            p(f"{tf} high {r['high']} ({ft(r['high_t'])}); last exceeded {ft(r['left_t'])}; lowest low between {r['low']} "
              f"({ft(r['low_t'])}), magnet (its close) {r['magnet_low']}; levels " +
              ", ".join(f"{k}: {v:.1f}" for k, v in r["lv"].items()))
    # the big picture: the high that the whole decline retraces
    Bd = [b for b in B["1d"] if b["known"] <= T(4, 0)]
    jmax = max(range(len(Bd) - 60, len(Bd)), key=lambda j: Bd[j]["h"])
    r = relative_retracement(Bd, jmax)
    if r:
        p(f"\nDaily high of the last 60 days {r['high']} ({ft(r['high_t'])}); last exceeded {ft(r['left_t'])}; lowest low "
          f"between {r['low']} ({ft(r['low_t'])}); levels " + ", ".join(f"{k}: {v:.1f}" for k, v in r["lv"].items()))

    p("\n# 3. TD demand line breaks, 3 Dec 00:00 to 4 Dec 10:15 (Level 1 points; objective Projector 1, secondary)\n")
    for tf in ("15m", "30m", "1h", "2h", "4h"):
        for lv in (1, 2):
            br = demand_line_breaks(B[tf], T(4, 10, 15), level=lv, since=T(3, 0))
            for x in br:
                p(f"{tf} L{lv} break known {ft(x['known'])}: line {x['p1l']} ({ft(x['p1'])}) -> {x['p2l']} ({ft(x['p2'])}), "
                  f"line value {x['line']:.1f}, objective {x['objective']:.1f} (distance {x['dist']:.1f}); "
                  f"qualifiers 1/2/3 {x['q']}")

    p("\n# 4. TD Propulsion Down (secondary formula): candidate swings on 1h known by 4 Dec 00:00\n")
    for at in (T(3, 18), T(4, 0), T(4, 6, 13)):
        Bh = [b for b in B["1h"] if b["known"] <= at]
        # Y: lowest low since the 27 Nov high region (the decline's low so far); Z: highest high after Y
        a0 = next(j for j, b in enumerate(Bh) if b["t"] >= datetime(2026, 11, 27, tzinfo=UTC))
        jy = min(range(a0, len(Bh)), key=lambda j: Bh[j]["l"])
        # bounce after Y must be finished: use bars after Y; Z = highest high after Y
        if jy >= len(Bh) - 2: p(f"at {ft(at)}: Y is the latest bar, no completed bounce"); continue
        jz = max(range(jy + 1, len(Bh)), key=lambda j: Bh[j]["h"])
        Y, Z = Bh[jy]["l"], Bh[jz]["h"]
        p(f"at {ft(at)}: Y = {Y} ({ft(Bh[jy]['t'])}), Z = {Z} ({ft(Bh[jz]['t'])})")
        seen = set()
        for lv in (1, 2, 3, 4, 6, 8):
            for j in td_points(Bh[:jy], lv, "high"):
                if j < a0 - 30 or Bh[j]["h"] <= Z or j in seen: continue
                # X must be the highest point between itself and Y (the swing's origin)
                if max(b["h"] for b in Bh[j:jy + 1]) > Bh[j]["h"]: continue
                seen.add(j)
                X = Bh[j]["h"]; R = X - Y; ret = (Z - Y) / R
                if ret <= 0.236: p(f"   X = {X} ({ft(Bh[j]['t'])}, TD point L{lv}): bounce {ret:.1%} of X-Y, not above 23.6%: no propulsion"); continue
                p(f"   X = {X} ({ft(Bh[j]['t'])}, TD point L{lv}): X-Y {R:.1f}, bounce {ret:.1%}; Propulsion Down {Z - 0.236 * R:.1f}, "
                  f"target {Z - 0.472 * R:.1f}; (25/50%: {Z - 0.25 * R:.1f} / {Z - 0.5 * R:.1f})")

    p("\n# 5. TD Risk Levels and TDST at 06:13 and 10:00 (invalidation prices, not targets)\n")
    for at in (T(4, 6, 13), T(4, 10)):
        for tf in ("15m", "30m", "1h", "2h", "4h", "1d"):
            Bt = B[tf]; S, E = td.sequential(Bt)
            k = max(j for j, b in enumerate(Bt) if b["known"] <= at)
            done = [e for e in E if e["kind"] in ("cd13", "combo13", "setup9") and e["side"] == "buy" and Bt[e["i"]]["known"] <= at
                    and Bt[e["i"]]["known"] >= at - timedelta(days=2)]
            s = S[k]
            p(f"{ft(at)} {tf}: active buy countdown risk level {s['cd_risk']['buy'] and round(s['cd_risk']['buy'], 1)}, "
              f"countdown TDST {s['cd_tdst']['buy']}; completed in the last 2 days: " +
              "; ".join(f"{e['kind']} {ft(Bt[e['i']]['known'])} risk {e['risk']:.1f}" for e in done))
    open("projections_output.txt", "w").write("\n".join(OUT) + "\n")


if __name__ == "__main__":
    main()
