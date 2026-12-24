"""The broker's own recorded fortnight, 14 to 23 December 2026, through the same steps as the archive.

    python -m financial.recent DATA OUT assess | triggers | feed FRED_FOLDER | run PROFILE COST

DATA: a private copy of the bot's candles, ticks and news (the acceptance inputs). These days are functional evidence, not a
financial result: they were studied before the rules were written."""
from __future__ import annotations

import gzip
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

UTC = timezone.utc
FIRST, WEEKS = date(2026, 12, 13), 2
PERIOD = (("December 2026", date(2026, 12, 14), date(2026, 12, 24)),)


def tape(folder: Path) -> Any:
    import numpy as np

    from financial import market

    class Recorded(market.Ticks):
        """The tick log's own lines: the broker's time in milliseconds, bid, offer, in points."""

        def __init__(self, days: Any = None, spread: float = 1.0):
            super().__init__({}, spread)
            rows = []
            for f in sorted(folder.iterdir()):
                raw = gzip.decompress(f.read_bytes()) if f.suffix == ".gz" else f.read_bytes()
                for line in raw.decode().splitlines():
                    x = line.split(",")
                    if len(x) > 2 and x[0].isdigit() and x[1] and x[2]:
                        rows.append((int(x[0]), round(float(x[1]) * 10), round(float(x[2]) * 10)))
            a = np.array(rows, np.int64)
            a = a[np.argsort(a[:, 0], kind="stable")]
            self.all = a[:, 0] * 10**6, a[:, 1], a[:, 2]
            if spread != 1.0:
                m, h = (a[:, 1] + a[:, 2]) / 2, (a[:, 2] - a[:, 1]) / 2 * spread
                self.all = self.all[0], np.floor(m - h).astype(np.int64), np.ceil(m + h).astype(np.int64)

        def week(self, start: datetime, end: datetime) -> None:
            i, j = np.searchsorted(self.all[0], [int(start.timestamp()) * 10**9, int(end.timestamp()) * 10**9])
            self.t, self.bid, self.offer = (x[i:j] for x in self.all)
    return Recorded


def main(argv: list[str]) -> int:
    from financial import assess, feed, market, replay, triggers
    data, out, what = Path(argv[0]), Path(argv[1]), argv[2]
    market.STORE = assess.STORE = data / "candles/GBPUSD"
    market.Ticks = tape(data / "ticks/GBPUSD")
    news = out / "calendar.json"
    market.NEWS = news
    for x in ("assess", "triggers", "runs"):
        (out / x).mkdir(parents=True, exist_ok=True)
    if what == "assess":
        return assess.main([str(out / "assess"), str(FIRST), str(WEEKS)])
    if what == "triggers":
        return triggers.main([str(out / "triggers"), str(FIRST), str(WEEKS)])
    if what == "feed":
        feed.START = datetime(2026, 8, 1, tzinfo=UTC)
        return feed.main([str(out / "assess"), str(out / "triggers"), argv[3], str(out / "feed.pickle")])
    replay.PERIODS = PERIOD
    return replay.main([str(out / "feed.pickle"), str(out / "runs"), argv[3], argv[4]])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
