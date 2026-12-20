"""Renders prospective_engine_week.py's output (summary.json, recorded.jsonl) as week.md. Research only."""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def main(out: Path) -> None:
    s = json.loads((out / "summary.json").read_text())
    rows = [json.loads(x) for x in (out / "recorded.jsonl").read_text().splitlines()]
    L = ["# Prospective-movement record on the engine's own journal: week 14-18 December 2026", "",
         "Real engine (trading/engine.py, paper mode) over the stored 5-minute candles from the week's open to "
         f"{s['end']}, every PROSPECTIVE_RECORD_* switch on, and the same week with every switch off. The planner's "
         f"file is replayed from the approved sequential STP Build 2 replay ({s['snapshots']} snapshots) and given to "
         "the recorder only. Switch set: tests/stp/harness.py LIVE_SWITCHES_20261124 (the live .env is never read). "
         "News: this worktree's copy of the calendar (fetch times not given, so availability is the release-time "
         "bound). PMA: bar-only (a replay of candles), structure events not connected. No result, P&L or "
         "authorisation is counted.", "",
         f"**Every record identical with the switches on and off once the field is taken out: "
         f"{'yes' if s['records_identical_but_field'] else 'NO: ' + ', '.join(s['differing'])}.**", "",
         f"Records carrying the field: {s['recorded']} (ideas and trades of the recorded strategies). "
         f"Attached to a planner record: {s['with_record']}; no anticipated movement: {s['no_anticipated_movement']}.",
         "", "| record kind / strategy | n | with a record | record PMA status (count) | with news entries |",
         "|---|---|---|---|---|"]
    g = defaultdict(list)
    for r in rows:
        g[(r["kind"], r["strategy"])].append(r)
    for (k, st), rs in sorted(g.items()):
        p = [r["prospective"] for r in rs if r["prospective"]]
        wr = sum(1 for x in p if not x["record"].startswith("no "))
        stat = Counter((x.get("record_pma") or {}).get("movement_status") or
                       ("not representable" if (x.get("record_pma") or {}).get("not_representable") else "-")
                       for x in p if not x["record"].startswith("no "))
        news = sum(1 for x in p if x["news"])
        L.append(f"| {k} / {st} | {len(rs)} | {wr} | {', '.join(f'{a} {b}' for a, b in stat.most_common())} | {news} |")
    L += ["", "## Closed trades: the strategy's own scenario read by the PMA at the close", "",
          "| opened | strategy | dir | record | own R:R | record R:R | record PMA at open | own scenario at close |",
          "|---|---|---|---|---|---|---|---|"]
    opened = {r["reference"]: r for r in rows if r["kind"] == "opened"}
    for r in rows:
        if r["kind"] != "closed" or not r["prospective"]:
            continue
        p, o = r["prospective"], (opened.get(r["reference"]) or {}).get("prospective") or {}
        rp, sp = o.get("record_pma") or {}, p.get("strategy_pma") or {}
        d = sp.get("defining") or {}
        L.append(f"| {r['time']} | {r['strategy']} | {r['direction']} | {p['record']} | {p['reward_to_risk']} | "
                 f"{p['record_reward_to_risk']} | {rp.get('movement_status', '-')} | "
                 f"{sp.get('movement_status', '-')} ({d.get('kind', '-')}, {d.get('validation', '-')}) |")
    ex = next((r for r in rows if r["kind"] == "idea" and r["prospective"]
               and not r["prospective"]["record"].startswith("no ")
               and any(n["kind"] == "actual" and n.get("actual") for n in r["prospective"]["news"])), None)
    if ex:
        L += ["", "## One idea record's field, verbatim", "", "```json",
              json.dumps(ex, indent=1, sort_keys=True), "```"]
    (out / "week.md").write_text("\n".join(L) + "\n")
    print(out / "week.md")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
