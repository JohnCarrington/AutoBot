"""The analyser's state at a past moment, for R3's DeMark marker (owner, 16 December 2026: STP projection design
082760d, R3-1; the dependency of C3 on the analyser's published state is owner-approved, as O-1's was).

Read-only: it reads the analyser's own journal (<market_states.folder>/<PAIR>/state_changes.jsonl, written by
analyser/market_state.py) and imports no analyser code, so the analyser and the regime code are untouched (O-2). A
journal line's "time_utc" is the START of the 5-minute candle the change came from; the state is known at that candle's
end. The state at time T is therefore the last change whose candle ended at or before T (the stage 2 C1 definition:
the state after the 5-minute candle that ends at the bar's close).
"""

from __future__ import annotations

import json
from bisect import bisect_right
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

UTC = timezone.utc
FIVE = timedelta(minutes=5)


def _t(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UTC)


class JournalReader:
    """state_at(T) from the journal, re-read when the file changes."""

    def __init__(self, path: Path):
        self.path = path
        self._stamp: tuple | None = None
        self._ends: list[datetime] = []
        self._rows: list[dict] = []

    def _load(self) -> None:
        try:
            st = self.path.stat()
        except OSError:
            self._stamp, self._ends, self._rows = None, [], []
            return
        stamp = (st.st_mtime_ns, st.st_size)
        if stamp == self._stamp:
            return
        rows = []
        for line in self.path.read_text().splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
                rows.append((_t(r["time_utc"]) + FIVE, {"state": r.get("state"), "direction": r.get("direction"),
                                                       "time_utc": r["time_utc"]}))
            except (ValueError, KeyError):
                continue
        rows.sort(key=lambda x: x[0])
        self._ends = [e for e, _ in rows]
        self._rows = [r for _, r in rows]
        self._stamp = stamp

    def state_at(self, t: datetime) -> dict | None:
        self._load()
        k = bisect_right(self._ends, t.astimezone(UTC)) - 1
        return self._rows[k] if k >= 0 else None


_READERS: dict[Path, JournalReader] = {}


def reader_for(settings: Any) -> Callable[[datetime], dict | None]:
    """The live journal reader for this pair (one per path, kept between planner runs)."""
    p = Path(settings.market_states.folder) / settings.market.pair / "state_changes.jsonl"
    if p not in _READERS:
        _READERS[p] = JournalReader(p)
    return _READERS[p].state_at
