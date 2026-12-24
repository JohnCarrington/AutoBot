"""The tick log (owner, 11 December 2026: the tick strategies' rolling tick history and restart recovery; 24 December
2026, specification v1.15 section 8: every quote of every subscribed pair, kept).

One segment per pair and UTC hour: <folder>/<PAIR>/<YYYY-MM-DD>T<HH>.csv, one line per received tick, exactly as the price
stream gave it: the broker's time in milliseconds (UTM), the bid (sell), the offer (buy) and the time it was received, in
milliseconds. Written in arrival order (a repeated quote is written again), buffered and flushed at least once a second (a
crash loses at most the last second).

When an hour is over its segment is SEALED: its SHA-256, size and number of lines go to <folder>/<PAIR>/segments.jsonl, it is
compressed to .csv.gz, read back, checked against that SHA-256, and only then is the uncompressed copy removed. A segment left
open by a stop or a crash is sealed at the next start. A tick that arrives for a sealed hour goes to a further part of that
hour (T<HH>.2.csv). NOTHING IS EVER DELETED: there is no age limit; the disk is watched by the store's free-space check.

Every reader goes through lines(): the segments and the older one-file-a-day logs (<YYYY-MM-DD>.csv) read the same."""

from __future__ import annotations

import gzip
import hashlib
import json
import logging
import os
import re
import time as _time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator

from prices.model import Tick, plain

log = logging.getLogger("autobot.prices.tick_log")
UTC = timezone.utc
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
MS = timedelta(milliseconds=1)
SEGMENT = re.compile(r"^(\d{4}-\d\d-\d\d)T(\d\d)(?:\.(\d+))?\.csv(\.gz)?$")


def files(folder: Path, day: date, first_hour: int = 0, last_hour: int = 23) -> list[Path]:
    """The files that hold `day`'s ticks (one pair's folder), in time order: the older daily file, then the segments."""
    out = []
    old = folder / f"{day.isoformat()}.csv"
    if old.exists():
        out.append(old)
    got: dict[tuple[int, int], Path] = {}
    for f in folder.glob(f"{day.isoformat()}T*.csv*"):
        m = SEGMENT.match(f.name)
        if m and first_hour <= int(m[2]) <= last_hour:
            k = (int(m[2]), int(m[3] or 1))
            if k not in got or m[4] is None:            # both while one is being sealed: the plain one is whole
                got[k] = f
    return out + [got[k] for k in sorted(got)]


def lines(folder: Path, day: date, first_hour: int = 0, last_hour: int = 23) -> Iterator[tuple[int, str, str]]:
    """(time in ms, bid, offer) of each tick logged for `day`, in file order. A line cut by a crash is skipped."""
    for f in files(folder, day, first_hour, last_hour):
        try:
            fh = gzip.open(f, "rt") if f.suffix == ".gz" else f.open()
        except FileNotFoundError:                       # sealed between the listing and the opening
            fh = gzip.open(f.with_name(f.name + ".gz"), "rt")
        with fh:
            for line in fh:
                p = line.rstrip("\n").split(",")
                if len(p) < 3 or not line.endswith("\n"):
                    continue
                try:
                    yield int(p[0]), p[1], p[2]
                except ValueError:
                    continue


class TickLog:
    def __init__(self, folder: Path | str, pair: str, *, flush_every: float = 1.0, clock=_time.monotonic,
                 received=lambda: datetime.now(UTC)):
        self.folder = Path(folder) / pair
        self.flush_every = flush_every
        self.clock, self.received = clock, received
        self.fed = False                                # the price feed writes it (prices/service.py); others only read
        self._f = None
        self._path: Path | None = None
        self._hour: tuple[date, int] | None = None
        self._flushed = clock()

    def append(self, tick: Tick) -> None:
        t = tick.time.astimezone(UTC)
        hour = (t.date(), t.hour)
        if hour != self._hour:
            self._open(hour)
        self._f.write(f"{(tick.time - EPOCH) // MS},{plain(tick.sell)},{plain(tick.buy)},"
                      f"{(self.received() - EPOCH) // MS}\n")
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

    def _open(self, hour: tuple[date, int]) -> None:
        self.close()
        self.folder.mkdir(parents=True, exist_ok=True)
        name, part = f"{hour[0].isoformat()}T{hour[1]:02d}", 1
        while (self.folder / f"{name}{'' if part == 1 else f'.{part}'}.csv.gz").exists():
            part += 1                                   # sealed already: never written to again
        self._path = self.folder / f"{name}{'' if part == 1 else f'.{part}'}.csv"
        cut = self._path.exists() and self._path.stat().st_size and not self._path.read_bytes().endswith(b"\n")
        self._f = self._path.open("a", buffering=1 << 16)
        if cut:
            self._f.write("\n")                         # the line a crash cut stays as it is, and spoils no other
        self._hour = hour
        self.seal()

    def seal(self) -> list[Path]:
        """Every finished segment but the one being written. One that cannot be sealed stays as it is and is tried again
        at the next hour (logged)."""
        done = []
        for f in sorted(self.folder.glob("*T*.csv")):
            if not SEGMENT.match(f.name) or f == self._path:
                continue
            try:
                raw = f.read_bytes()
                sha = hashlib.sha256(raw).hexdigest()
                gz, tmp = f.with_name(f.name + ".gz"), f.with_name(f.name + ".gz.tmp")
                if gz.exists():                         # stopped after the compressed copy was in place
                    if hashlib.sha256(gzip.decompress(gz.read_bytes())).hexdigest() != sha:
                        raise OSError(f"{gz.name} is there and is not the same segment")
                else:
                    with tmp.open("wb") as h:
                        h.write(gzip.compress(raw, 6, mtime=0))
                        h.flush()
                        os.fsync(h.fileno())
                    if hashlib.sha256(gzip.decompress(tmp.read_bytes())).hexdigest() != sha:
                        raise OSError("the compressed copy does not read back the same")
                    tmp.replace(gz)
                with (self.folder / "segments.jsonl").open("a") as h:
                    h.write(json.dumps({"segment": f.name, "sha256": sha, "bytes": len(raw), "ticks": raw.count(b"\n"),
                                        "compressed_bytes": gz.stat().st_size,
                                        "sealed_utc": self.received().strftime("%Y-%m-%dT%H:%M:%SZ")}) + "\n")
                f.unlink()                              # the same bytes, in the checked compressed copy
                done.append(gz)
            except OSError as e:
                log.error("Tick segment %s could not be sealed (%s): kept as it is.", f.name, e)
        return done

    def read(self, since: datetime, until: datetime | None = None) -> Iterator[Tick]:
        """The logged ticks from `since` (inclusive) up to `until` (exclusive), in file order."""
        self.flush()
        since = since.astimezone(UTC)
        end = (until or datetime.now(UTC)).astimezone(UTC)
        lo, hi = (since - EPOCH) // MS, None if until is None else (until - EPOCH) // MS
        d = since.date()
        while d <= end.date():
            for ms, b, o in lines(self.folder, d, since.hour if d == since.date() else 0,
                                  end.hour if d == end.date() else 23):
                if ms < lo or (hi is not None and ms >= hi):
                    continue
                try:
                    tick = Tick(EPOCH + timedelta(milliseconds=ms), buy=Decimal(o), sell=Decimal(b))
                except ArithmeticError:
                    continue
                yield tick
            d += timedelta(days=1)


_FED: dict[Path, TickLog] = {}


def feed_log_for(settings: Any) -> TickLog:
    """The log of one subscribed pair, written by its price feed."""
    t = TickLog(settings.tick_strategies.log_folder, settings.market.pair)
    t.fed = True
    _FED[t.folder] = t
    return t


def tick_log_for(settings: Any) -> TickLog:
    """The same pair's log for a reader: the feed's own in the price service (one writer), else one of its own."""
    return _FED.get(Path(settings.tick_strategies.log_folder) / settings.market.pair) \
        or TickLog(settings.tick_strategies.log_folder, settings.market.pair)
