"""Each tick strategy's own trading hours on the UK clock (Europe/London: GMT in winter, BST in summer, changed
automatically). Every time has a summer and a winter value, so a strategy can keep the same wall-clock time all year
or move with the season (the owner's LSR close: 18:55 BST, 19:55 GMT).

A UK date is summer when Europe/London is on BST at its local noon (the March change's Sunday is summer, the
October change's Sunday winter: the dates the corrected-clock reproduction used). Times are worked out once per UK
date and kept; the UK date and season of a tick are kept per UTC hour (the clock only changes on the hour).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from strategies.tick import NS

UK = ZoneInfo("Europe/London")
HOUR_NS = 3600 * NS


@dataclass(frozen=True)
class Seasonal:
    summer: time
    winter: time

    def at(self, summer: bool) -> time:
        return self.summer if summer else self.winter


def is_summer(d: date) -> bool:
    return bool(datetime(d.year, d.month, d.day, 12, tzinfo=UK).dst())


def uk_ns(d: date, t: time) -> int:
    """The UTC nanoseconds of UK wall-clock time t on UK date d."""
    return int(datetime(d.year, d.month, d.day, t.hour, t.minute, t.second, tzinfo=UK).timestamp()) * NS


def ns_of(t: datetime) -> int:
    """A datetime (the broker's UTM, whole milliseconds) as integer UTC nanoseconds, exactly."""
    return ((t - datetime(1970, 1, 1, tzinfo=timezone.utc)) // timedelta(microseconds=1)) * 1000


class Clock:
    """The UK date of a tick, kept per UTC hour."""

    def __init__(self) -> None:
        self._hour: dict[int, date] = {}

    def uk_date(self, ts: int) -> date:
        h = ts // HOUR_NS
        d = self._hour.get(h)
        if d is None:
            if len(self._hour) > 200:
                self._hour.clear()
            d = datetime.fromtimestamp(h * 3600, UK).date()
            self._hour[h] = d
        return d


class Windows:
    """A strategy's times (each Seasonal) as UTC nanoseconds for a UK date: windows(d)[name]."""

    def __init__(self, **times: Seasonal):
        self.times = times
        self._days: dict[date, dict[str, int]] = {}

    def __call__(self, d: date) -> dict[str, int]:
        got = self._days.get(d)
        if got is None:
            if len(self._days) > 20:
                self._days.clear()
            summer = is_summer(d)
            got = {k: uk_ns(d, v.at(summer)) for k, v in self.times.items()}
            got["summer"] = summer
            self._days[d] = got
        return got
