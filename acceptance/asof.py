"""Point-in-time inputs: the injected clock, the economic calendar as the bot could have held it, a store that shows
finished candles only. Nothing here decides anything about trading."""
from __future__ import annotations

import datetime as _dt
import importlib
import json
import re
from pathlib import Path

UTC = _dt.timezone.utc
CLOCK = {"t": None}
READ = [lambda: None]                                       # told whenever anything asks for the time (reuse.py)


def now():
    READ[0](); return CLOCK["t"]
# modules that ask the machine for the time (the rest are given `now`)
WALL_CLOCK = ("strategies.ema_pullback.ticks", "trading.prospective_recording", "analyser.market_state",
              "analyser.context", "planner.keeper", "prices.tick_log", "trading.engine", "prices.feed")


class _Meta(type):
    def __call__(cls, *a, **k):
        return _dt.datetime(*a, **k)

    def __instancecheck__(cls, x):
        return isinstance(x, _dt.datetime)

    def __getattr__(cls, n):
        return getattr(_dt.datetime, n)


class ReplayDatetime(metaclass=_Meta):
    """datetime, except that now() is the injected clock. It never makes objects of its own type."""
    @staticmethod
    def now(tz=None):
        READ[0](); t = CLOCK["t"]
        return t.astimezone(tz) if tz else t.replace(tzinfo=None)


def inject_clock() -> None:
    for name in WALL_CLOCK:
        m = importlib.import_module(name)
        if getattr(m, "datetime", None) is _dt.datetime:
            m.datetime = ReplayDatetime
    import prices.tick_log as tl
    init = tl.TickLog.__init__

    def with_clock(self, *a, **k):
        k["clock"] = lambda: now().timestamp()
        init(self, *a, **k)
    tl.TickLog.__init__ = with_clock


# ---- news -------------------------------------------------------------------------------------------------------------

LINE = re.compile(r"^(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d) GMT .*Economic calendar fetched: \d+ releases from (\S+) to (\S+);")


def iso(t):
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetches(logs: Path) -> list[tuple]:
    """Production's own successful calendar fetches: [(time, last date covered)]."""
    out = set()
    assumed = logs.parent / "assumed_fetches.json"          # an archive day: no receipt time was recorded (archive.py)
    if assumed.exists():
        return sorted((_dt.datetime.fromisoformat(a), b) for a, b in json.loads(assumed.read_text()))
    for f in logs.glob("prices.log*"):
        for line in f.open(errors="replace"):
            m = LINE.match(line)
            if m:
                out.add((_dt.datetime.fromisoformat(f"{m[1]}T{m[2]}+00:00"), m[4]))
    return sorted(out)


# a frozen copy (the live file is written over at every fetch, so two runs on different days would not read the same)
# The recorded market: candles, ticks, calendar and the calendar's fetch times, laid out as production's own folders.
INPUTS = Path(__import__("os").environ.get("ACCEPTANCE_INPUTS", Path.home() / "research/acceptance_v115/live"))
CALENDAR = Path(__import__("os").environ.get("ACCEPTANCE_CALENDAR", INPUTS / "data/news/calendar.json"))


class News:
    """The calendar at t: the last production fetch at or before t. A release after that fetch has no actual figure, and
    a day that fetch did not cover is absent."""
    def __init__(self, source: Path, logs: Path):
        self.full = json.loads(source.read_text())
        self.f = fetches(logs)

    def fetch_at(self, t):
        got = [x for x in self.f if x[0] <= t]
        return got[-1] if got else None

    def at(self, t) -> dict:
        f = self.fetch_at(t)
        if f is None:
            raise SystemExit(f"no recorded calendar fetch at or before {t}")
        cut, last = iso(f[0]), f[1]
        ev = [dict(e, actual=None) if e["time_utc"] > cut else dict(e) for e in self.full["events"]
              if e["time_utc"][:10] <= last]
        return {"events": ev, "last_fetch_utc": cut, "last_attempt_utc": cut, "last_error": None, "covers": []}


class NewsWriter:
    """Puts the calendar in the sandbox, and again at each production fetch time the clock passes."""
    def __init__(self, news: News, settings):
        self.news, self.s, self.last = news, settings, None

    def tick(self):
        f = self.news.fetch_at(CLOCK["t"])
        if f != self.last:
            from news import finnhub
            finnhub._write(self.s, self.news.at(CLOCK["t"]))
            self.last = f
