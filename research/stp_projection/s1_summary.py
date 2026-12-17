"""S1 correction: summary of the corrected-vs-original outputs from the states s1_detail.py saved (s1_states.jsonl.gz;
no engine run), plus a frames-only check on the original swings. Production store only.
  * sizes (pips) of the differences in the R1 / R5 / R6 inputs: the nearest Fibonacci level ahead, extent q50 and q90;
  * the inputs at each confirmation-delay hour (original confirmation time);
  * whether each same-bar reversal the corrected rule does not keep was followed, in the original, by a flip back on
    the same bar.
Run: nice -n 19 /opt/autobot/.venv/bin/python research/stp_projection/s1_summary.py
"""
import gzip, json, os, statistics, sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))
from prices.store import CandleStore  # noqa: E402
from planner.projection import engine  # noqa: E402
from planner.projection.features import Frame  # noqa: E402

UTC = timezone.utc
rows = [json.loads(l) for l in gzip.open(os.path.join(HERE, "s1_states.jsonl.gz"), "rt")]
out = []
p = lambda *a: out.append(" ".join(str(x) for x in a))
D = lambda x: None if x is None else Decimal(x)


def dist(xs):
    xs = sorted(xs)
    if not xs:
        return "n 0"
    big = lambda k: sum(1 for x in xs if x >= k)
    return (f"n {len(xs)}: equal {sum(1 for x in xs if x == 0)}, median {statistics.median(xs):.1f}, "
            f">= 5 pips {big(5)}, >= 20 pips {big(20)}, max {xs[-1]:.1f}")


def nearest(s):
    return D(s["fib_ahead"][0][1]) if s["fib_ahead"] else None


p("## Sizes of the R1/R5/R6 input differences at the record times (pips; corrected vs original)")
fa, q50 = [], {"1h": [], "4h": []}
q90 = {"1h": [], "4h": []}
pres = {"fib none either side": 0, "1h": 0, "4h": 0}
dirs = {"1h": 0, "4h": 0}
for r in rows:
    o, c = r["original"], r["corrected"]
    no, nc = nearest(o), nearest(c)
    if no is None or nc is None:
        pres["fib none either side"] += (no is None) != (nc is None)
    else:
        fa.append(float(abs(no - nc)))
    for tf in ("1h", "4h"):
        eo, ec = o["extent"][tf], c["extent"][tf]
        if (eo is None) != (ec is None):
            pres[tf] += 1
        elif eo is not None:
            q50[tf].append(float(abs(D(eo["q50"]) - D(ec["q50"]))))
            q90[tf].append(float(abs(D(eo["q90"]) - D(ec["q90"]))))
    for tf, k in (("1h", "move_1h"), ("4h", "move_4h")):
        if o[k] and c[k] and o[k]["dir"] != c[k]["dir"]:
            dirs[tf] += 1
p(f"record times {len(rows)}")
p(f"- move direction differs: 1h {dirs['1h']}, 4h {dirs['4h']}")
p(f"- nearest Fibonacci level ahead (R1, R5, R6): {dist(fa)}; present on one side only {pres['fib none either side']}")
for tf in ("1h", "4h"):
    p(f"- extent {tf} q50 (R1 intermediate, R5 zone, R6 destination): {dist(q50[tf])}; present on one side only {pres[tf]}")
    p(f"- extent {tf} q90 (R6 q90 rule): {dist(q90[tf])}")

p("\n## Inputs at each confirmation-delay hour (the original confirmation time; corrected not yet reversed)")
DELAYS = [("1h", "2026-12-07T09:00:00+00:00"), ("1h", "2026-12-08T09:00:00+00:00"), ("1h", "2026-12-08T12:00:00+00:00"),
          ("1h", "2026-12-09T07:00:00+00:00"), ("1h", "2026-12-09T20:00:00+00:00"), ("1h", "2026-12-16T13:00:00+00:00")]
by = {r["as_of"]: r for r in rows}
p("| hour | move_1h original | move_1h corrected | nearest Fib ahead o / c | extent 1h q50 / q90 original | extent 1h corrected |")
p("|---|---|---|---|---|---|")
for tf, a in DELAYS:
    r = by.get(a)
    if r is None:
        p(f"| {a[5:16]} | no record time | | | | |"); continue
    o, c = r["original"], r["corrected"]
    mv = lambda m: f"{m['dir']} {m['origin']['price']} -> {m['extreme']}" if m else "none"
    ex = lambda e: f"{e['q50']} / {e['q90']} (from {e['from_utc'][5:16]})" if e else "none"
    fa_ = lambda s: s["fib_ahead"][0][0] + " " + s["fib_ahead"][0][1] if s["fib_ahead"] else "none"
    p(f"| {a[5:16]} | {mv(o['move_1h'])} | {mv(c['move_1h'])} | {fa_(o)} / {fa_(c)} | {ex(o['extent']['1h'])} | {ex(c['extent']['1h'])} |")

p("\n## Same-bar reversals not kept: followed in the original by a flip back on the same bar?")
store = CandleStore(Path("/opt/autobot/data/candles/GBPUSD"), 10 ** 6)
last = datetime.fromisoformat(rows[-1]["as_of"])
for tf, days in (("1h", 160), ("4h", 400)):
    c5, _ = engine.load_candles(store, None, (last - timedelta(days=days)).date(), last)
    FO, FC = Frame(c5, tf, last, original=True), Frame(c5, tf, last)
    keys = {(k, pr, ie) for k, pr, ie, ic in FC.swings}
    n = flipped = 0
    for idx, (k, pr, ie, ic) in enumerate(FO.swings):
        if FO.B[ic]["known"] < datetime(2026, 12, 6, tzinfo=UTC) or ie != ic or (k, pr, ie) in keys:
            continue
        if idx > 0 and FO.swings[idx - 1][2] == ie:
            continue                                   # itself a flip
        n += 1
        nxt = FO.swings[idx + 1] if idx + 1 < len(FO.swings) else None
        flipped += bool(nxt and nxt[2] == ie)
    p(f"- {tf}: {n} not kept; followed by a flip back on the same bar in the original: {flipped}")
txt = "\n".join(out)
open(os.path.join(HERE, "s1_summary_output.txt"), "w").write(txt + "\n")
print(txt)
