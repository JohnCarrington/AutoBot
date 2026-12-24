"""The runs' figures and the acceptance gates (multi-currency specification section 11.3).

    python -m financial.results RUNS OUT          every RUNS/<PROFILE>.<COST>.json -> OUT/summary.json, monthly.csv, trades.csv"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Any

import numpy as np

SEED, RESAMPLES = 20261224, 10_000
START = 10000.0


def group(t: dict) -> str:
    """Trades of one movement count once."""
    return t["movement"] or t["id"]


def bootstrap(days: list[tuple[str, float]], weeks: int) -> tuple[float, float] | None:
    """The 95% interval of the mean daily return, in blocks of whole weeks (weekdays without a trade are zeros)."""
    blocks: dict = defaultdict(list)
    for d, r in days:
        y = date.fromisoformat(d)
        blocks[(y - timedelta(days=y.weekday())).toordinal() // 7 // weeks].append(r)
    b = list(blocks.values())
    if len(b) < 8:
        return None
    total, n = np.array([sum(x) for x in b]), np.array([len(x) for x in b])
    pick = np.random.default_rng(SEED).integers(0, len(b), (RESAMPLES, len(b)))
    means = total[pick].sum(1) / n[pick].sum(1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def daily(p: dict) -> list[tuple[str, float]]:
    """Returns of each weekday on the day before's marked equity."""
    out, last = [], START
    for d, v in sorted(p["daily"].items()):
        v = float(v)
        if date.fromisoformat(d).weekday() < 5:
            out.append((d, v / last - 1))
            last = v
    return out


def months(p: dict) -> list[dict]:
    ends, out, last = {}, [], START
    for d, v in sorted(p["daily"].items()):
        ends[d[:7]] = float(v)
    by = defaultdict(list)
    for t in p["trades"]:
        by[t["closed"][:7]].append(t)
    for m, v in sorted(ends.items()):
        ts = by.get(m, [])
        out.append({"month": m, "trades": len(ts), "net_pips": round(sum(float(t["pips"]) for t in ts), 1), "gbp": round(v - last, 2),
                    "return_pct": round(100 * (v / last - 1), 3), "marked_equity": round(v, 2)})
        last = v
    return out


def figures(p: dict) -> dict:
    ts = p["trades"]
    won, lost = [t for t in ts if float(t["gbp"]) > 0], [t for t in ts if float(t["gbp"]) < 0]
    gain, loss = sum(float(t["gbp"]) for t in won), -sum(float(t["gbp"]) for t in lost)
    ms, ds = months(p), daily(p)
    end = float(sorted(p["daily"].items())[-1][1]) if p["daily"] else START
    hours = sorted((datetime.fromisoformat(t["closed"]) - datetime.fromisoformat(t["opened"])).total_seconds() / 3600 for t in ts)
    r = [float(t["pips"]) / float(t["first_stop_pips"]) for t in ts if float(t["first_stop_pips"])]
    sized = sum(float(t["size"]) * t["nights"] for t in ts)
    refused = Counter(w.split(":")[0] for e in p["events"] if e["event"] == "refused" for w in e["reasons"])
    return {
        "trades": len(ts), "groups": len({group(t) for t in ts}), "won": len(won), "lost": len(lost), "even": len(ts) - len(won) - len(lost),
        "net_pips": round(sum(float(t["pips"]) for t in ts), 1), "net_gbp": round(end - START, 2), "return_pct": round(100 * (end / START - 1), 3),
        "profit_factor": round(gain / loss, 3) if gain and loss else None, "max_drawdown_pct": round(100 * float(p["max_drawdown"][0]), 3),
        "drawdown_at": p["max_drawdown"][1], "median_month_pct": round(median(m["return_pct"] for m in ms), 3) if ms else None,
        "months": len(ms), "months_up": sum(m["gbp"] > 0 for m in ms), "expectancy_gbp": round((gain - loss) / len(ts), 2) if ts else None,
        "average_r": round(sum(r) / len(r), 3) if r else None, "average_win_pips": round(sum(float(t["pips"]) for t in won) / len(won), 1) if won else None,
        "average_loss_pips": round(sum(float(t["pips"]) for t in lost) / len(lost), 1) if lost else None,
        "largest_share_of_gains": round(max(float(t["gbp"]) for t in won) / gain, 3) if won else None,
        "hours_median": round(median(hours), 1) if hours else None, "hours_most": round(hours[-1], 1) if hours else None,
        "nights": sum(t["nights"] for t in ts), "break_even_pips_a_night": round((gain - loss) / sized, 2) if sized else None,
        "mfe_median": round(median(t["mfe"] for t in ts), 1) if ts else None, "mae_median": round(median(t["mae"] for t in ts), 1) if ts else None,
        "ci_week": bootstrap(ds, 1), "ci_4_weeks": bootstrap(ds, 4), "open": p["open"], "halted": p["halted"],
        "signals": sum(e["event"] == "signal" for e in p["events"]), "refused": dict(refused.most_common()),
        "exits": dict(Counter(t["why"].split(":")[0] for t in ts).most_common()),
        "by_strategy": {s: [sum(t["strategy"] == s for t in ts), round(sum(float(t["pips"]) for t in ts if t["strategy"] == s), 1)] for s in sorted({t["strategy"] for t in ts})}}


def gates(f: dict, combined: dict | None) -> dict:
    """Pass, fail, or blocked, each on 2025 (the pseudo-holdout: examined before, never called unseen)."""
    g = {"net positive": f["net_gbp"] > 0, "profit factor 1.20": (f["profit_factor"] or 0) >= 1.2, "drawdown at most 10%": f["max_drawdown_pct"] <= 10,
         "median month positive": (f["median_month_pct"] or 0) > 0, "50 independent groups": f["groups"] >= 50,
         "positive under combined stress": combined is not None and combined["net_gbp"] > 0,
         "no trade over a quarter of the gains": f["largest_share_of_gains"] is not None and f["largest_share_of_gains"] <= .25}
    out = {k: "PASS" if v else "FAIL" for k, v in g.items()}
    out["financing known"] = "BLOCKED" if f["nights"] else "PASS"
    out["verdict"] = "FAIL" if "FAIL" in out.values() else "BLOCKED" if "BLOCKED" in out.values() else "PASS"
    return out


def audit(run: dict, ticks: Any, hours: Any, slip: float = 0) -> list[str]:
    """Every fill worked out again from the raw ticks, without the replay's code. What does not agree."""
    bad, spec = [], defaultdict(list)
    from datetime import timezone
    for name, p in run["periods"].items():
        for t in p["trades"]:
            spec[hours.session(datetime.fromisoformat(t["opened"]))].append(t)
    for w, ts in sorted(spec.items()):
        ticks.week(*w)
        for t in ts:
            up = t["direction"] == "up"
            a, b = (datetime.fromisoformat(t[k]) for k in ("opened", "closed"))
            i, j = (int(np.searchsorted(ticks.t, int(x.replace(tzinfo=timezone.utc).timestamp()) * 10**9 + x.microsecond * 1000)) for x in (a, b))
            if b > w[1]:                                    # held over a weekend: only its entry is here
                j = None
            e = (ticks.offer if up else ticks.bid)[i] / 10 + (slip if up else -slip)
            if abs(e - float(t["entry"])) > 1e-6:
                bad.append(f"{t['id']}: in at {t['entry']}, the tick says {e}")
            if j is None:
                continue
            x = (ticks.bid if up else ticks.offer)[j] / 10 + (-slip if up else slip)
            if t["why"] == "TARGET":
                target = float(t["exit"])
                if (x - target if up else target - x) < -slip - 1e-6:
                    bad.append(f"{t['id']}: the target {target} was not reached ({x})")
            elif abs(x - float(t["exit"])) > 1e-6:
                bad.append(f"{t['id']}: out at {t['exit']}, the tick says {x}")
            seen = (ticks.bid if up else ticks.offer)[i + 1:j]
            if len(seen):
                worst = (seen.min() / 10 - float(t["entry"])) * (1 if up else -1) if up else (float(t["entry"]) - seen.max() / 10)
                if t["why"] in ("TARGET",) and worst <= -float(t["first_stop_pips"]):
                    bad.append(f"{t['id']}: its stop was passed before its target")
    return bad


def main(argv: list[str]) -> int:
    runs, out = Path(argv[0]), Path(argv[1])
    out.mkdir(parents=True, exist_ok=True)
    got: dict = {}
    for f in sorted(runs.glob("*.json")):
        d = json.loads(f.read_text())
        got[d["profile"], d["cost"]["name"]] = d
    summary, mrows, trows = {}, [], []
    for (name, cost), d in got.items():
        s = summary.setdefault(name, {"sha256": d["sha256"], "costs": {}})
        s["costs"][cost] = {k: figures(p) for k, p in d["periods"].items()}
        if cost in ("recorded", "combined", "small_stake"):
            for k, p in d["periods"].items():
                mrows += [{"profile": name, "cost": cost, "period": k} | m for m in months(p)]
                trows += [{"profile": name, "cost": cost, "period": k} | t for t in p["trades"]] if cost != "combined" else []
    for s in summary.values():
        c = s["costs"]
        if "2025" in c.get("recorded", {}):
            s["gates_2025"] = gates(c["recorded"]["2025"], c.get("combined", {}).get("2025"))
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    for n, rows in (("monthly.csv", mrows), ("trades.csv", trows)):
        if rows:
            with (out / n).open("w", newline="") as f:
                w = csv.DictWriter(f, list(rows[0]))
                w.writeheader()
                w.writerows(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
