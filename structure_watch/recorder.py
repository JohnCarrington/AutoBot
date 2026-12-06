"""The structural classification recorder (owner's approval, 6 December 2026). OBSERVE ONLY: it reads the stored
candles and the analyser's own record, and writes only structure_watch.folder/<PAIR>/. Nothing in trading reads it.

Each run (the price service starts one after every new 5-minute candle while STRUCTURE_OBSERVE is on, in its own
low-priority process):
  1. works the classification out from the trading week's open to now, one finished 5-minute candle at a time, with
     only what was known at each close (structure_watch/classify.py), so a restart reaches the same state;
  2. APPENDS each candle not yet recorded to candles/<UK date>.jsonl and each event (state changes, range
     boundaries, breakout attempts, consolidation beginning or ending) to events.jsonl, both beside the analyser's
     state and direction at that candle (its journal, market_states.folder/<PAIR>/state_changes.jsonl). Lines are
     never rewritten. "provenance": LIVE (written within 15 minutes of the candle's close) or RECONSTRUCTED (filled
     in later, e.g. after a stop);
  3. writes current.json and the daily review, daily/<UK date>.md (structure_watch/review.py), for the UK day of the
     newest candle (and the day before, the first run after midnight).
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from analyser.features import compute
from analyser.indicators import last_candles
from analyser.states import StateMachine
from housekeeping.files import safe_write
from planner.structure import structure, swings
from prices.calendar import MarketHours
from prices.store import CandleStore
from structure_watch.classify import Classifier, Hourly, Swing

UTC, UK = timezone.utc, ZoneInfo("Europe/London")
LIVE_WITHIN = timedelta(minutes=15)


def uk_date(t: datetime) -> str:
    return t.astimezone(UK).strftime("%Y-%m-%d")


class HourlyStructure:
    """The planner's hourly structure, as known at any moment (finished candles and known swings only)."""

    def __init__(self, settings: Any, store: CandleStore, start: datetime, end: datetime):
        self.s = settings
        self.cs = [c for c in store.read_range("1h", start, end) if c.end <= end]
        self.found = swings(settings, self.cs, "1h")
        self._memo: dict = {}

    def at(self, t: datetime) -> Hourly:
        n = sum(1 for c in self.cs if c.end <= t)
        known = [s for s in self.found if s.known_utc <= t and s.index < n]
        key = (n, len(known))
        if key not in self._memo:
            st = structure(self.s, self.cs[:n], "1h", known)
            conv = lambda xs: tuple(Swing(x.kind, x.price, x.candle_utc, x.known_utc) for x in xs)  # noqa: E731
            self._memo[key] = Hourly(st.sequence, conv(st.highs), conv(st.lows), st.why)
        return self._memo[key]


def analyser_journal(settings: Any, week_open: datetime) -> list[tuple[datetime, str, str, str]]:
    """(time, state, direction, reason) of the analyser's recorded changes this week, oldest first."""
    path = Path(settings.market_states.folder) / settings.market.pair / "state_changes.jsonl"
    out = []
    try:
        for line in path.read_text().splitlines():
            try:
                r = json.loads(line)
                t = datetime.fromisoformat(r["time_utc"].replace("Z", "+00:00"))
            except (ValueError, KeyError):
                continue
            if t >= week_open:
                out.append((t, r.get("state", "?"), r.get("direction", "none"), r.get("reason", "")))
    except OSError:
        pass
    return sorted(out, key=lambda x: x[0])


def _plain(x: Any) -> Any:
    if isinstance(x, Decimal):
        return float(x)
    if isinstance(x, datetime):
        return x.strftime("%Y-%m-%dT%H:%M:%SZ")
    return x


def run(settings: Any, now: datetime | None = None, store: CandleStore | None = None) -> dict:
    """One recorder run. Returns a summary (also written to current.json)."""
    now = (now or datetime.now(UTC)).astimezone(UTC)
    s = settings
    store = store or CandleStore(s.candles.folder, s.candles.compress_after_days)
    folder = Path(s.structure_watch.folder) / s.market.pair
    folder.mkdir(parents=True, exist_ok=True)
    week_open = MarketHours(s.market_hours).session(now)[0]
    warm = last_candles(store, "5m", week_open, s.market_states.indicator_warm_up_candles)
    week = [c for c in store.read_range("5m", week_open, now) if c.end <= now]
    if not week:
        return {"candles": 0}
    feats = compute(warm + week, s)[len(warm):]
    sm = StateMachine(s, week_open)                         # only for its consolidation reading (no stepping)
    hourly = HourlyStructure(s, store, week_open - timedelta(weeks=s.levels.turning_levels_lookback_weeks), now)
    journal = analyser_journal(s, week_open)
    cls = Classifier(s)
    current = json.loads((folder / "current.json").read_text()) if (folder / "current.json").exists() else {}
    last_done = current.get("last_candle_utc")
    rows, events = [], []
    j, a_state, a_dir, a_reason, a_since = 0, "consolidation", "none", "start of the trading week", week_open
    for c, f in zip(week, feats):
        while j < len(journal) and journal[j][0] <= c.start:
            a_since, a_state, a_dir, a_reason = journal[j]
            j += 1
        cons, _ = sm.consolidation(f)
        st = cls.step(c.start, c.sell_close, hourly.at(c.end), a_state, a_dir, cons, c.sell_high, c.sell_low)
        stamp = c.start.strftime("%Y-%m-%dT%H:%M:%SZ")
        if last_done is not None and stamp <= last_done:
            continue
        prov = "LIVE" if now - c.end <= LIVE_WITHIN else "RECONSTRUCTED"
        row = {"time_utc": stamp, "uk": c.start.astimezone(UK).strftime("%a %H:%M"), "close": _plain(st.close),
               "state": st.state, "direction": st.direction, "trend": st.trend, "upper": _plain(st.upper),
               "lower": _plain(st.lower), "boundary": _plain(st.boundary), "consolidation": st.consolidation,
               "reason": st.reason, "analyser_state": a_state, "analyser_direction": a_dir,
               "analyser_since_utc": _plain(a_since), "analyser_reason": a_reason, "provenance": prov,
               "recorded_utc": _plain(now)}
        rows.append(row)
        for e in st.events:
            events.append({"time_utc": stamp, "uk": row["uk"], **e, "state": st.state, "direction": st.direction,
                           "analyser_state": a_state, "analyser_direction": a_dir, "provenance": prov,
                           "recorded_utc": _plain(now)})
    # analyser changes this week not yet recorded, as events too (with the structural state at that moment)
    for r in rows:
        if r["analyser_since_utc"] == r["time_utc"]:
            events.append({"time_utc": r["time_utc"], "uk": r["uk"], "kind": "analyser change",
                           "to": f"{r['analyser_state']} ({r['analyser_direction']})", "detail": r["analyser_reason"],
                           "state": r["state"], "direction": r["direction"], "analyser_state": r["analyser_state"],
                           "analyser_direction": r["analyser_direction"], "provenance": r["provenance"],
                           "recorded_utc": r["recorded_utc"]})
    events.sort(key=lambda e: (e["time_utc"], e["kind"] != "analyser change"))
    by_day: dict[str, list[str]] = {}
    for r in rows:
        by_day.setdefault(uk_date(datetime.fromisoformat(r["time_utc"].replace("Z", "+00:00"))), []).append(
            json.dumps(r))
    (folder / "candles").mkdir(exist_ok=True)
    for day, lines in by_day.items():
        with open(folder / "candles" / f"{day}.jsonl", "a") as fh:
            fh.write("\n".join(lines) + "\n")
    if events:
        with open(folder / "events.jsonl", "a") as fh:
            fh.write("\n".join(json.dumps(e) for e in events) + "\n")
    last = week[-1]
    summary = {"pair": s.market.pair, "as_of_utc": _plain(now), "last_candle_utc": last.start.strftime("%Y-%m-%dT%H:%M:%SZ")
               if rows or last_done is None else last_done,
               "state": cls.state, "direction": cls.direction, "trend": cls.trend, "upper": _plain(cls.upper),
               "lower": _plain(cls.lower), "boundary": _plain(cls.boundary), "consolidation": cls.consolidating,
               "reason": cls.reason, "analyser_state": a_state, "analyser_direction": a_dir,
               "note": "OBSERVE ONLY: no part of trading reads this"}
    safe_write(folder / "current.json", json.dumps(summary, indent=1).encode())
    from structure_watch.review import write_review
    days = {uk_date(last.start)} | set(by_day)
    for day in sorted(days):
        write_review(s, day)
    return {**summary, "candles_written": len(rows), "events_written": len(events)}

