"""E2.1: the direct strategy's flat-market guard (specification v1.15). For the EMA21 crossing entry only.

FLAT: the last finished 5-minute candle meets the native consolidation test or the native range test
(analyser/states.py, used as pure tests; no state label is kept). A missing input is "not ready", never "not flat".

A CONFIRMED BREAK out of flat: after a candle that met only the consolidation test, one next close strictly beyond its
own outer Bollinger band; after a candle that met the range test, two closes in a row, each beyond its own band on the
same side (the range is frozen at the first; an interrupted pair is discarded). While a break is unused, the first
crossing its way is allowed by it and uses it up, whatever then happens to the order; a crossing the other way is
refused. It ends at the first later close strictly beyond its own 5-minute 100 EMA against it, at a confirmed break
the other way, at a gap in the candles, or at the daily close. A run of closes outside one band is one break."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Callable, Iterable

from analyser.states import StateMachine

UP, DOWN = "up", "down"
NOT_READY, REFUSED, BREAK, ORDINARY, FLAT = "not ready", "refused", "break", "ordinary", "flat"


@dataclass
class Break:
    direction: str
    at: datetime                    # the end of the candle that confirmed it
    came_from: str                  # consolidation / range
    upper: Decimal
    lower: Decimal
    used: str | None = None         # when it was used up, or why it is not known to be unused


@dataclass(frozen=True)
class Gate:
    result: str                     # NOT_READY, REFUSED, BREAK, ORDINARY or FLAT (allowed only as a rotation)
    why: str


class FlatGuard:
    def __init__(self, settings: Any, is_open: Callable[[datetime, datetime], bool] | None = None):
        """`is_open(a, b)`: the market was open at some time from a to b (a gap in the candles matters only then)."""
        self.s = settings
        self.tests = StateMachine(settings, None)
        self.is_open = is_open or (lambda a, b: True)
        self.last: Any = None                           # the last finished candle's Features
        self.broke: Break | None = None
        self.first: tuple[str, Any] | None = None       # a range break's first close: (direction, the range's Features)
        self.outside: str | None = None                 # the side of the run of closes the last break belongs to
        self.session: Any = None
        self.notes: list[tuple[datetime, str]] = []

    # ---- the native tests ---------------------------------------------------------------------------------------

    @staticmethod
    def ready(f: Any) -> bool:
        return f is not None and None not in (f.width, f.mid_slope, f.upper_slope, f.lower_slope, f.avg_body,
                                              f.ema21, f.ema100, f.ema100_move)

    def reads(self, f: Any) -> tuple[bool, bool]:
        return self.tests.consolidation(f)[0], self.tests.ranging(f)[0]

    def flat(self) -> tuple[bool | None, str]:
        """(FLAT now, why); None: an input is missing. While a range break waits for its second close it stays flat."""
        if not self.ready(self.last):
            return None, "the 5-minute indicators are not ready"
        if self.first is not None:
            return True, f"a range break {self.first[0]} has one close outside and waits for its second"
        c, r = self.reads(self.last)
        return (c or r), ("range" if r else "consolidation" if c else "neither consolidation nor range")

    # ---- time ---------------------------------------------------------------------------------------------------

    def _uk(self, t: datetime) -> datetime:
        return t.astimezone(self.s.hours.timezone)

    def _session(self, t: datetime) -> Any:
        """The trading day t belongs to: from the daily close on, the next one."""
        lt = self._uk(t)
        return (lt.date(), lt.time() >= self.s.hours.close_all_trades_at)

    def _in_window(self, t: datetime) -> bool:
        lt = self._uk(t).time()
        return self.s.switches.new_trades_from <= lt < self.s.switches.new_trades_until

    def _drop(self, t: datetime, why: str) -> None:
        if self.broke is not None and self.broke.used is None:
            self.notes.append((t, f"unused {self.broke.direction} break of {self.broke.at.isoformat()} ended: {why}"))
        elif self.first is not None:
            self.notes.append((t, f"range break {self.first[0]} dropped before its second close: {why}"))
        self.broke = self.first = None
        del self.notes[:-50]

    def clock(self, t: datetime) -> None:
        """The daily close, before anything else at the same moment."""
        now = self._session(t)
        if self.session is not None and now != self.session:
            self._drop(t, "the daily close")
        self.session = now

    # ---- candles ------------------------------------------------------------------------------------------------

    def candle(self, f: Any) -> None:
        """A finished 5-minute candle's native Features, in time order."""
        c, prev, t = f.candle, self.last, f.candle.end
        if prev is not None and c.start <= prev.candle.start:
            return
        self.clock(t)
        if prev is not None and c.start > prev.candle.end and self.is_open(prev.candle.end, c.start):
            self.gap(t)
            prev = None
        self.last = f
        if not self.ready(f):
            self._drop(t, "a 5-minute indicator is missing")
            self.outside = None
            return
        side = UP if f.c > f.upper else DOWN if f.c < f.lower else None
        b = self.broke
        if b is not None and b.used is None and (f.c < f.ema100 if b.direction == UP else f.c > f.ema100):
            self._drop(t, "a close back past the 5-minute 100 EMA")
        if side != self.outside:
            self.outside = None
        if self.first is not None:
            d, flat = self.first
            self.first = None
            if side == d:
                self._confirm(d, t, "range", flat)
                return
            self.notes.append((t, f"range break {d} dropped: the next close was not outside the same band"))
        if side is None or self.outside == side or prev is None or not self.ready(prev):
            return
        consolidation, ranging = self.reads(prev)
        if ranging:
            self.first = (side, prev)
        elif consolidation:
            self._confirm(side, t, "consolidation", prev)

    def _confirm(self, d: str, t: datetime, came_from: str, flat: Any) -> None:
        self.outside = d
        if not self._in_window(t):
            self._drop(t, "a new confirmed break outside the entry hours")
            return
        self.broke = Break(d, t, came_from, flat.upper, flat.lower)
        self.notes.append((t, f"break {d} confirmed out of {came_from}"))

    def gap(self, t: datetime) -> None:
        """Prices are missing: a crossing in the gap cannot be known, so no break is kept."""
        self._drop(t, "a gap in the prices")
        self.outside = None

    # ---- a crossing -----------------------------------------------------------------------------------------------

    def cross(self, t: datetime, direction: str) -> Gate:
        """An actual crossing of the last finished candle's EMA21. Uses up a waiting break its way."""
        self.clock(t)
        flat, why = self.flat()
        if flat is None:
            return Gate(NOT_READY, why)
        b = self.broke
        if b is not None and b.used is None:
            if direction != b.direction:
                return Gate(REFUSED, f"the unused {b.direction} break of {b.at:%H:%M} UTC comes first")
            b.used = t.isoformat()
            return Gate(BREAK, f"first crossing back {direction} after the break confirmed at {b.at:%H:%M} UTC out of "
                               f"{b.came_from}")
        return Gate(FLAT, f"flat: {why}") if flat else Gate(ORDINARY, why)

    def restore(self, features: Iterable[Any], prices: Callable[[datetime, datetime], Iterable[tuple[datetime, Decimal]]]
                | None, now: datetime) -> None:
        """After a restart: the finished candles again, then whether the current break was already used, from the stored
        prices since it was confirmed. Without those prices it is not known to be unused, so it allows nothing."""
        seen = {}
        for f in features:
            self.candle(f)
            seen[f.candle.end] = f.ema21
        self.clock(now)
        b = self.broke
        if b is None or b.used is not None:
            return
        got = None if prices is None else list(prices(b.at, now))
        if not got:
            if now > b.at:
                b.used = "not known after a restart: no stored prices since it was confirmed"
            return
        side, line = None, None
        for t, p in got:
            end = t.replace(minute=t.minute - t.minute % 5, second=0, microsecond=0)
            new = seen.get(end, line)
            if new is None:
                continue
            if new != line:                             # the line moved with a finished candle: no crossing by itself
                side = None if line is None else side
                line = new
            at = UP if p > line else DOWN if p < line else side
            if side is not None and at != side and at == b.direction:
                b.used = t.isoformat()
                return
            side = at

    def as_dict(self) -> dict:
        flat, why = self.flat()
        b = self.broke
        return {"flat": flat, "why": why, "waiting_for_second_close": None if self.first is None else self.first[0],
                "break": None if b is None else {"direction": b.direction, "at": b.at.isoformat(), "from": b.came_from,
                                                 "upper": str(b.upper), "lower": str(b.lower), "used": b.used}}


def rotation(direction: str, bid: Decimal, executable: Decimal, ranges: Iterable[dict]) -> tuple[dict | None, str]:
    """The flat exception: a crossing that is part of a confirmed rotation. `ranges`: every range valid now, each
    {name, lower, upper, rejected: bottom/top/None, rejection_close, reached_since}. The latest edge event must be a
    rejection at the edge the move starts from, with price still between the edges, at or inside the close that confirmed
    it, and neither edge reached since. Several valid: the one whose destination is nearest."""
    up = direction == UP
    good, why = [], []
    for r in ranges:
        lo, hi, name = r["lower"], r["upper"], r["name"]
        if r.get("rejected") != ("bottom" if up else "top") or r.get("rejection_close") is None:
            why.append(f"{name}: no confirmed rejection at its {'bottom' if up else 'top'} is its latest edge event")
        elif not lo < bid < hi:
            why.append(f"{name}: the bid {bid} is not between {lo} and {hi}")
        elif (bid < r["rejection_close"]) if up else (bid > r["rejection_close"]):
            why.append(f"{name}: the bid {bid} is back past the rejection close {r['rejection_close']}")
        elif r.get("reached_since"):
            why.append(f"{name}: its {r['reached_since']} was reached since the rejection")
        elif (room := (hi - executable) if up else (executable - lo)) <= 0:
            why.append(f"{name}: no room left to its {'top' if up else 'bottom'}")
        else:
            good.append((room, r))
    if good:
        r = min(good, key=lambda x: x[0])[1]
        return r, f"rotation {direction} in the {r['name']} {r['lower']}-{r['upper']} after its edge rejection"
    return None, "; ".join(why) or "no valid range"
