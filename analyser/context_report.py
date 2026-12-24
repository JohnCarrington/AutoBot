"""The Market Context from the command line, and its daily review (owner's approval, 8 December 2026: Phase 1, P1-6).
Never contacts the broker. `show` and `timeline` write nothing; `review` writes the day's review file only.

    .venv/bin/python -m analyser.context_report show     [--pair GBPUSD] [--at 2026-12-07T09:25:00Z]
    .venv/bin/python -m analyser.context_report timeline FROM TO [--pair GBPUSD] [--markdown FILE]
         every change of every layer between two UTC times, worked out from the stored candles one 5-minute candle at
         a time exactly as the live engine does, beside the analyser's recorded state (its journal)
    .venv/bin/python -m analyser.context_report review   [--pair GBPUSD] [--date 2026-12-07]
         the day's review from the live change journal (market_context.folder/<PAIR>/context_changes.jsonl), written
         to daily/<UK date>.md

The daily review (P1-6) shows the layers side by side: the 4-hour direction and condition, the hourly state and its
boundaries, the nearest barriers, and the 5-minute state, with every change and its reason.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from analyser.context import FIVE, ContextEngine, context_at, uk_day
from prices.model import UK

UTC = timezone.utc


def _t(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UTC)


def analyser_states(settings: Any) -> list[tuple[datetime, str, str, str | None]]:
    """(time, state, direction, trend type) of the analyser's recorded changes, oldest first."""
    p = Path(settings.market_states.folder) / settings.market.pair / "state_changes.jsonl"
    out = []
    if p.exists():
        for line in p.read_text().splitlines():
            try:
                r = json.loads(line)
                out.append((_t(r["time_utc"]), r["state"], r["direction"], r.get("trend_type")))
            except (ValueError, KeyError):
                continue
    return sorted(out, key=lambda x: x[0])


class _M5:
    def __init__(self, row):
        self.since, self.state, self.direction, self.trend_type = row


def timeline(settings: Any, store: Any, start: datetime, end: datetime) -> list[dict]:
    """Every layer change between start and end (UTC), as the live engine makes them."""
    journal = analyser_states(settings)
    eng = ContextEngine(settings, store)
    rows, last, j, m5 = [], None, 0, None
    t = start
    while t <= end:
        while j < len(journal) and journal[j][0] + FIVE <= t:
            m5 = _M5(journal[j])
            j += 1
        before = eng.done_until
        c = eng.advance(t, m5)
        events = eng.take_hourly_events()
        if eng.done_until != before:
            for when, e in events:
                if when >= start:
                    rows.append({"time_utc": when, "layer": e.get("layer", "hourly"), "kind": e["kind"],
                                 "detail": e.get("detail", ""), "to": e.get("to", "")})
            keys = c.keys()
            if last is not None:
                for layer in ("daily", "4-hour", "barriers", "5-minute"):
                    if keys[layer] != last[layer]:
                        rows.append({"time_utc": c.candle_utc, "layer": layer, "kind": "layer change",
                                     "detail": c.describe(layer), "to": ""})
            last = keys
        t += FIVE
    return rows


def markdown(settings: Any, rows: list[dict], start: datetime, end: datetime, title: str) -> str:
    out = [f"# {title}", "",
           f"{settings.market.pair}, {start:%a %d %b %H:%M} to {end:%a %d %b %H:%M} UTC. Market Context (analyser/context.py): "
           "worked out from finished candles only, as the live engine does.", ""]
    for layer in ("4-hour", "daily", "hourly", "journey", "4-hour journey", "regime", "barriers", "5-minute"):
        mine = [r for r in rows if r["layer"] == layer]
        if layer == "4-hour journey" and not mine:
            continue                                     # REGIME_EXHAUSTION (Phase 6) only: off, the review as before
        out += [f"## {layer} ({len(mine)} change{'s' if len(mine) != 1 else ''})", ""]
        if not mine:
            out += ["No change.", ""]
            continue
        out += ["| Time (UTC) | Change |", "|---|---|"]
        for r in mine:
            what = f"{r['kind']}: {r['to']} — {r['detail']}" if r["to"] else f"{r['kind']}: {r['detail']}"
            out.append(f"| {r['time_utc']:%a %H:%M} | {what.replace('|', '/')} |")
        out.append("")
    return "\n".join(out) + "\n"


def write_review(settings: Any, day: str) -> Path | None:
    """The day's review from the live change journal, to daily/<day>.md."""
    folder = Path(settings.market_context.folder) / settings.market.pair
    p = folder / "context_changes.jsonl"
    if not p.exists():
        return None
    rows = []
    for line in p.read_text().splitlines():
        try:
            r = json.loads(line)
            t = _t(r["time_utc"])
        except (ValueError, KeyError):
            continue
        if uk_day(t) == day:
            rows.append({"time_utc": t, "layer": r.get("layer", "?"), "kind": r.get("kind", ""),
                         "detail": r.get("detail", ""), "to": r.get("to", "")})
    if not rows:
        return None
    (folder / "daily").mkdir(parents=True, exist_ok=True)
    out = folder / "daily" / f"{day}.md"
    start = min(r["time_utc"] for r in rows)
    end = max(r["time_utc"] for r in rows)
    out.write_text(markdown(settings, rows, start, end, f"Market Context review, {day} (UK)"))
    return out


def main(argv: list[str] | None = None) -> int:
    from config.settings_loader import load_settings
    from prices.store import CandleStore
    ap = argparse.ArgumentParser(prog="python -m analyser.context_report")
    ap.add_argument("command", choices=("show", "timeline", "review"))
    ap.add_argument("times", nargs="*")
    ap.add_argument("--pair", default="GBPUSD")
    ap.add_argument("--at")
    ap.add_argument("--date")
    ap.add_argument("--markdown")
    a = ap.parse_args(argv)
    from config.env_file import env_path
    s = load_settings(switches_from=env_path()).for_pair(a.pair)
    store = CandleStore(s.candles.folder, s.candles.compress_after_days)
    if a.command == "show":
        at = _t(a.at) if a.at else datetime.now(UTC)
        c = context_at(s, store, at)
        print(json.dumps(c.as_dict(), indent=1))
        return 0
    if a.command == "timeline":
        if len(a.times) != 2:
            ap.error("timeline needs FROM and TO (UTC)")
        start, end = _t(a.times[0]), _t(a.times[1])
        rows = timeline(s, store, start, end)
        if a.markdown:
            Path(a.markdown).write_text(markdown(s, rows, start, end, "Market Context timeline"))
        for r in rows:
            print(f"{r['time_utc']:%a %d %H:%M}  {r['layer']:9} {r['kind']}: {r['to']} {r['detail']}")
        return 0
    day = a.date or datetime.now(UK).strftime("%Y-%m-%d")
    p = write_review(s, day)
    print(p or "no changes recorded that day")
    return 0


if __name__ == "__main__":
    sys.exit(main())
