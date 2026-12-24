"""What the new assessment read, and what the profiles did, in the windows of the nine requirements v1.15 did not meet.

    python -m financial.nine WORK OUT.json           WORK holds assess/, runs/ and recent/

It repairs nothing: v1.15's own results stand. A reading is the shared assessment's at a 5-minute close."""
from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

NINE = (("2026-12-15", "Ranging"), ("2026-12-15", "Failed breakout"), ("2026-12-16", "Trend correction"),
        ("2026-12-17", "Trend reversal"), ("2026-12-21", "Rise, then failure at the day's high"),
        ("2026-12-22", "Emerging trend"), ("2026-12-23", "Fall after the correction"), ("2025-09-24", "Slow grind down"))
PROFILES = ("INTRADAY", "INTRADAY_NATIVE", "INTRADAY_MOVEMENT_EXIT", "LONG_SLOW", "LONG_CROSS", "PORTFOLIO")


def main(argv: list[str]) -> int:
    from acceptance.days import CONDITIONS
    work, out = Path(argv[0]), []
    for day, name in NINE:
        c = next(x for x in CONDITIONS if x["day"] == day and x["name"] == name)
        a, b = (datetime.fromisoformat(f"{day}T{t}:00+00:00") for t in c["window"])
        recent = day >= "2026-12"
        folder = work / "recent" if recent else work
        rows = {}
        for f in sorted((folder / "assess").glob("*.jsonl")):
            for line in f.open():
                r = json.loads(line)
                if a.timestamp() <= r["t"] <= b.timestamp():
                    rows[r["t"]] = r
        turns: dict = {k: [] for k in ("1d", "1h", "5m")}
        for t, r in sorted(rows.items()):
            for k, seen in turns.items():
                x = r.get(k)
                v = None if x is None else (f"{x[0]} {x[1] or ''}".strip() if k == "1h" else x[0])
                if not seen or seen[-1][1] != v:
                    seen.append((datetime.fromtimestamp(t, timezone.utc).strftime("%H:%M"), v))
        did = {}
        for p in PROFILES:
            f = folder / "runs" / f"{p}.recorded.json"
            if not f.exists():
                did[p] = "NOT RUN"
                continue
            got = json.loads(f.read_text())["periods"]["December 2026" if recent else day[:4]]
            inside = lambda t: a <= datetime.fromisoformat(t) <= b                          # noqa: E731
            why = {d: Counter(w.split(":")[0] for e in got["events"] if e["event"] == "refused" and e["direction"] == d
                              and inside(e["t"]) for w in e["reasons"]) for d in ("up", "down")}
            did[p] = {"trades": [{k: t[k] for k in ("direction", "opened", "closed", "entry", "exit", "pips", "why")}
                                 for t in got["trades"] if inside(t["opened"])],
                      "signals": dict(Counter(e["direction"] for e in got["events"] if e["event"] == "signal" and inside(e["t"]))),
                      "refused": {d: dict(x.most_common(5)) for d, x in why.items()}}
        out.append({"day": day, "name": name, "window": c["window"], "direction": c["direction"], "readings": turns, "did": did})
    Path(argv[1]).write_text(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
