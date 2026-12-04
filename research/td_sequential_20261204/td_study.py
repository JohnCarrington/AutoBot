"""Research 6 extension, predictive part (no trading): TD Sequential setup 9 and countdown 13 on 15m / 1h / 4h,
GBPUSD 2024 - 3 Dec 2026, the Research 6 dataset and outcome rule.

P1  ACCURACY AS A WARNING. Each completed count marks the exhaustion of a move D (buy count: a down move; sell count:
    an up move). X = the move's extreme from the setup's bar 1 to the count bar (known then). Outcome from the
    decision candle (Research 6): CONTINUATION (beyond X by >3 pips first), REVERSAL (30 pips back from X first),
    NEITHER (24 h). Compared, at the SAME pullback depth from X, with:
      base A: every other finished bar of the same timeframe, D = the TD setup's own test (close vs the close four
              bars earlier), X = the extreme of the last nine bars (the span of a setup);
      base B: Research 6's hourly points inside the analyser's 'trend' state (X since the trend began).
P2  ADVANCE WARNING. Every genuine turning point (30-pip zigzag, hindsight label only): did a count in the ending
    direction complete before the turn was confirmed (price 30 pips back), and how far did price still run beyond the
    signal's decision price? (Research 6: the analyser's end call came a median 18.4 pips AFTER the extreme.)
P3  PULLBACK OR REVERSAL. Research 6's analyser trend-end calls (established trends) and its hourly base points,
    split by whether a count in the trend's direction had completed, within the same pullback bands:
      'in episode': completed between the trend episode's start and the call (end calls only);
      '4 bars': completed within the last four bars of its timeframe (DeMark's expected 1-4 bar reaction).
Writes td_events.json and td_study_output.txt."""
import json, os, bisect
from datetime import datetime, timedelta
from td_core import TFS, bars, td, outcome, decision_index, load, SCALE

R = os.path.dirname(os.path.abspath(__file__))
R6 = "/home/autobot/research/trend_exhaustion_20261204"
c5, T, e100, rsi, H, HT = load()
OUT = []; say = lambda *a: OUT.append(" ".join(str(x) for x in a))
BANDS = ((0, 5), (5, 10), (10, 15), (15, 20), (20, 30), (30, 999))


def rate(xs):
    n = len(xs)
    if not n: return "n=    0" + " " * 44
    c = sum(x["result"] == "CONTINUATION" for x in xs); r = sum(x["result"] == "REVERSAL" for x in xs)
    return f"n={n:>5} cont {100*c/n:3.0f}% rev {100*r/n:3.0f}% neither {100*(n-c-r)/n:3.0f}%"


def revshare(xs):
    d = [x for x in xs if x["result"] != "NEITHER"]
    return (sum(x["result"] == "REVERSAL" for x in d), len(d))


def z2(a, b):
    """two-proportion z on reversal share among decided outcomes"""
    (ra, na), (rb, nb) = revshare(a), revshare(b)
    if na < 5 or nb < 5: return ""
    p = (ra + rb) / (na + nb); pa, pb = ra / na, rb / nb
    se = (p * (1 - p) * (1 / na + 1 / nb)) ** 0.5
    return f"z={(pa - pb) / se:+.1f}" if se else ""


def matched_diff(sig, base):
    """reversal-share difference (signal - base) weighted by the signal's pullback-band counts"""
    tot = 0; acc = 0.0
    for a, b in BANDS:
        s = [x for x in sig if a <= x["pullback"] < b and x["result"] != "NEITHER"]
        q = [x for x in base if a <= x["pullback"] < b and x["result"] != "NEITHER"]
        if len(s) and len(q) >= 20:
            acc += len(s) * (sum(x["result"] == "REVERSAL" for x in s) / len(s) - sum(x["result"] == "REVERSAL" for x in q) / len(q))
            tot += len(s)
    return f"{100 * acc / tot:+.1f} points (over {tot} decided signals)" if tot else "-"


def pb_at(i, D, X):
    return round((X - c5[i - 1]["sc"]) * (1 if D == "up" else -1), 1)


EV = {}; BASE = {}
for tf, m in TFS.items():
    B = bars(c5, m)
    ev = td(B)
    sig_bars = {(e["i"], e["D"]) for e in ev}
    keep = []
    for e in ev:
        i0 = decision_index(T, e["known"])
        if i0 is None: continue
        res, _ = outcome(c5, T, i0, e["D"], e["X"])
        keep.append(dict(tf=tf, kind=e["kind"], side=e["side"], D=e["D"], perfected=e["perfected"], X=e["X"], risk=e["risk"],
                         start=e["start"].isoformat(), known=e["known"].isoformat(), i0=i0, pullback=pb_at(i0, e["D"], e["X"]),
                         result=res, year=e["known"].year))
    EV[tf] = keep
    base = []
    for i in range(9, len(B)):
        Cc = B[i]["c"]; d = Cc - B[i - 4]["c"]
        if d == 0: continue
        D = "up" if d > 0 else "down"
        if (i, D) in sig_bars: continue
        i0 = decision_index(T, B[i]["known"])
        if i0 is None: continue
        X = max(b["h"] for b in B[i - 8:i + 1]) if D == "up" else min(b["l"] for b in B[i - 8:i + 1])
        res, _ = outcome(c5, T, i0, D, X)
        base.append(dict(D=D, pullback=pb_at(i0, D, X), result=res))
    BASE[tf] = base
    print(tf, len(B), "bars", len(keep), "signals", len(base), "base", flush=True)
json.dump(EV, open(os.path.join(R, "td_events.json"), "w"))

r6 = json.load(open(os.path.join(R6, "episodes.json")))
E6 = [e for e in r6["episodes"] if e["reached_trend"]]; B6 = r6["base"]

say("=" * 118)
say("P1. TD COUNTS AS A WARNING OF EXHAUSTION, GBPUSD 2024 - 3 Dec 2026 (outcome: Research 6's rule, 24 h)")
say("    'reversal edge' = signal minus base reversal share among decided outcomes, weighted by the signal's pullback bands")
for tf in TFS:
    for kind, filt in (("setup 9", lambda e: e["kind"] == "setup9"), ("setup 9 perfected", lambda e: e["kind"] == "setup9" and e["perfected"]),
                       ("countdown 13", lambda e: e["kind"] == "cd13")):
        for D, lab in (("down", "BUY count (down move exhausted)"), ("up", "SELL count (up move exhausted)"), (None, "both")):
            s = [e for e in EV[tf] if filt(e) and (D is None or e["D"] == D)]
            b = [x for x in BASE[tf] if D is None or x["D"] == D]
            say(f"  {tf:<3} {kind:<18} {lab:<32} {rate(s)}  reversal edge vs base A {matched_diff(s, b)}; vs base B {matched_diff(s, [x for x in B6 if D is None or x['D'] == D])}")
    say("")
say("  by pullback band, both directions (signal | base A same timeframe | base B Research 6 hourly trend points):")
for tf in TFS:
    for kind in ("setup9", "cd13"):
        say(f"  {tf} {kind}:")
        for a, b in BANDS:
            s = [e for e in EV[tf] if e["kind"] == kind and a <= e["pullback"] < b]
            q = [x for x in BASE[tf] if a <= x["pullback"] < b]
            say(f"     pullback {a:>2}-{b:<3} {rate(s)} {z2(s, q):<7}| A {rate(q)} | B {rate([x for x in B6 if a <= x['pullback'] < b])}")
say("  by year (both directions), reversal share among decided:")
for tf in TFS:
    for kind in ("setup9", "cd13"):
        parts = []
        for y in (2024, 2025, 2026):
            s = [e for e in EV[tf] if e["kind"] == kind and e["year"] == y]
            r, n = revshare(s); parts.append(f"{y} {r}/{n} ({100 * r / n:.0f}%)" if n else f"{y} -")
        say(f"     {tf:<3} {kind:<7} " + "; ".join(parts))

# ---- P2 advance warning against the 30-pip turning points
say("=" * 118)
piv = []; direction = None
for c in c5:
    if direction is None: ext, ext_t, direction = c["sh"], c["t"], "up"; continue
    if direction == "up":
        if c["sh"] > ext: ext, ext_t = c["sh"], c["t"]
        elif ext - c["sl"] >= SCALE: piv.append((ext_t, ext, "H", c["t"])); direction = "down"; ext, ext_t = c["sl"], c["t"]
    else:
        if c["sl"] < ext: ext, ext_t = c["sl"], c["t"]
        elif c["sh"] - ext >= SCALE: piv.append((ext_t, ext, "L", c["t"])); direction = "up"; ext, ext_t = c["sh"], c["t"]
say(f"P2. ADVANCE WARNING: {len(piv) - 1} genuine turning points (30-pip zigzag, hindsight label only)")
say("    warned = a count in the ending direction completed after the previous turning point and before this turn was")
say("    confirmed (price 30 pips back); 'ran on' = pips price still went beyond the signal's decision price (0 = signal at")
say("    or after the extreme); 'after X' = pips back from the extreme at the decision (signal after the extreme)")
for tf in TFS:
    for kind in ("setup9", "cd13"):
        sigs = {}
        for e in EV[tf]:
            if e["kind"] == kind: sigs.setdefault(e["D"], []).append(e)
        for D in sigs: sigs[D].sort(key=lambda e: e["known"])
        keys = {D: [e["known"] for e in v] for D, v in sigs.items()}
        warned = 0; ran = []; after = []; nturn = 0; used = set()
        for k in range(1, len(piv)):
            t, px, kind_p, tconf = piv[k]; tprev = piv[k - 1][0]
            D = "up" if kind_p == "H" else "down"
            nturn += 1
            lst = sigs.get(D, []); ks = keys.get(D, [])
            a = bisect.bisect_left(ks, tprev.isoformat()); b = bisect.bisect_left(ks, tconf.isoformat())
            if b > a:
                warned += 1
                e = lst[a]                                   # the first warning in the leg
                used.update(id(x) for x in lst[a:b])
                dpx = c5[e["i0"] - 1]["sc"]
                sg = 1 if D == "up" else -1
                if e["known"] <= t.isoformat(): ran.append(round((px - dpx) * sg, 1))
                else: after.append(round((px - dpx) * sg, 1))
        tot = sum(len(v) for v in sigs.values())
        md = lambda v: sorted(v)[len(v) // 2] if v else "-"
        say(f"  {tf:<3} {kind:<7} turning points warned {warned}/{nturn} ({100 * warned / nturn:.0f}%); first warning before the extreme "
            f"{len(ran)} (ran on median {md(ran)} pips), after it {len(after)} (median {md(after)} back); signals {tot}, "
            f"of which inside a leg that turned {len(used)} ({100 * len(used) / tot:.0f}%)")
say("  for scale: Research 6's analyser end call came a median 18.4 pips after the extreme (IQR 10.9-27.5)")
# chance: share of turning-point legs that would contain at least one of the same number of randomly placed bars
say("  chance check: the same counts placed on random bars of the same timeframe (same direction test), 5 draws:")
import random
for tf in TFS:
    B = bars(c5, TFS[tf])
    for kind in ("setup9", "cd13"):
        n_sig = {D: sum(1 for e in EV[tf] if e["kind"] == kind and e["D"] == D) for D in ("up", "down")}
        cand = {"up": [], "down": []}
        for i in range(9, len(B)):
            d = B[i]["c"] - B[i - 4]["c"]
            if d and decision_index(T, B[i]["known"]) is not None: cand["up" if d > 0 else "down"].append(B[i]["known"].isoformat())
        res = []
        for seed in range(5):
            rnd = random.Random(seed)
            ks = {D: sorted(rnd.sample(cand[D], min(n_sig[D], len(cand[D])))) for D in cand}
            w = 0
            for k in range(1, len(piv)):
                t, px, kind_p, tconf = piv[k]; D = "up" if kind_p == "H" else "down"
                a = bisect.bisect_left(ks[D], piv[k - 1][0].isoformat()); b = bisect.bisect_left(ks[D], tconf.isoformat())
                w += b > a
            res.append(100 * w / (len(piv) - 1))
        say(f"     {tf:<3} {kind:<7} random placement warns {min(res):.0f}-{max(res):.0f}% of turning points")

# ---- P3 pullback vs reversal: Research 6 end calls and base points, with / without a count
say("=" * 118)
say("P3. DOES A COUNT SEPARATE PULLBACKS FROM REVERSALS? Research 6 analyser end calls of established trends, and its")
say("    hourly base points, by pullback band, with and without a completed count in the trend's direction")
P = datetime.fromisoformat
for tf in TFS:
    m = TFS[tf]
    for kind in ("setup9", "cd13"):
        ks = {D: sorted(P(e["known"]) for e in EV[tf] if e["kind"] == kind and e["D"] == D) for D in ("up", "down")}
        def has(D, a, b):
            v = ks[D]; return bisect.bisect_right(v, b) > bisect.bisect_left(v, a)
        for label, sel in (("end calls, count in episode", lambda e: has(e["D"], P(e["start"]), P(e["call"]))),
                           ("end calls, count in last 4 bars", lambda e: has(e["D"], P(e["call"]) - timedelta(minutes=4 * m), P(e["call"]))),
                           ("base points, count in last 4 bars", lambda e: has(e["D"], P(e["t"]) - timedelta(minutes=4 * m), P(e["t"])))):
            pool = B6 if label.startswith("base") else E6
            w = [e for e in pool if sel(e)]; wo = [e for e in pool if not sel(e)]
            say(f"  {tf:<3} {kind:<7} {label:<34} with {len(w):>5} / without {len(wo):>5}; reversal edge (with - without, matched) {matched_diff(w, wo)}")
            for a, b in BANDS[:5]:
                ww = [e for e in w if a <= e["pullback"] < b]; oo = [e for e in wo if a <= e["pullback"] < b]
                say(f"        pullback {a:>2}-{b:<3} with {rate(ww)} | without {rate(oo)} {z2(ww, oo)}")
open(os.path.join(R, "td_study_output.txt"), "w").write("\n".join(OUT) + "\n")
print("\n".join(OUT))
