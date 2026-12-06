"""The daily review of the structural classification (OBSERVE ONLY), written from the recorder's own append-only
records to structure_watch.folder/<PAIR>/daily/<UK date>.md:
  1. time in each structural state (and how much of it in consolidation) and in each analyser state, and the two
     side by side;
  2. range boundaries and breakouts: every boundary change, breakout attempt (one close beyond, not confirmed),
     confirmed breakout and false breakout;
  3. the structural transitions, with their reasoning and the analyser's state at that moment;
  4. the analyser's emerging-trend calls made while the structure was ranging (movement between the boundaries);
  5. the analyser's own transitions, with its reasoning and the structural state at that moment.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from housekeeping.files import safe_write


def _load(path: Path) -> list[dict]:
    out = []
    try:
        for line in path.read_text().splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    except OSError:
        pass
    return out


def _day_of(settings: Any, rows: list[dict], events: list[dict], day: str) -> list[dict]:
    times = {r["time_utc"] for r in rows}
    return [e for e in events if e["time_utc"] in times]


def build_review(settings: Any, day: str) -> str:
    folder = Path(settings.structure_watch.folder) / settings.market.pair
    rows = _load(folder / "candles" / f"{day}.jsonl")
    events = _day_of(settings, rows, _load(folder / "events.jsonl"), day)
    pair = settings.market.pair
    out = [f"# Structural classification, {pair}, {day} (UK day)", "",
           "OBSERVE ONLY: recorded beside the Market Analyser; no part of trading reads it. Structure: the planner's "
           "hourly swings, known at each 5-minute close; a boundary is broken by 2 completed 5-minute closes beyond it.",
           ""]
    if not rows:
        return "\n".join(out + ["No candles recorded for this day."]) + "\n"
    live = sum(1 for r in rows if r.get("provenance") == "LIVE")
    out += [f"{len(rows)} five-minute candles ({rows[0]['uk']} to {rows[-1]['uk']} UK); {live} recorded live, "
            f"{len(rows) - live} reconstructed afterwards.", ""]
    n = len(rows)
    st = Counter(r["state"] for r in rows)
    cons = Counter(r["state"] for r in rows if r["consolidation"])
    an = Counter(r["analyser_state"] for r in rows)
    out += ["## 1. Time in each state", "", "| Structural state | Candles | Share | Of which in consolidation |",
            "|---|---|---|---|"]
    out += [f"| {k} | {v} | {100 * v / n:.0f}% | {cons.get(k, 0)} |" for k, v in st.most_common()]
    out += ["", "| Analyser state | Candles | Share |", "|---|---|---|"]
    out += [f"| {k} | {v} | {100 * v / n:.0f}% |" for k, v in an.most_common()]
    cross = defaultdict(Counter)
    for r in rows:
        cross[r["state"]][f"{r['analyser_state']} {r['analyser_direction']}".replace(" none", "")] += 1
    cols = sorted({c for v in cross.values() for c in v})
    out += ["", "Side by side (candles): structural state down the side, analyser state across.", "",
            "| | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    out += [f"| {k} | " + " | ".join(str(cross[k].get(c, "")) for c in cols) + " |" for k in st]
    kinds = ("range boundaries", "breakout attempt failed")
    br = [e for e in events if e["kind"] in kinds or (e["kind"] == "state change" and (
        "breakout" in e.get("detail", "").lower() or "reversal" in e.get("detail", "").lower()))]
    out += ["", "## 2. Range boundaries and breakouts", ""]
    first = rows[0]
    out += [f"Start of day: {first['state']} ({first['direction']}), upper {first['upper']}, lower {first['lower']}.", ""]
    out += [f"- {e['uk']} **{e['kind']}**: {e.get('detail', '')}" for e in br] or ["- none"]
    sc = [e for e in events if e["kind"] == "state change"]
    out += ["", "## 3. Structural transitions", ""]
    out += [f"- {e['uk']} {e['from']} -> **{e['to']}**: {e['detail']} (analyser: {e['analyser_state']} "
            f"{e['analyser_direction']})".replace(" none)", ")") for e in sc] or ["- none"]
    spans, cur = [], None
    for r in rows:
        if r["consolidation"] and cur is None:
            cur = [r, r, Counter()]
        if cur is not None:
            if r["consolidation"]:
                cur[1] = r
                cur[2][f"{r['state']} ({r['direction']})".replace(" (none)", "")] += 1
            else:
                spans.append(cur); cur = None
    if cur is not None:
        spans.append(cur)
    if spans:
        out += ["", "Consolidation spans (a condition within the structure, not a state):", ""]
        out += [f"- {a['uk']} to {b['uk']} ({5 * sum(c.values())} min), within " + ", ".join(c) for a, b, c in spans]
    calls = [e for e in events if e["kind"] == "analyser change" and e["analyser_state"] == "emerging trend"]
    inside = [e for e in calls if e["state"] == "ranging"]
    out += ["", "## 4. Analyser emerging-trend calls made while the structure was ranging", "",
            f"{len(inside)} of the analyser's {len(calls)} emerging-trend calls today came while the structure was "
            "ranging (movement between the boundaries).", ""]
    for e in inside:
        r = next((x for x in rows if x["time_utc"] == e["time_utc"]), None)
        where = f" (range {r['lower']} - {r['upper']}, close {r['close']})" if r else ""
        out.append(f"- {e['uk']} emerging {e['analyser_direction']}{where}: {e['detail'][:160]}")
    ac = [e for e in events if e["kind"] == "analyser change"]
    out += ["", f"## 5. Analyser transitions ({len(ac)})", ""]
    out += [f"- {e['uk']} **{e['to']}** (structure: {e['state']} {e['direction']}): {e['detail'][:200]}"
            .replace(" none)", ")") for e in ac] or ["- none"]
    return "\n".join(out) + "\n"


def write_review(settings: Any, day: str) -> Path:
    path = Path(settings.structure_watch.folder) / settings.market.pair / "daily" / f"{day}.md"
    safe_write(path, build_review(settings, day).encode())
    return path
