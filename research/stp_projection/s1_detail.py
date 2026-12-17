"""S1 swing-flip correction: the classified swing check and the structured output comparison (supersedes the raw
listing of s1_compare.py, whose output s1_compare_output.txt is kept). Production store only, mid off.

Part 1. Every ORIGINAL swing confirmed from 6 Dec on is classed:
  flip     its extreme bar is the previous swing's extreme bar (the other end of the same bar, reached through the
           re-seed): the mechanism the correction removes;
  genuine  otherwise.
Each genuine swing is looked up in the corrected swings at the same kind, price and bar: same confirmation, a
confirmation delay (rule a), or not found (listed with the bar ranges). Every recorder reversal record of 6-16 Dec is
mapped to its original swing (extreme price, bar and confirmation), so each record is classed too.
Part 2. compute() corrected vs s1_original=True at every record time; differences classed per field:
  move: direction / origin / extreme / previous leg A-B / leg_n only;  fib: levels / ahead list;
  extent: presence / q50 / q90 / other quantiles / features only.
A difference is MATERIAL when it changes a direction, an origin or extreme price, a Fibonacci level, or an extent
quantile by 0.1 or more (or its presence). Both states are saved (s1_states.jsonl.gz) for re-reading without a rerun.
Run: nice -n 19 /opt/autobot/.venv/bin/python research/stp_projection/s1_detail.py
"""
import glob, gzip, json, os, sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
from prices.store import CandleStore  # noqa: E402
from planner.projection import engine  # noqa: E402
from planner.projection.features import Frame  # noqa: E402

UTC = timezone.utc
REC = os.path.expanduser("~/research/termination_observation/projections")
store = CandleStore(Path("/opt/autobot/data/candles/GBPUSD"), 10 ** 6)
SPELLS = [(datetime(2026, 12, 6, 22, tzinfo=UTC), datetime(2026, 12, 7, 8, tzinfo=UTC)),
          (datetime(2026, 12, 9, 20, tzinfo=UTC), datetime(2026, 12, 10, 16, tzinfo=UTC))]
FROM = datetime(2026, 12, 6, tzinfo=UTC)
spell = lambda t: any(a <= t <= b for a, b in SPELLS)
fmt = lambda t: t.strftime("%d %b %H:%M")
out = []
p = lambda *a: out.append(" ".join(str(x) for x in a))

recs = [json.loads(l) for f in sorted(glob.glob(os.path.join(REC, "2026-12-*.jsonl"))) for l in open(f)]
recs = [r for r in recs if r["scale"] == "swing"]
ats = sorted({r["as_of"] for r in recs})
last = datetime.fromisoformat(ats[-1])

# ---------------- part 1 ----------------
p("## Part 1: swings, classified (original swings confirmed from 6 Dec)")
for tf, days in (("1h", 160), ("4h", 400)):
    c5, _ = engine.load_candles(store, None, (last - timedelta(days=days)).date(), last)
    FO, FC = Frame(c5, tf, last, original=True), Frame(c5, tf, last)
    B = FO.B

    def rows(F):
        return [dict(n=n, kind=k, price=pr, ie=ie, ic=ic, ext=B[ie]["t"], conf=B[ic]["known"],
                     rng=B[ie]["h"] - B[ie]["l"], R=1.5 * F.atr[ic]) for n, (k, pr, ie, ic) in enumerate(F.swings)]
    so, sc = rows(FO), rows(FC)
    for s in so:
        if s["n"] > 0 and so[s["n"] - 1]["ie"] == s["ie"]:
            s["cls"] = "flip"                      # the other end of the previous swing's bar (re-seed)
        elif s["ie"] == s["ic"]:
            s["cls"] = "same-bar"                  # the bar that made the extreme also confirmed the reversal
        else:
            s["cls"] = "genuine"
    cidx = {(s["kind"], s["price"], s["ie"]): s for s in sc}
    gen = [s for s in so if s["conf"] >= FROM and s["cls"] == "genuine"]
    flips = [s for s in so if s["conf"] >= FROM and s["cls"] == "flip"]
    sbar = [s for s in so if s["conf"] >= FROM and s["cls"] == "same-bar"]
    sb_del = [(s, cidx[(s["kind"], s["price"], s["ie"])]) for s in sbar if (s["kind"], s["price"], s["ie"]) in cidx]
    sb_sup = [s for s in sbar if (s["kind"], s["price"], s["ie"]) not in cidx]
    same = [s for s in gen if (c := cidx.get((s["kind"], s["price"], s["ie"]))) and c["ic"] == s["ic"]]
    delayed = [(s, cidx[(s["kind"], s["price"], s["ie"])]) for s in gen
               if (c := cidx.get((s["kind"], s["price"], s["ie"]))) and c["ic"] != s["ic"]]
    lost = [s for s in gen if (s["kind"], s["price"], s["ie"]) not in cidx]
    oidx = {(s["kind"], s["price"], s["ie"]) for s in so}
    new = [s for s in sc if s["conf"] >= FROM and (s["kind"], s["price"], s["ie"]) not in oidx]
    p(f"\n### {tf}")
    p(f"original swings: {len(gen) + len(flips) + len(sbar)} = genuine {len(gen)} + same-bar {len(sbar)} + flip {len(flips)} "
      f"(flip inside the two spells {sum(spell(s['conf']) for s in flips)}, outside {sum(not spell(s['conf']) for s in flips)})")
    p(f"genuine swings: same extreme bar, price and confirmation {len(same)}; confirmation delay {len(delayed)}; "
      f"not found {len(lost)}")
    p(f"corrected swings that are not an original swing: {len(new)}")
    p(f"same-bar reversals (rule a): kept with a confirmation delay {len(sb_del)}; not kept {len(sb_sup)} "
      "(price made a new extreme in the old direction before a later bar met the reversal test)")
    p("\nconfirmation delays (extreme price and bar unchanged):")
    p("| extreme | bar (start) | bar range vs R | confirmation original -> corrected |")
    p("|---|---|---|---|")
    for s, c in delayed + sb_del:
        p(f"| {s['kind']} {engine.P(s['price'])} | {fmt(s['ext'])} | {s['rng']:.1f} vs {s['R']:.1f} | {fmt(s['conf'])} -> {fmt(c['conf'])} |")
    p("\nsame-bar reversals not kept (extreme, bar, original confirmation; the next extreme of the old move):")
    for s in sb_sup:
        nx = FC.st[s["ic"] + 1] if s["ic"] + 1 < len(FC.st) else None
        p(f"  {s['kind']} {engine.P(s['price'])} bar {fmt(s['ext'])} (range {s['rng']:.1f} vs R {s['R']:.1f}) confirmed "
          f"{fmt(s['conf'])}{' [spell]' if spell(s['conf']) else ''}; corrected after the next bar: {nx and nx['d']} "
          f"extreme {nx and engine.P(nx['E'])} bar {nx and fmt(B[nx['iE']]['t'])}")
    if lost:
        p("\ngenuine swings not found:")
        for s in lost:
            prev = so[s["n"] - 1]
            p(f"  {s['kind']} {engine.P(s['price'])} bar {fmt(s['ext'])} confirmed {fmt(s['conf'])}; previous swing "
              f"{prev['kind']} {engine.P(prev['price'])} bar {fmt(prev['ext'])} (range {prev['rng']:.1f} vs R {prev['R']:.1f})")
    if new:
        p("\ncorrected swings that are not an original swing:")
        for s in new:
            p(f"  {s['kind']} {engine.P(s['price'])} bar {fmt(s['ext'])} confirmed {fmt(s['conf'])}{' [spell]' if spell(s['conf']) else ''}")
    p("\nflip swings removed (original only), with the bar they flip on:")
    for s in flips:
        p(f"  {s['kind']} {engine.P(s['price'])} bar {fmt(s['ext'])} (range {s['rng']:.1f} vs R {s['R']:.1f}) confirmed "
          f"{fmt(s['conf'])}{' [spell]' if spell(s['conf']) else ''}; corrected has it: {(s['kind'], s['price'], s['ie']) in cidx}")
    # recorder reversal records
    byconf = {(s["price"], s["ext"].isoformat(), s["conf"].isoformat()): s for s in so}
    cnt = Counter()
    for r in recs:
        if r["tf"] != tf or r["kind"] != "reversal":
            continue
        s = byconf.get((r["move"]["terminated_extreme"], r["move"]["origin"]["time"], r["as_of"]))
        if s is None:
            cnt["unmapped"] += 1; continue
        k = (s["kind"], s["price"], s["ie"])
        res = ("same" if k in cidx and cidx[k]["ic"] == s["ic"] else "delayed" if k in cidx else "not in corrected")
        cnt[(s["cls"], "spell" if spell(datetime.fromisoformat(r["as_of"])) else "outside", res)] += 1
    p(f"\nrecorder reversal records ({tf}), by class, spell and corrected result: " +
      "; ".join(f"{'/'.join(k) if isinstance(k, tuple) else k}: {v}" for k, v in sorted(cnt.items(), key=str)))

if "--part1" in sys.argv:
    txt = "\n".join(out)
    open(os.path.join(HERE, "s1_detail_part1_output.txt"), "w").write(txt + "\n")
    print(txt)
    sys.exit(0)

# ---------------- part 2 ----------------
p("\n## Part 2: outputs at every record time, corrected vs original (production store only, mid off)")
cls = Counter(); mat_rows = []; states = gzip.open(os.path.join(HERE, "s1_states.jsonl.gz"), "wt")
for a in ats:
    at = datetime.fromisoformat(a)
    O = engine.compute(None, store, at, mid=False, s1_original=True)
    C = engine.compute(None, store, at, mid=False)
    states.write(json.dumps(dict(as_of=a, original=O.as_dict(), corrected=C.as_dict())) + "\n")
    row = {}
    for name in ("move_1h", "move_4h"):
        mo, mc = getattr(O, name), getattr(C, name)
        if mo == mc:
            continue
        if mo is None or mc is None:
            row[name] = "presence"; cls[(name, "presence")] += 1; continue
        if mo["dir"] != mc["dir"]: k = "direction"
        elif mo["origin"] != mc["origin"]: k = "origin"
        elif (mo["extreme"], mo["extreme_utc"]) != (mc["extreme"], mc["extreme_utc"]): k = "extreme"
        elif (mo["A"], mo["B"]) != (mc["A"], mc["B"]): k = "previous leg"
        elif mo["leg_n"] != mc["leg_n"]: k = "leg_n only"
        else: k = "other"
        cls[(name, k)] += 1
        if k in ("direction", "origin", "extreme", "presence"):
            row[name] = f"{mo['dir']} {mo['origin']['price']}->{mo['extreme']} | {mc['dir']} {mc['origin']['price']}->{mc['extreme']}"
        elif k == "previous leg":
            row[name + "_leg"] = True
    if O.fib != C.fib:
        cls[("fib", "levels")] += 1
        fa = lambda s: ", ".join(f"{k[1:]} {v}" for k, v in s.fib_ahead[:2]) or "none ahead"
        row["fib"] = f"{fa(O)} | {fa(C)}"
    elif O.fib_ahead != C.fib_ahead:
        cls[("fib", "ahead only")] += 1
    for tf in ("1h", "4h"):
        eo, ec = O.extent[tf], C.extent[tf]
        if eo == ec:
            continue
        if (eo is None) != (ec is None):
            cls[(f"extent {tf}", "presence")] += 1
            row[f"extent {tf}"] = f"{'q50 %s q90 %s' % (eo['q50'], eo['q90']) if eo else 'none'} | {'q50 %s q90 %s' % (ec['q50'], ec['q90']) if ec else 'none'}"
            continue
        if eo["q50"] != ec["q50"] or eo["q90"] != ec["q90"]:
            cls[(f"extent {tf}", "q50/q90")] += 1
            row[f"extent {tf}"] = f"q50 {eo['q50']} q90 {eo['q90']} | q50 {ec['q50']} q90 {ec['q90']}"
        elif any(eo[k] != ec[k] for k in ("q10", "q25", "q75")):
            cls[(f"extent {tf}", "q10/q25/q75 only")] += 1
            row[f"extent {tf}"] = "q10/q25/q75 only"
        else:
            cls[(f"extent {tf}", "features/y only, quantiles equal")] += 1
    if O.td != C.td:
        cls[("td", "differs")] += 1
    mat = {k: v for k, v in row.items() if not k.endswith("_leg")}
    if mat:
        mat_rows.append((at, mat))
states.close()
p(f"record times: {len(ats)}")
p("\n| field | class | record times |")
p("|---|---|---|")
for (f_, k), v in sorted(cls.items()):
    p(f"| {f_} | {k} | {v} |")
p(f"\nrecord times with a MATERIAL difference: {len(mat_rows)} (inside the two spells {sum(spell(t) for t, _ in mat_rows)})")
p("\n| as_of | move_1h (dir origin->extreme: original / corrected) | fib, nearest two ahead (orig / corr) | extent 1h (orig / corr) | move_4h | extent 4h (orig / corr) |")
p("|---|---|---|---|---|---|")
for t, m in mat_rows:
    p(f"| {fmt(t)}{' (spell)' if spell(t) else ''} | {m.get('move_1h', '')} | {m.get('fib', '')} | {m.get('extent 1h', '')} | "
      f"{m.get('move_4h', '')} | {m.get('extent 4h', '')} |")
txt = "\n".join(out)
open(os.path.join(HERE, "s1_detail_output.txt"), "w").write(txt + "\n")
print(txt[:3000])
