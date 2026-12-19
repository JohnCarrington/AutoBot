"""Per-movement recognition table (1H and 4H reference movements) from out/<run>/per_leg.csv."""
import csv, sys
from collections import defaultdict
from pathlib import Path
HERE = Path(__file__).resolve().parent
M = ["B1", "C1", "A5", "B5", "C5"]
def fmt(r):
    if r["carried"] == "True": return "carried"
    if r["missed"] == "True": return "missed"
    return f"{r['recognised'][8:10]} {r['recognised'][11:16]} (+{float(r['delay_min']):.0f}m, {float(r['delay_pips']):.1f}p, {float(r['remaining_pct']):.0f}% left)"
for run in sys.argv[1:]:
    rows = list(csv.DictReader((HERE / "out" / run / "per_leg.csv").open()))
    for tf in ("4h", "1h"):
        by = defaultdict(dict)
        for r in rows:
            if r["ref_tf"] == tf and r["method"] in M + ["B4", "C4"]:
                by[(r["t0"], r["dir"], r["t1"], r["size_pips"])][r["method"]] = r
        ms = (["B4", "C4"] if tf == "4h" else []) + M
        print(f"\n#### {run}: {tf.upper()} movements\n")
        print("| began (UTC, bar end) | dir | pips | ended | " + " | ".join(ms) + " |")
        print("|---|---|---|---|" + "---|" * len(ms))
        for (t0, d, t1, sz), v in sorted(by.items()):
            print(f"| {t0[5:10]} {t0[11:16]} | {d} | {float(sz):.0f} | {t1[5:10]} {t1[11:16]} | " + " | ".join(fmt(v[m]) for m in ms) + " |")
