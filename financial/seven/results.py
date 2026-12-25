"""The figures of the seven-pair runs: python -m financial.seven.results ROOT          ROOT/runs/*.json -> ROOT/results/

summary.json (every profile, cost and year, with the acceptance gates on 2025), monthly.csv, trades.csv (the ledger), breakdown.csv (by
pair, source, with or against the larger directions, phase, scale, and so on) and refusals.csv. Nothing here is chosen by its result."""
from __future__ import annotations

import csv
import gzip
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import Any, Callable

from financial.results import figures, gates, months

YEARS = ("2024", "2025", "2026")


def facts(t: dict) -> dict:
    r = t.get("record") or {}
    rel = r.get("relation") or {}
    room = r.get("room") or {}
    return {"with_1w": rel.get("1w"), "with_1d": rel.get("1d"), "with_4h": rel.get("4h"), "with_1h": rel.get("1h"),
            "context": "against Daily or H4" if r.get("countertrend") else "all four aligned" if set(rel.values()) == {"aligned"} else "not against, not all aligned",
            "governing_scale": r.get("scale"), "phase": r.get("phase"), "reversal": r.get("reversal"), "h1_phase": r.get("h1_phase"), "h4_phase": r.get("h4_phase"),
            "m5_phase": r.get("m5_phase"), "displacement_pips": r.get("displacement_pips"), "retraced": r.get("retraced"),
            "hours_since_seen": r.get("hours_since_seen"), "hours_since_confirmed": r.get("hours_since_confirmed"), "room_ratio": room.get("ratio"),
            "room_boundary": room.get("boundary"), "breadth_D5": (r.get("usd_breadth") or {}).get("D5"), "breadth_H4_6": (r.get("usd_breadth") or {}).get("H4_6")}


def line(ts: list[dict]) -> dict:
    won, lost = [float(t["gbp"]) for t in ts if float(t["gbp"]) > 0], [-float(t["gbp"]) for t in ts if float(t["gbp"]) < 0]
    h = [(datetime.fromisoformat(t["closed"]) - datetime.fromisoformat(t["opened"])).total_seconds() / 3600 for t in ts]
    n = len(ts)
    f = [facts(t) for t in ts]
    num = lambda k: [float(x[k]) for x in f if x[k] is not None]                        # noqa: E731
    mid = lambda x: round(median(x), 2) if x else None                                  # noqa: E731
    return {"trades": n, "net_pips": round(sum(float(t["pips"]) for t in ts), 1), "net_gbp": round(sum(won) - sum(lost), 2),
            "profit_factor": round(sum(won) / sum(lost), 3) if won and lost else None, "won_pct": round(100 * len(won) / n, 1),
            "spread_pips": round(sum((float(t["offer"]) - float(t["bid"])) for t in ts if "offer" in t), 1),
            "gross_pips_before_spread": round(sum(float(t["pips"]) + float(t["offer"]) - float(t["bid"]) for t in ts if "offer" in t), 1),
            "hours_median": mid(h), "displacement_median": mid(num("displacement_pips")), "hours_since_seen_median": mid(num("hours_since_seen")),
            "mfe_median": mid([t["mfe"] for t in ts]), "mae_median": mid([t["mae"] for t in ts])}


CUTS: dict[str, Callable] = {
    "all": lambda t, f: "all", "pair": lambda t, f: t["pair"], "source": lambda t, f: t["source"], "direction": lambda t, f: t["direction"], "context": lambda t, f: f["context"],
    "weekly": lambda t, f: f["with_1w"], "daily": lambda t, f: f["with_1d"], "h4": lambda t, f: f["with_4h"], "h1": lambda t, f: f["with_1h"],
    "governing scale": lambda t, f: f["governing_scale"], "phase": lambda t, f: f["phase"], "reversal": lambda t, f: f["reversal"],
    "5-minute phase": lambda t, f: f["m5_phase"], "breadth D5 and H4": lambda t, f: f"{f['breadth_D5']}/{f['breadth_H4_6']}",
    "exit": lambda t, f: t["why"].split(":")[0], "nights": lambda t, f: "overnight" if t["nights"] else "same day"}


def main(argv: list[str]) -> int:
    root = Path(argv[0])
    runs, out = root / "runs", root / "results"
    out.mkdir(exist_ok=True)
    summary: dict = {}
    mrows, trows, brows, rrows = [], [], [], []
    for f in sorted(runs.glob("*.json")):
        d = json.loads(f.read_text())
        name, cost = d["profile"], d["cost"]["name"]
        s = summary.setdefault(name, {"sha256": d["sha256"], "news_not_covered": d["news_not_covered"], "costs": {}})
        by_year: Any = {}
        for y, p in d["periods"].items():
            x = figures(p | {"events": []})
            x["signals"] = p["signals"]
            by_year[y] = x
            mrows += [{"profile": name, "cost": cost, "year": y} | m for m in months(p)]
            if cost == "recorded":
                for t in p["trades"]:
                    trows.append({"profile": name, "year": y} | {k: v for k, v in t.items() if k != "record"} | facts(t))
        s["costs"][cost] = by_year
        if cost in ("recorded", "small_stake"):
            for y in (*d["periods"], "all"):
                ts = [t for k, p in d["periods"].items() for t in p["trades"] if y in (k, "all")]
                for cut, key in CUTS.items():
                    g = defaultdict(list)
                    for t in ts:
                        g[str(key(t, facts(t)))].append(t)
                    brows += [{"profile": name, "cost": cost, "year": y, "cut": cut, "value": v} | line(x) for v, x in sorted(g.items())]
    for f in sorted(runs.glob("*.decisions.jsonl.gz")):
        name, n = f.name.split(".")[0], Counter()
        with gzip.open(f, "rt") as g:
            for raw in g:
                if '"event":"refused"' in raw:
                    r = json.loads(raw)
                    src = r["kind"]
                    n[r["period"], src, "any reason"] += 1
                    for w in {w.split(":")[0] for w in r["reasons"]}:
                        n[r["period"], src, w] += 1
                elif '"event":"opened"' in raw:
                    r = json.loads(raw)
                    n[r["period"], r["position"]["kind"], "OPENED"] += 1
        rrows += [{"profile": name, "year": y, "source": s, "reason": w, "signals": v} for (y, s, w), v in sorted(n.items())]
    for s in summary.values():
        c = s["costs"]
        for y in YEARS:
            if y in c.get("recorded", {}):
                s[f"gates_{y}"] = gates(c["recorded"][y], c.get("combined", {}).get(y))
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    for n, rows in (("monthly.csv", mrows), ("trades.csv", trows), ("breakdown.csv", brows), ("refusals.csv", rrows)):
        if rows:
            with (out / n).open("w", newline="") as f:
                w = csv.DictWriter(f, list(dict.fromkeys(k for r in rows for k in r)))
                w.writeheader()
                w.writerows(rows)
    for n, s in summary.items():
        for c, ys in s["costs"].items():
            print(f"{n:28}{c:12}", "  ".join(f"{y}: {x['trades']:4} tr {x['net_pips']:8} p £{x['net_gbp']:8} PF {x['profit_factor']} DD {x['max_drawdown_pct']}%" for y, x in ys.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
