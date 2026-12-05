"""Historical validation of the recommended trend termination method (RECOMMENDED_METHOD.md at 95fb52f), frozen as
VALIDATION_SPEC.md. Writes one row per competing count at each decision event to validation_events.csv. Analytical
accuracy only; no trading logic. Pure Python (no numpy on this host); run with nice. Read-only on market data.

Every quantity at an event uses only candles finished by the end of the event candle. Outcomes (actual termination,
confirmation) are measured afterwards and written to separate columns.
"""
import csv, math, sys, time
from bisect import bisect_right
from tm import Market

TFS = (5, 15, 30, 60, 240, 1440)            # charts available for the oscillator
MIN_SPAN = 100                              # finest chart is 5m: a move must span >= 100 bars to be assessable (step 3)
FLAT_B = 0.618                              # NEoWave: flat B >= 61.8% of A; a zigzag's B rarely exceeds 61.8%
EXT = 1.618                                 # extended wave: >= 1.618 x the other


def ewo_series(B):
    med = [(h + l) / 2 for h, l in zip(B["h"], B["l"])]
    out, s5, s35 = [], 0.0, 0.0
    for k, v in enumerate(med):
        s5 += v; s35 += v
        if k >= 5: s5 -= med[k - 5]
        if k >= 35: s35 -= med[k - 35]
        out.append(s5 / min(5, k + 1) - s35 / min(35, k + 1))
    return out


class Data:
    def __init__(self):
        t0 = time.time()
        self.M = M = Market()
        import os
        if os.environ.get("TV_FROM"):                       # development check only (4 Dec case)
            from datetime import datetime, timezone
            a = next(i for i in range(M.N) if M.T[i] >= datetime.fromisoformat(os.environ["TV_FROM"]).replace(tzinfo=timezone.utc))
            for nm in ("T", "O", "H", "L", "C", "day_of"): setattr(M, nm, getattr(M, nm)[a:])
            M.N = len(M.T)
        self.N = M.N
        self.ep5 = [int(t.timestamp()) for t in M.T]
        self.B = {}
        for tf in TFS:
            B = M._bars(tf); B["ewo"] = ewo_series(B); self.B[tf] = B
        print(f"loaded {M.N} candles {M.T[0]:%Y-%m-%d} .. {M.T[-1]:%Y-%m-%d %H:%M} in {time.time()-t0:.0f}s", flush=True)

    def bar_at(self, tf, i):
        return bisect_right(self.B[tf]["ep"], self.ep5[i]) - 1

    def last_closed(self, tf, t):
        end = self.ep5[t] + 300
        return bisect_right(self.B[tf]["ep"], end - tf * 60) - 1


def choose_tf(span):
    """Chart on which the move spans 100-150 bars; otherwise the closest to that band (log distance to 122.5)."""
    best = None
    for tf in TFS:
        n = span * 5 / tf
        d = 0 if 100 <= n <= 150 else abs(math.log(n / 122.5))
        if best is None or d < best[0]: best = (d, tf)
    return best[1]


class Dir:
    """One direction. Down moves use prices as they are; up moves use negated prices (high <-> -low), so the same
    code handles both. s converts back: real price = s * value."""

    def __init__(self, D, s):
        self.D, self.s = D, s
        M = D.M
        if s == 1: self.H, self.L = M.H, M.L
        else: self.H, self.L = [-x for x in M.L], [-x for x in M.H]
        self.E = {tf: [s * v for v in D.B[tf]["ewo"]] for tf in TFS}

    # oscillator extreme (most negative in trend direction = min) inside candles [i0, i1], bars closed by t
    def omin(self, tf, i0, i1, t):
        k0 = self.D.bar_at(tf, i0); k1 = min(self.D.bar_at(tf, i1), self.D.last_closed(tf, t))
        if k1 < k0: return None
        return min(self.E[tf][k0:k1 + 1])

    def omax(self, tf, i0, i1, t):
        k0 = self.D.bar_at(tf, i0); k1 = min(self.D.bar_at(tf, i1), self.D.last_closed(tf, t))
        if k1 < k0: return None
        return max(self.E[tf][k0:k1 + 1])

    def form(self, a, b):
        """Correction rising from the low at candle a to candle b: 'flat' (sideways) if its largest pullback from the
        running high is >= 61.8% of the rise before it (B >= 0.618 A), otherwise 'sharp'."""
        H, L = self.H, self.L
        rh = H[a]; best = 0.0; A = 0.0
        for i in range(a, b + 1):
            if H[i] > rh: rh = H[i]
            elif rh - L[i] > best: best = rh - L[i]; A = rh - L[a]
        return "flat" if A > 0 and best >= FLAT_B * A else "sharp"

    def flat_variant(self, c, t):
        """Fourth wave as a sideways flat: after its high Hc, a fall to Lb with B >= 61.8% of A, then C to H' below Hc,
        and H' not exceeded until the break at t. Returns (H' index, H') with the largest C, or None."""
        H, L = self.H, self.L
        L3, Hc, hi = c[2], c[4], c[3]
        A = Hc - L3
        # suffix max of highs over (k, t) so H' is not exceeded before the break
        best = None; lb = float("inf"); cand = []
        for k in range(hi + 1, t):
            cand.append((k, lb))          # lowest low strictly between Hc and k
            if L[k] < lb: lb = L[k]
        sufmax = -float("inf"); res = None
        for k, lbk in reversed(cand):
            if H[k] > sufmax:
                if H[k] < Hc and lbk < float("inf") and Hc - lbk >= FLAT_B * A and lbk > L3:
                    C = H[k] - lbk
                    if res is None or C > res[2]: res = (k, H[k], C)
                sufmax = max(sufmax, H[k])
        return None if res is None else (res[0], res[1])


def projections(w1, w3, net, S5, branch_ext):
    """Q2. Returns (branch, list of (label, price), primary, cap). Down-move space: targets below S5."""
    cap = S5 - w3 if w3 < w1 else None
    if w3 >= EXT * w1:
        br = "w3 extended"; P = [("1.0 w1", S5 - w1), ("0.618 w1", S5 - 0.618 * w1)]; prim = S5 - w1
    elif w1 >= EXT * w3:
        br = "w1 extended"; P = [("1.0 w3", S5 - w3), ("0.618 w3", S5 - 0.618 * w3)]; prim = S5 - w3
    elif branch_ext:
        br = "w5 extending"; P = [("1.0 net13", S5 - net), ("1.618 net13", S5 - 1.618 * net)]; prim = S5 - net
    else:
        br = "not extended"; P = [("0.618 w1", S5 - 0.618 * w1), ("0.382 net13", S5 - 0.382 * net),
                                  ("1.0 w1", S5 - w1), ("0.618 net13", S5 - 0.618 * net)]; prim = S5 - w1
    if cap is not None:
        P = [(a, p) for a, p in P if p >= cap] + [("rule limit", cap)]
        if prim < cap: prim = cap
    return br, P, prim, cap


def run(D, s, out):
    X = Dir(D, s); H, L, N = X.H, X.L, D.N
    blocks = []      # each: [rli, rl, oh, ohi, origins]; origin: [o, po, top2]
    active = []      # preferred counts in wave 5 at their own degree (for cross-degree projections)
    nev = 0; stats = dict(groups=0, no_impulse=0, no_ref=0)
    for t in range(N):
        h, l = H[t], L[t]
        # (1) origins exceeded by this candle are no longer valid move starts
        while blocks:
            org = blocks[-1][4]
            while org and org[-1][1] <= h: org.pop()
            if org: break
            blocks.pop()
        # (2) a new low closes the open counter-move of every block whose running low it breaks (a suffix)
        broken = []
        while blocks and l < blocks[-1][1]:
            broken.append(blocks.pop())
        broken.reverse()
        events = {}
        prev = blocks[-1][4][-1] if blocks else None     # nearest older origin still valid (the previous higher high)
        for rli, rl, oh, ohi, org in broken:
            if oh is None or oh <= rl:
                if org: prev = org[-1]
                continue
            c = (oh - rl, rli, rl, ohi, oh, t)
            for o in org:
                pv, prev = prev, o
                top = o[2]
                top.append(c); top.sort(key=lambda x: -x[0]); del top[2:]
                if len(top) == 2 and top[0] is not c and top[1] is not c: continue
                if len(top) < 2 or t - o[0] < MIN_SPAN: continue
                ca = top[0] if top[1] is c else top[1]
                if ca[1] > c[1]: continue
                if pv is not None and o[1] - min(L[pv[0] + 1:o[0] + 1]) <= max(ca[0], c[0]): continue
                key = (ca[1], ca[3], c[1], c[3])
                if key not in events: events[key] = (o[0], o[1], ca, c)   # oldest origin first (blocks oldest-first)
        # (3) unbroken blocks: this candle's high extends their open counter-moves (newest first; stop when not higher)
        for b in reversed(blocks):
            if b[2] is None or h > b[2]: b[2], b[3] = h, t
            else: break
        # (4) broken blocks merge into one with this candle as the running low; this candle is a new origin
        org = [o for b in broken for o in b[4]] + [[t, h, []]]
        blocks.append([t, l, None, None, org])
        # active higher-degree counts: drop confirmed (wave-4 extreme broken) or invalidated (far edge broken)
        active = [a for a in active if not (h > a["S5"] or l < a["far"])]
        if events:
            groups = {}
            for key, ev in events.items(): groups.setdefault((ev[3][1], ev[3][3]), []).append(ev)
            for g, evs in groups.items():
                stats["groups"] += 1
                rows = evaluate(X, D, t, evs, active, stats)
                if not rows: continue
                for r in rows: out.writerow(r)
                nev += 1
                pref = rows[0]
                if pref["rank"] == 0: active.append(dict(o=pref["_o"], S5=pref["_S5"], S5i=pref["_S5i"], P=pref["_P"], prim=pref["_prim"],
                                   cap=pref["_cap"], far=pref["_farv"], tf=pref["tf"]))
        if t % 20000 == 0: print(f"  dir {s:+d} candle {t}/{N} events {nev} blocks {len(blocks)} active {len(active)}", flush=True)
    return nev, stats


def evaluate(X, D, t, evs, active, stats):
    """Build every competing count for one event (same fourth wave), score them (step 4), project (Q2/Q3)."""
    H, L, M = X.H, X.L, D.M
    cur = L[t]
    counts = []
    for o, po, ca, c in evs:
        w1 = po - ca[2]; w2 = ca[0]; w3 = ca[4] - c[2]; net = po - c[2]
        if not c[4] < ca[2]: continue                         # wave 4 entered wave 1's territory: not an impulse
        variants = [("simple", c[3], c[4])]
        fv = X.flat_variant(c, t)
        if fv: variants.append(("flat", fv[0], fv[1]))
        span = t - o; tf = choose_tf(span)
        for kind, S5i, S5 in variants:
            o1 = X.omin(tf, o, ca[1], t); o3 = X.omin(tf, ca[3], c[1], t); o5 = X.omin(tf, S5i, t, t)
            o4 = X.omax(tf, c[1], S5i, t)
            sa = o1 is not None and o3 is not None and o3 < o1                    # wave 3 holds the extreme
            sb = o4 is not None and o4 >= 0                                       # wave 4 pulls back to zero
            f2 = X.form(ca[1], ca[3]); f4 = "flat" if kind == "flat" else X.form(c[1], c[3])
            sc = f2 != f4                                                         # alternation
            ext5 = (o5 is not None and o3 is not None and o5 < o3)               # wave 5 already at a new extreme
            br, P, prim, cap = projections(w1, w3, net, S5, ext5)
            counts.append(dict(o=o, po=po, ca=ca, c=c, w1=w1, w2=w2, w3=w3, w4=c[0], net=net, kind=kind, S5i=S5i,
                               S5=S5, tf=tf, span=span, score=sa + sb + sc, sa=sa, sb=sb, sc=sc, f2=f2, f4=f4,
                               br=br, P=P, prim=prim, cap=cap, div=(o5 is not None and o3 is not None and o5 > o3)))
    if not counts:
        stats["no_impulse"] += 1; return []
    counts.sort(key=lambda k: (-k["score"], -k["po"], k["kind"] != "flat"))
    rows = []
    for rank, k in enumerate(counts[:2]):
        hi = [a for a in active if a["o"] < k["o"] and a["S5i"] <= k["o"]]
        hi.sort(key=lambda a: a["o"])                         # highest degree (oldest origin) first
        own = [(lab, p) for lab, p in k["P"] if p < cur]
        cross = [(f"hd {lab}", p) for a in hi for lab, p in a["P"] if p < cur and (a["cap"] is None or p >= a["cap"])]
        allp = own + cross
        ref = None
        for a in hi:
            if a["prim"] < cur and (a["cap"] is None or a["prim"] >= a["cap"]): ref = a["prim"]; break
        if ref is None and k["prim"] < cur: ref = k["prim"]
        if ref is None and allp: ref = max(p for _, p in allp)
        if ref is None: continue
        near = max(p for _, p in allp) if allp else ref
        far = k["cap"] if k["cap"] is not None and k["cap"] < cur else (min(p for _, p in own) if own else ref)
        lo, hi_ = min(near, far, ref), max(near, far, ref)
        # outcome (after the fact): extreme of wave 5 until the wave-4 extreme is broken (confirmation)
        j = t + 1; low, lowi = L[t], t
        while j < D.N and H[j] <= k["S5"]:
            if L[j] < low: low, lowi = L[j], j
            j += 1
        resolved = j < D.N
        s = X.s; T = M.T
        adr = M.ADR(t)
        rows.append({
            "dir": "down" if s == 1 else "up", "event": T[t].isoformat(), "year": T[t].year, "rank": rank,
            "n_counts": len(counts), "kind": k["kind"], "tf": k["tf"], "span_bars": k["span"],
            "origin": round(s * k["po"], 1), "origin_t": T[k["o"]].isoformat(),
            "w1": round(k["w1"], 1), "w2": round(k["w2"], 1), "w3": round(k["w3"], 1), "w4": round(k["w4"], 1),
            "wave5_start": round(s * k["S5"], 1), "branch": k["br"], "score": k["score"], "s_osc3": int(k["sa"]),
            "s_osc4": int(k["sb"]), "s_alt": int(k["sc"]), "div_own": int(k["div"]), "n_higher": len(hi),
            "current": round(s * cur, 1), "ref": round(s * ref, 1), "near": round(s * near, 1), "far": round(s * far, 1),
            "zone_lo": round(s * lo, 1), "zone_hi": round(s * hi_, 1), "width": round(hi_ - lo, 1),
            "has_cap": int(k["cap"] is not None), "n_proj": len(allp), "adr": round(adr, 1) if adr else "",
            "resolved": int(resolved), "actual": round(s * low, 1) if resolved else "",
            "actual_t": T[lowi].isoformat() if resolved else "", "confirm_t": T[j].isoformat() if resolved else "",
            # error: positive = the move went further than the reference price
            "err": round(ref - low, 1) if resolved else "", "remaining": round(cur - low, 1) if resolved else "",
            "warn_min": round((T[lowi] - T[t]).total_seconds() / 60) if resolved else "",
            "in_zone": int(lo <= low <= hi_) if resolved else "", "invalidated": int(low < lo) if resolved else "",
            "_o": k["o"], "_S5": k["S5"], "_S5i": k["S5i"], "_P": k["P"], "_prim": k["prim"], "_cap": k["cap"],
            "_farv": lo,
        })
    if not rows or rows[0]["rank"] != 0: stats["no_ref"] += 1
    return rows


FIELDS = ["dir", "event", "year", "rank", "n_counts", "kind", "tf", "span_bars", "origin", "origin_t", "w1", "w2", "w3",
          "w4", "wave5_start", "branch", "score", "s_osc3", "s_osc4", "s_alt", "div_own", "n_higher", "current", "ref",
          "near", "far", "zone_lo", "zone_hi", "width", "has_cap", "n_proj", "adr", "resolved", "actual", "actual_t",
          "confirm_t", "err", "remaining", "warn_min", "in_zone", "invalidated"]

if __name__ == "__main__":
    outf = sys.argv[1] if len(sys.argv) > 1 else "validation_events.csv"
    D = Data()
    with open(outf, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore"); w.writeheader()
        allst = {}
        for s in (1, -1):
            n, st = run(D, s, w); allst["down" if s == 1 else "up"] = st
            print(f"direction {'down' if s == 1 else 'up'}: {n} events with a projection; {st}", flush=True)
    import json
    json.dump(allst, open(outf.replace(".csv", "_counts.json"), "w"), indent=1)
