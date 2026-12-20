"""Renders prospective_engine_week.py's output (summary.json, recorded.jsonl, records.json) as week.md: the
anticipate-first sequence as the engine recorded it, per strategy. Research only (a reader of engine records)."""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ORDER = ("breakout", "slow grind", "level reversal", "range trade", "Momentum", "LSR", "EMA pullback", "STP structural")


def news_line(p):
    out = []
    for n in p.get("news") or []:
        if n["kind"] == "forecast":
            out.append(f"forecast {n['release_utc'][5:16]} {n['direction']}")
        else:
            out.append(f"actual {n['event']} {n['actual'] or '-'} vs {n['forecast'] or '-'}: surprise {n['surprise']}, "
                       f"available {n['available_utc'] or '-'} ({n['availability']})"
                       + (f", absent: {n['absent']}" if n.get("absent") else ""))
    return "; ".join(out) or "none in the calendar copy for that UK day"


def sequence(r, recs, closed):
    p = r["prospective"]
    rec = recs.get(p["record"]) or {}
    st = dict(rec.get("structure") or [])
    rp, sp = p.get("record_pma") or {}, (closed.get(r.get("reference")) or {}).get("strategy_pma") or {}
    L = [f"**{r['time']} {r['strategy']} {r['direction']}** (entry {p['entry']}, allowed {r.get('allowed')})", "",
         f"1. Structure: {', '.join(f'{k} {v}' for k, v in st.items() if k in ('dominant_direction', 'condition', 'h4_direction', 'daily_structure')) or '-'}",
         f"2. Anticipated movement: {p['record']} ({p['membership']}) {rec.get('opportunity') or ''}: "
         f"{rec.get('expected_movement') or '-'}; turning locations "
         f"{', '.join(x['price'] + ' ' + x['provenance'] for x in rec.get('turning_locations') or []) or '-'}; "
         f"projection {', '.join(x['price'] + ' ' + x['provenance'] for x in rec.get('projection_candidates') or []) or '-'}",
         f"3. News: {news_line(p)}",
         f"4. Entry {p['entry']}, movement invalidation {p['record_invalidation']}, destination {p['record_destination']}; "
         f"R:R planned {p['rr_planned']}, available {p['rr_available']} ({p['rr_state']}); own stop {p['stop']}, "
         f"target {p['target']}, own R:R {p['reward_to_risk']}; {p.get('stop_vs_invalidation') or ''} "
         f"{p.get('target_vs_destination') or ''}",
         f"5. PMA on the movement: {rp.get('movement_status', rp.get('not_representable', '-'))} "
         f"({(rp.get('defining') or {}).get('kind', '-')})",
         f"6. Execution and management: " + (f"opened {r.get('reference')}, own scenario at the close "
                                             f"{sp.get('movement_status', '-')} ({(sp.get('defining') or {}).get('kind', '-')})"
                                             if r.get("reference") else "no trade from this idea record"), ""]
    return L


def main(out: Path) -> None:
    s = json.loads((out / "summary.json").read_text())
    rows = [json.loads(x) for x in (out / "recorded.jsonl").read_text().splitlines()]
    recs = json.loads((out / "records.json").read_text()) if (out / "records.json").exists() else {}
    c = s.get("comparison", {})
    L = ["# Prospective-movement record on the engine's own journal: week 14-18 December 2026", "",
         "Real engine (trading/engine.py, paper mode) over the stored 5-minute candles from the week's open to "
         f"{s['end']}, every PROSPECTIVE_RECORD_* switch on, against the same week with every switch off. The planner's "
         f"file is replayed from the approved sequential STP Build 2 replay ({s['snapshots']} snapshots), read by the "
         "recorder only. Switch set: tests/stp/harness.py LIVE_SWITCHES_20261124 (the live .env is never read). News: "
         "this worktree's copy of the calendar (fetch times not given: availability is the release-time bound). PMA: "
         "bar-only (a replay of candles), structure events not connected. Momentum and LSR do not run in a replay of "
         "candles (tick strategies): their engine path is shown by the functional tests. No result, P&L or "
         "authorisation is counted.", "",
         f"**Decision identity: {c.get('files', 0)} record files, {c.get('rows', 0)} rows, {c.get('fields', 0)} fields "
         f"compared field by field with the field taken out: {c.get('fields differing', 0)} differ, "
         f"{c.get('rows differing in count', 0)} rows missing on either side "
         f"({'identical' if s['records_identical_but_field'] else 'NOT identical: ' + ', '.join(s['differing'])}).**",
         "", f"Records carrying the field: {s['recorded']}.", "",
         "## Membership of each idea (owner, 20 December 2026, review item 1)", "", "| strategy | reason | ideas |",
         "|---|---|---|"]
    for k, v in sorted(s.get("membership", {}).items()):
        a, b = k.split(" | ")
        L.append(f"| {a} | {b} | {v} |")
    L += ["", "## Forward R:R state at each idea (review item 3)", "", "| strategy | state | ideas |", "|---|---|---|"]
    for k, v in sorted(s.get("rr_state", {}).items()):
        a, b = k.split(" | ")
        L.append(f"| {a} | {b} | {v} |")
    closed = {r["reference"]: r["prospective"] for r in rows if r["kind"] == "closed" and r["prospective"]}
    opened = [r for r in rows if r["kind"] == "opened" and r["prospective"]]
    L += ["", "## The anticipate-first sequence as recorded, per strategy", "",
          "One traded idea per strategy (its open record), preferring one that belongs to a movement; then one idea "
          "that does not belong, with its reason.", ""]
    for stg in ORDER:
        tr = [r for r in opened if r["strategy"] == stg]
        ideas = [r for r in rows if r["kind"] == "idea" and r["strategy"] == stg and r["prospective"]]
        if not tr and not ideas:
            L += [f"### {stg}", "", "No record in this replay.", ""]
            continue
        L += [f"### {stg}", ""]
        pick = next((r for r in tr if r["prospective"]["membership"] == "belongs"), tr[0] if tr else None)
        if pick:
            L += sequence(pick, recs, closed)
        other = next((r for r in ideas if r["prospective"]["membership"] not in ("belongs",)
                      and r["prospective"]["record"] != "no anticipated movement"), None)
        if other:
            L += sequence(other, recs, closed)
    (out / "week.md").write_text("\n".join(L) + "\n")
    print(out / "week.md")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
