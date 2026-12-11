"""The tick log (owner, 11 December 2026: the tick strategies' rolling tick history and restart recovery). Written only
while LSR or Momentum is switched on.

One file per UTC date: <folder>/<PAIR>/<YYYY-MM-DD>.csv, one line per received tick, exactly as the price stream
gave it: the broker's time in milliseconds (UTM), the bid (sell) and the offer (buy), plainly written. Appended in
arrival order, buffered and flushed at least once a second (a crash loses at most the last second). Files older than
log_keep_days are deleted once a day. Nothing else reads or changes it; it is never used by the candle strategies.
"""

from __future__ import annotations

import logging
import time as _time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator

from prices.model import Tick, plain

log = logging.getLogger("autobot.prices.tick_log")
UTC = timezone.utc
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


class TickLog:
    def __init__(self, folder: Path | str, pair: str, keep_days: int, *, flush_every: float = 1.0,
                 clock=_time.monotonic):
        self.folder = Path(folder) / pair
        self.keep_days = keep_days
        self.flush_every = flush_every
        self.clock = clock
        self._f = None
        self._day: date | None = None
        self._flushed = clock()
        self._cleaned: date | None = None

    def append(self, tick: Tick) -> None:
        day = tick.time.astimezone(UTC).date()
        if day != self._day:
            self._open(day)
        ms = (tick.time - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(milliseconds=1)
        self._f.write(f"{ms},{plain(tick.sell)},{plain(tick.buy)}\n")
        if self.clock() - self._flushed >= self.flush_every:
            self.flush()

    def flush(self) -> None:
        if self._f is not None:
            self._f.flush()
        self._flushed = self.clock()

    def close(self) -> None:
        if self._f is not None:
            self._f.close()
            self._f = None

    def _open(self, day: date) -> None:
        self.close()
        self.folder.mkdir(parents=True, exist_ok=True)
        self._f = (self.folder / f"{day.isoformat()}.csv").open("a", buffering=1 << 16)
        self._day = day
        if self._cleaned != day:
            self._cleaned = day
            self._clean(day)

    def _clean(self, today: date) -> None:
        cut = today - timedelta(days=self.keep_days)
        for f in self.folder.glob("*.csv"):
            try:
                if date.fromisoformat(f.stem) < cut:
                    f.unlink()
            except ValueError:
                continue

    def read(self, since: datetime, until: datetime | None = None) -> Iterator[Tick]:
        """The logged ticks from `since` (inclusive) up to `until` (exclusive), in file order. A line that cannot be
        read (the last one after a crash) is skipped."""
        self.flush()
        d = since.astimezone(UTC).date()
        end = (until or datetime.now(UTC)).astimezone(UTC).date()
        lo = (since - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(milliseconds=1)
        hi = None if until is None else (until - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(milliseconds=1)
        while d <= end:
            f = self.folder / f"{d.isoformat()}.csv"
            if f.exists():
                with f.open() as fh:
                    for line in fh:
                        try:
                            ms_s, b, o = line.rstrip("\n").split(",")
                            ms = int(ms_s)
                            tick = Tick(EPOCH + timedelta(milliseconds=ms), buy=Decimal(o), sell=Decimal(b))
                        except (ValueError, ArithmeticError):
                            continue
                        if ms < lo or (hi is not None and ms >= hi):
                            continue
                        yield tick
            d += timedelta(days=1)


def tick_log_for(settings: Any) -> TickLog:
    ts = settings.tick_strategies
    return TickLog(ts.log_folder, settings.market.pair, ts.log_keep_days)
