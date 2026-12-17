"""S1 swing-flip correction (owner, 16 Dec 2026): functional verification against the recorder evidence.
Production candle store only, mid off. Not a research programme; no outcome or profitability is measured.

Part 1, swings (one causal Frame per timeframe at the last record time; the zigzag is causal, so its swing list at
the end holds every earlier swing exactly as it was found):
  * every 6-16 Dec recorder reversal record outside the two flip spells must be found in the corrected swings at the
    same extreme bar and price; any confirmation-time shift is listed;
  * inside the spells, the corrected swings are listed;
  * confirmation delays: swings whose extreme and bar are unchanged but whose confirmation moved (rule a);
  * swings only in the original or only in the corrected list.
Part 2, outputs: engine.compute corrected vs s1_original=True at the 191 record times, field by field
(move_1h, move_4h, fib, fib_ahead, extent 1h/4h quantiles and model features, td).
Run: nice -n 19 /opt/autobot/.venv/bin/python research/stp_projection/s1_compare.py
"""
import glob, json, os, sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, ROOT)
from prices.store import CandleStore  # noqa: E402
from planner.projection import engine, extent  # noqa: E402
from planner.projection.features import Frame  # noqa: E402

UTC = timezone.utc
REC = os.path.expanduser("~/research/termination_observation/projections")
store = CandleStore(Path("/opt/autobot/data/candles/GBPUSD"), 10 ** 6)
SPELLS = [(datetime(2026, 12, 6, 22, tzinfo=UTC), datetime(2026, 12, 7, 8, tzinfo=UTC)),
          (datetime(2026, 12, 9, 20, tzinfo=UTC), datetime(2026, 12, 10, 16, tzinfo=UTC))]
FROM = datetime(2026, 12, 6, tzinfo=UTC)


def in_spell(t):
    return any(a <= t <= b for a, b in SPELLS)


def P(x):
    return str(engine.P(x))


recs = [json.loads(l) for f in sorted(glob.glob(os.path.join(REC, "2026-12-*.jsonl"))) for l in open(f)]
recs = [r for r in recs if r["scale"] == "swing"]
ats = sorted({r["as_of"] for r in recs})
last = datetime.fromisoformat(ats[-1])
out = []
p = lambda *a: out.append(" ".join(str(x) for x in a))

# ---------------- part 1: swings ----------------
DAYS = {"1h": 160, "4h": 400}
frames = {}
for tf in ("1h", "4h"):
    start = (last - timedelta(days=DAYS[tf])).date()
    c5, _ = engine.load_candles(store, None, start, last)
    frames[tf] = {o: Frame(c5, tf, last, original=o) for o in (True, False)}


def sw_list(F):
    return [dict(kind=k, price=pr, ext_t=F.B[ie]["t"], conf_t=F.B[ic]["known"], ie=ie, ic=ic,
                 rng=F.B[ie]["h"] - F.B[ie]["l"], R=1.5 * F.atr[ic]) for k, pr, ie, ic in F.swings]


p("## Part 1: swings")
for tf in ("1h", "4h"):
    so = [s for s in sw_list(frames[tf][True]) if s["conf_t"] >= FROM]
    sc = [s for s in sw_list(frames[tf][False]) if s["conf_t"] >= FROM]
    key = lambda s: (s["kind"], s["price"], s["ext_t"])
    co = {key(s): s for s in sc}
    oo = Counter(key(s) for s in so)
    revs = [r for r in recs if r["tf"] == tf and r["kind"] == "reversal"]
    found = shifted = missing = 0
    p(f"\n### {tf}: recorder reversal records outside the spells")
    for r in revs:
        at = datetime.fromisoformat(r["as_of"])
        if in_spell(at):
            continue
        E0 = r["move"]["terminated_extreme"]; et = datetime.fromisoformat(r["move"]["origin"]["time"])
        m = [s for s in sc if s["price"] == E0 and s["ext_t"] == et]
        if not m:
            missing += 1; p(f"  NOT FOUND {r['as_of']} E0 {E0} bar {et.isoformat()}"); continue
        found += 1
        if m[0]["conf_t"] != at:
            shifted += 1
            p(f"  shifted: E0 {E0} bar {et:%d %b %H:%M}; confirmation recorder {at:%d %b %H:%M} -> corrected "
              f"{m[0]['conf_t']:%d %b %H:%M}")
    p(f"  {tf}: outside-spell reversal records {found + missing}: found at the same bar and price {found}, "
      f"confirmation shifted {shifted}, not found {missing}")
    p(f"\n### {tf}: corrected swings confirmed inside the spells (and the original count there)")
    for a, b in SPELLS:
        c_in = [s for s in sc if a <= s["conf_t"] <= b]; o_in = [s for s in so if a <= s["conf_t"] <= b]
        p(f"  spell {a:%d %b %H:%M}-{b:%d %b %H:%M}: original {len(o_in)} swings, corrected {len(c_in)}")
        for s in c_in:
            p(f"    corrected {s['kind']} {P(s['price'])} bar {s['ext_t']:%d %b %H:%M} confirmed {s['conf_t']:%d %b %H:%M}")
    p(f"\n### {tf}: confirmation delays (extreme price and bar unchanged, confirmation later)")
    delays = []
    for s in so:
        c = co.get(key(s))
        if c is not None and c["conf_t"] != s["conf_t"]:
            delays.append((s, c))
            p(f"  {s['kind']} {P(s['price'])} bar {s['ext_t']:%d %b %H:%M} (bar range {s['rng']:.1f} vs R {s['R']:.1f}): "
              f"confirmation original {s['conf_t']:%d %b %H:%M} -> corrected {c['conf_t']:%d %b %H:%M}")
    if not delays:
        p("  none")
    frames[tf]["delays"] = delays
    only_o = [s for s in so if key(s) not in co]
    only_c = [s for s in sc if key(s) not in oo]
    p(f"\n### {tf}: swings only in the original ({len(only_o)}) / only in the corrected ({len(only_c)})")
    for s in only_o:
        p(f"  original only: {s['kind']} {P(s['price'])} bar {s['ext_t']:%d %b %H:%M} confirmed {s['conf_t']:%d %b %H:%M}"
          f"{'  [spell]' if in_spell(s['conf_t']) else ''}")
    for s in only_c:
        p(f"  corrected only: {s['kind']} {P(s['price'])} bar {s['ext_t']:%d %b %H:%M} confirmed {s['conf_t']:%d %b %H:%M}"
          f"{'  [spell]' if in_spell(s['conf_t']) else ''}")

# ---------------- part 2: outputs at the 191 record times ----------------
p("\n## Part 2: outputs, corrected vs original, at every record time (production store only, mid off)")
cnt = Counter(); rows = []
USES = {"move": "R1 R5 R6 (move geometry behind fib/extent)", "fib": "R1 R5 R6 (Fibonacci candidates)",
        "extent": "R1 (q50 intermediate) R5 (zones) R6 (destinations, q90)", "td": "-"}
for a in ats:
    at = datetime.fromisoformat(a)
    O = engine.compute(None, store, at, mid=False, s1_original=True)
    C = engine.compute(None, store, at, mid=False)
    diffs = []
    for name in ("move_1h", "move_4h"):
        mo, mc = getattr(O, name), getattr(C, name)
        if mo != mc:
            ks = [k for k in (mo or {}) if (mc or {}).get(k) != mo.get(k)] if mo and mc else ["presence"]
            diffs.append((name, "move", ks, (mo or {}).get("dir"), (mc or {}).get("dir"),
                          f"origin {mo and mo['origin']['price']} ext {mo and mo['extreme']} -> origin {mc and mc['origin']['price']} ext {mc and mc['extreme']}"))
    if O.fib != C.fib or O.fib_ahead != C.fib_ahead:
        diffs.append(("fib", "fib", ["levels" if O.fib != C.fib else "ahead"], None, None,
                      f"F1.000 {O.fib.get('F1.000')} -> {C.fib.get('F1.000')}; ahead {[k for k, _ in O.fib_ahead]} -> {[k for k, _ in C.fib_ahead]}"))
    for tf in ("1h", "4h"):
        eo, ec = O.extent[tf], C.extent[tf]
        if (eo is None) != (ec is None):
            diffs.append((f"extent {tf}", "extent", ["presence"], None, None,
                          f"{'q50 ' + str(eo['q50']) if eo else 'None'} -> {'q50 ' + str(ec['q50']) if ec else 'None'}"))
        elif eo is not None:
            qd = [k for k in extent.Q_KEYS + ("from_utc", "terminated_extreme") if eo[k] != ec[k]]
            used = extent.load(tf).feats
            fd = [k for k in used if eo["features"].get(k) != ec["features"].get(k)]
            if qd or fd:
                diffs.append((f"extent {tf}", "extent", qd + ([f"features {fd}"] if fd else []), None, None,
                              f"q50 {eo['q50']} q90 {eo['q90']} -> q50 {ec['q50']} q90 {ec['q90']}"))
    if O.td != C.td:
        diffs.append(("td", "td", [tf for tf in O.td if O.td[tf] != C.td[tf]], None, None, ""))
    for d in diffs:
        cnt[d[0]] += 1
        rows.append((a, *d))
p(f"record times compared: {len(ats)}; times with a difference, per field: {dict(cnt) or 'none'}")
p("\n| as_of (UTC) | field | what differs | original -> corrected | inputs touched |")
p("|---|---|---|---|---|")
for a, name, grp, ks, do, dc, txt in rows:
    t = datetime.fromisoformat(a)
    dtxt = f"dir {do} -> {dc}; " if do != dc else ""
    p(f"| {t:%d %b %H:%M}{' (spell)' if in_spell(t) else ''} | {name} | {', '.join(map(str, ks))} | {dtxt}{txt} | {USES[grp]} |")

# confirmation delays: did the delayed bar move any R1/R5/R6 input?
p("\n## Confirmation delays: inputs during the delayed bar(s)")
byt = defaultdict(list)
for r in rows: byt[r[0]].append(r[1])
for tf in ("1h", "4h"):
    for s, c in frames[tf]["delays"]:
        ts = [a for a in ats if s["conf_t"] <= datetime.fromisoformat(a) < c["conf_t"]]
        touched = sorted({n for a in ts for n in byt.get(a, [])})
        p(f"  {tf} {P(s['price'])} bar {s['ext_t']:%d %b %H:%M}: delayed record times {[datetime.fromisoformat(a).strftime('%d %b %H:%M') for a in ts]}"
          f" -> fields differing then: {touched or 'none'}")
txt = "\n".join(out)
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "s1_compare_output.txt"), "w").write(txt + "\n")
print(txt)
