"""Research 3 analysis: remaining travel relative to risk versus results. Reads measures.json, writes analyse_output.txt
and analyse.json. No threshold is assumed: relationships are shown by rank correlation and by the sample's own
terciles; restrictions are swept over every observed ratio, with a chronological (first half / second half)
selection test, and the one precedent already approved by the owner (room < the trade's own stop, i.e. ratio < 1,
ROOM_TO_LEVEL 19 Nov / D-7) is shown as a reference, not as a proposal."""
import json, os, random, statistics as stt
from collections import defaultdict

R = os.path.dirname(os.path.abspath(__file__))
rows = json.load(open(os.path.join(R, "measures.json")))
OUT = []


def say(*a):
    OUT.append(" ".join(str(x) for x in a))


CONT = {"EMA pullback", "slow grind", "breakout", "Asian range breakout"}


def family(s):
    return "continuation" if s in CONT else "reversal"


def regime(s):
    s = (s or "").lower()
    for k in ("emerging trend", "possible reversal", "consolidation", "ranging", "trend"):
        if s.startswith(k):
            return k
    return "other"


MEASURES = [("imp1_near", "nearest important level zone (near edge)"),
            ("imp1_far", "nearest important level zone (far edge)"),
            ("imp_next_near", "next important zone wholly beyond the entry"),
            ("imp2_near", "second important zone beyond the entry"),
            ("any1_near", "nearest level zone of any kind (near edge)"),
            ("stp_opp_near", "nearest live opposing STP zone (near edge; D-7 measure)"),
            ("stp_inter", "agreeing STP opportunity: intermediate destination"),
            ("stp_prim", "agreeing STP opportunity: primary destination")]


def ratio(r, m):
    v = r.get(m)
    if v is None:
        return None if m.startswith("stp") else float("inf")       # no level ahead = unlimited; STP: not applicable
    return v / r["risk"] if r["risk"] else None


def stats(rs):
    rs = sorted(rs, key=lambda r: str(r.get("closed") or r["time"]))
    p = [r["pips"] for r in rs]
    w = [x for x in p if x > 0]
    l = [x for x in p if x < 0]
    eq = pk = dd = 0.0
    for x in p:
        eq += x
        pk = max(pk, eq)
        dd = max(dd, pk - eq)
    pf = (sum(w) / -sum(l)) if l else (float("inf") if w else 0.0)
    return dict(n=len(p), w=len(w), l=len(l), wr=round(100 * len(w) / len(p), 1) if p else 0.0, net=round(sum(p), 1),
                pf=round(pf, 2) if pf != float("inf") else "inf", dd=round(dd, 1))


def fmt(s):
    return f"n={s['n']:>3} W/L {s['w']:>3}/{s['l']:<3} WR {s['wr']:>5}% net {s['net']:>+8.1f} PF {s['pf']!s:>5} DD {s['dd']:>6.1f}"


def spearman(x, y):
    def rank(v):
        o = sorted(range(len(v)), key=lambda i: v[i])
        rk = [0.0] * len(v)
        i = 0
        while i < len(o):
            j = i
            while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]:
                j += 1
            for k in range(i, j + 1):
                rk[o[k]] = (i + j) / 2
            i = j + 1
        return rk
    a, b = rank(x), rank(y)
    ma, mb = stt.mean(a), stt.mean(b)
    num = sum((p - ma) * (q - mb) for p, q in zip(a, b))
    den = (sum((p - ma) ** 2 for p in a) * sum((q - mb) ** 2 for q in b)) ** 0.5
    return num / den if den else 0.0


def perm_p(x, y, n=2000, seed=7):
    rho = spearman(x, y)
    rnd = random.Random(seed)
    yy = list(y)
    c = 0
    for _ in range(n):
        rnd.shuffle(yy)
        if abs(spearman(x, yy)) >= abs(rho):
            c += 1
    return rho, (c + 1) / (n + 1)


def terciles(rs, m):
    v = sorted(ratio(r, m) for r in rs)
    if len(v) < 9:
        return None
    a, b = v[len(v) // 3], v[2 * len(v) // 3]
    lo = [r for r in rs if ratio(r, m) < a]
    mid = [r for r in rs if a <= ratio(r, m) < b]
    hi = [r for r in rs if ratio(r, m) >= b]
    return a, b, lo, mid, hi


J = {}
for samp, name in (("A", "A. Baseline 6e50e66 replay trades (23 Nov - 2 Dec)"),
                   ("B", "B. Setups refused at the baseline, simulated (23 Nov - 2 Dec)"),
                   ("C", "C. Live bot trades 9 Nov - 3 Dec (older code)"),
                   ("AB", "A+B. Every executable setup at the baseline (taken or refused)")):
    S = [r for r in rows if r["sample"] in samp]
    say("=" * 110)
    say(name, "|", fmt(stats(S)))
    say("Q1/Q2. Travel at entry and travel / initial stop (median; share with travel below the stop)")
    J[samp] = {}
    for m, desc in MEASURES:
        app = [r for r in S if ratio(r, m) is not None]
        fin = [r for r in app if r.get(m) is not None]
        if not app:
            continue
        below = [r for r in app if ratio(r, m) < 1]
        say(f"  {desc:<58} applicable {len(app):>3}; level found {len(fin):>3}; median travel "
            f"{stt.median([r[m] for r in fin]) if fin else '-':>5}; median ratio "
            f"{round(stt.median([r[m] / r['risk'] for r in fin]), 2) if fin else '-':>5}; travel < stop {len(below):>3}")
    say("Q3. Relationship between travel / risk and the result")
    for m, desc in MEASURES:
        app = [r for r in S if ratio(r, m) is not None]
        if len(app) < 9:
            continue
        x = [min(ratio(r, m), 50.0) for r in app]
        y = [r["pips"] for r in app]
        rho, p = perm_p(x, y)
        t = terciles(app, m)
        say(f"  {desc}: Spearman rho {rho:+.3f} (permutation p {p:.3f}, n {len(app)})")
        if t:
            a, b, lo, mid, hi = t
            say(f"     lowest third  (ratio < {a:.2f})       {fmt(stats(lo))}")
            say(f"     middle third  ({a:.2f} - {b:.2f})        {fmt(stats(mid))}")
            say(f"     highest third (ratio >= {b:.2f})      {fmt(stats(hi))}")
        lt = [r for r in app if ratio(r, m) < 1]
        ge = [r for r in app if ratio(r, m) >= 1]
        if lt and ge:
            say(f"     reference split travel < stop     {fmt(stats(lt))}")
            say(f"                     travel >= stop    {fmt(stats(ge))}")
        J[samp][m] = dict(rho=round(rho, 3), p=round(p, 3), n=len(app))
    say("Q4. By strategy family, strategy, regime and direction (main measure: nearest important zone, near edge)")
    m = "imp1_near"
    for key, f in (("family", lambda r: family(r["strategy"])), ("strategy", lambda r: r["strategy"]),
                   ("regime", lambda r: regime(r["state"])), ("direction", lambda r: r["direction"])):
        g = defaultdict(list)
        for r in S:
            g[f(r)].append(r)
        for k, rs in sorted(g.items(), key=lambda kv: -len(kv[1])):
            lt = [r for r in rs if ratio(r, m) < 1]
            ge = [r for r in rs if ratio(r, m) >= 1]
            rho = spearman([min(ratio(r, m), 50) for r in rs], [r["pips"] for r in rs]) if len(rs) >= 6 else float("nan")
            say(f"  {key:<9} {k:<24} all {fmt(stats(rs))} | rho {rho:+.2f}")
            if lt:
                say(f"  {'':<9} {'':<24} <1  {fmt(stats(lt))}")
            if ge:
                say(f"  {'':<9} {'':<24} >=1 {fmt(stats(ge))}")

# ------------------------------------------------------------ continuation strategies trading through levels
say("=" * 110)
say("Zones and continuation: did trades get beyond the nearest important zone's far edge (best excursion)?")
for samp in ("A", "C"):
    for fam in ("continuation", "reversal"):
        rs = [r for r in rows if r["sample"] == samp and family(r["strategy"]) == fam and r.get("best") is not None and r.get("imp1_far") is not None]
        thr = [r for r in rs if r["best"] >= r["imp1_far"]]
        say(f"  {samp} {fam:<13} {len(thr)}/{len(rs)} reached beyond it; of those {fmt(stats(thr)) if thr else '-'}")

# ------------------------------------------------------------ Q5 restriction on the baseline book
say("=" * 110)
say("Q5. Restricting entries on the baseline book (sample A): refuse when travel / risk < c, for every observed c")
say("    First-order: removed trades only; later trades unchanged (see limits). Positive delta = better than the baseline.")
A = sorted([r for r in rows if r["sample"] == "A"], key=lambda r: r["time"])
base = stats(A)
days = sorted({r["time"][:10] for r in A})
half = days[: len(days) // 2]
J["Q5"] = {}
for m, desc in MEASURES:
    app = [r for r in A if ratio(r, m) is not None]
    cuts = sorted({ratio(r, m) for r in app if ratio(r, m) != float("inf")})
    best = None
    curve = []
    for c in cuts + [cuts[-1] + 1e-9] if cuts else []:
        keep = [r for r in A if not (ratio(r, m) is not None and ratio(r, m) < c)]
        rem = [r for r in A if r not in keep]
        s = stats(keep)
        d = round(s["net"] - base["net"], 1)
        curve.append((round(c, 3), len(rem), sum(1 for r in rem if r["pips"] > 0), round(sum(r["pips"] for r in rem if r["pips"] > 0), 1),
                      sum(1 for r in rem if r["pips"] < 0), round(sum(r["pips"] for r in rem if r["pips"] < 0), 1), d, s["dd"]))
        if best is None or d > best[6]:
            best = curve[-1]
    if not curve:
        continue
    say(f"  {desc}")
    pos = [c for c in curve if c[6] > 0]
    say(f"     cut-offs tested {len(curve)}; improving net {len(pos)}; best c={best[0]}: refuses {best[1]} "
        f"({best[2]} winners {best[3]:+.1f}, {best[4]} losers {best[5]:+.1f}) delta {best[6]:+.1f} DD {best[7]}")
    r1 = [c for c in curve if c[0] >= 1]
    if r1:
        c1 = r1[0]
        keep = [r for r in A if not (ratio(r, m) is not None and ratio(r, m) < 1)]
        rem = [r for r in A if r not in keep]
        say(f"     reference c=1 (travel < own stop): refuses {len(rem)} ({sum(r['pips'] > 0 for r in rem)} winners "
            f"{sum(r['pips'] for r in rem if r['pips'] > 0):+.1f}, {sum(r['pips'] < 0 for r in rem)} losers "
            f"{sum(r['pips'] for r in rem if r['pips'] < 0):+.1f}) -> {fmt(stats(keep))}")
    # chronological selection: choose c on the first half of the days, apply it to the second half
    first = [r for r in A if r["time"][:10] in half]
    second = [r for r in A if r["time"][:10] not in half]
    bc, bd = None, 0.0
    for c in cuts:
        rem = [r for r in first if ratio(r, m) is not None and ratio(r, m) < c]
        d = -sum(r["pips"] for r in rem)
        if d > bd:
            bc, bd = c, d
    if bc is None:
        say(f"     chronological test: no cut-off improves the first half ({half[0]}..{half[-1]})")
    else:
        rem2 = [r for r in second if ratio(r, m) is not None and ratio(r, m) < bc]
        say(f"     chronological test: best on first half c={bc:.2f} (+{bd:.1f}); on the second half it refuses {len(rem2)} "
            f"for {-sum(r['pips'] for r in rem2):+.1f}")
    J["Q5"][m] = dict(best=best, curve=curve)

# ------------------------------------------------------------ results by strategy and trading day (sample A), with c=1 important-zone reference
say("=" * 110)
say("Baseline book by strategy and by trading day (sample A); 'ref' = with the reference restriction travel < stop on the")
say("nearest important zone (illustration only)")
m = "imp1_near"
for key, f in (("strategy", lambda r: r["strategy"]), ("day", lambda r: r["time"][:10])):
    g = defaultdict(list)
    for r in A:
        g[f(r)].append(r)
    for k, rs in sorted(g.items()):
        keep = [r for r in rs if not (ratio(r, m) < 1)]
        say(f"  {k:<22} {fmt(stats(rs))} | ref {fmt(stats(keep)) if keep else 'n=0'}")
say("=" * 110)
say("Individual baseline trades (sample A): travel in pips (ratio to the stop)")
for r in A:
    def t(m):
        v = r.get(m)
        return "   -   " if v is None else f"{v:5.1f}({v / r['risk']:.1f})"
    say(f"  {r['time'][:16]} {r['strategy'][:20]:<20} {r['direction']:<4} {regime(r['state'])[:14]:<14} stop {r['risk']:>4} "
        f"pips {r['pips']:+6.1f} | imp {t('imp1_near')} far {t('imp1_far')} next {t('imp_next_near')} any {t('any1_near')} "
        f"oppSTP {t('stp_opp_near')} inter {t('stp_inter')} prim {t('stp_prim')} [{r.get('imp1_types')}]")
open(os.path.join(R, "analyse_output.txt"), "w").write("\n".join(OUT) + "\n")
json.dump(J, open(os.path.join(R, "analyse.json"), "w"), indent=1, default=str)
print("\n".join(OUT))
