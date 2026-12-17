"""EMA_PULLBACK_INTRABAR (owner, 17 December 2026: design 02f8fc9, section 4, "the replay machinery must accommodate the
strategy"): a stored 5-minute candle's ticks from the broker tick log (prices/tick_log.py; data/ticks/<PAIR>/<date>.csv),
for the EMA pullback's replay and its start-up rebuild. Read only.

A candle counts as covered only if the log has ticks from within max_gap_seconds of its start to within max_gap_seconds
of its end, with no gap longer than max_gap_seconds between them (tick_strategies.max_gap_seconds, the tick log's own
rule); otherwise None, and the strategy walks the candle path."""

from __future__ import annotations

import bisect
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

UTC = timezone.utc
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


class TickLogSource:
    def __init__(self, folder: Path | str, pair: str, side: str, max_gap_seconds: float, today: Any = None):
        self.folder = Path(folder) / pair
        self.side = side                                  # "sell" (bid) or "buy" (offer): the chart side
        self.max_gap_ms = int(float(max_gap_seconds) * 1000)
        self.today = today or (lambda: datetime.now(UTC).date())
        self._days: dict[date, tuple[list[int], list[Decimal]]] = {}

    @classmethod
    def for_settings(cls, settings: Any) -> "TickLogSource":
        ts = settings.tick_strategies
        return cls(ts.log_folder, settings.market.pair, settings.chart.price, ts.max_gap_seconds)

    def _day(self, d: date) -> tuple[list[int], list[Decimal]]:
        if d in self._days:
            return self._days[d]
        ms_l: list[int] = []
        px: list[Decimal] = []
        f = self.folder / f"{d.isoformat()}.csv"
        if f.exists():
            with f.open() as fh:
                for line in fh:
                    try:
                        ms_s, b, o = line.rstrip("\n").split(",")
                        ms, p = int(ms_s), Decimal(b if self.side == "sell" else o)
                    except (ValueError, ArithmeticError):
                        continue                          # a line cut by a crash
                    if ms_l and ms < ms_l[-1]:
                        continue                          # never out of order
                    ms_l.append(ms)
                    px.append(p)
        if d < self.today():                              # today's file is still growing: read again next time
            self._days[d] = (ms_l, px)
        return ms_l, px

    def __call__(self, c: Any) -> list[tuple[datetime, Decimal]] | None:
        lo = (c.start - EPOCH) // timedelta(milliseconds=1)
        hi = (c.end - EPOCH) // timedelta(milliseconds=1)
        ms_l, px = self._day(c.start.astimezone(UTC).date())
        i, j = bisect.bisect_left(ms_l, lo), bisect.bisect_left(ms_l, hi)
        if i >= j:
            return None
        pts = [lo] + ms_l[i:j] + [hi]
        if any(b - a > self.max_gap_ms for a, b in zip(pts, pts[1:])):
            return None
        return [(EPOCH + timedelta(milliseconds=ms_l[k]), px[k]) for k in range(i, j)]
