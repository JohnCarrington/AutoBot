"""The recovered H1 price-channel break (specification v1.15 Appendix A 5.2; Stage 3/4 research, H1_ATR2.0_2, frozen).

Evidence for the shared assessment, never an order and never a change of the H4 direction. On finished hourly candles:
  * the slow direction reverses after two closes in a row at least the frozen distance back from the most favourable
    close since it was set. The distance is twice the high-low range of the 24 hourly candles before the current one,
    kept between 15 and 400 pips, frozen when the slow direction is set or changes;
  * an early break against it needs a retreat of at least half that distance and two closes in a row beyond the same
    24-candle channel edge, the edge frozen at the first close;
  * two closes in a row back inside the broken edge, or a close at or beyond the old extreme, make it false. The next
    attempt must also close beyond the furthest close of the failed one.
The slow state is independent of the early break. `agree` (the EUR/USD and USD/JPY comparison) is given only to
reproduce the cross-confirmed research series; the live assessment reads the two facts side by side."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

HOURS, MULTIPLE, CONFIRM = 24, Decimal(2), 2
LOWEST_PIPS, HIGHEST_PIPS = Decimal(15), Decimal(400)
HALF = Decimal("0.5")
NAMES = {1: "up", -1: "down", 0: None}


@dataclass(frozen=True)
class ChannelEvent:
    at: datetime
    kind: str                   # slow_confirmed / early_reversal / early_reversal_invalidated
    direction: str              # the direction the event is about


class H1Channel:
    def __init__(self, points_per_pip: Decimal):
        self.ppp = Decimal(points_per_pip)
        self.bars: deque = deque(maxlen=HOURS)
        self.at: datetime | None = None
        self.slow = 0
        self.extreme = self.distance = None
        self._hi = self._lo = None
        self._count = self._pending_side = 0
        self.edge = None                                # the first close's frozen edge, waiting for the second
        self.edge_at = None
        self._clear_probe()
        self.events: list[ChannelEvent] = []

    def _clear_probe(self) -> None:
        self.early = False                              # a confirmed early break against the slow direction holds now
        self.early_at = self.early_edge = self.anchor = self.probe = self.failed = None
        self._back = 0
        self.edge = self.edge_at = None

    def _emit(self, at: datetime, kind: str, side: int) -> None:
        self.events.append(ChannelEvent(at, kind, NAMES[side]))
        del self.events[:-50]

    def _distance(self) -> Decimal | None:
        if len(self.bars) < HOURS:
            return None
        got = (max(b[0] for b in self.bars) - min(b[1] for b in self.bars)) * MULTIPLE
        return min(max(got, LOWEST_PIPS * self.ppp), HIGHEST_PIPS * self.ppp)

    def _slow_step(self, v: Decimal, th: Decimal | None) -> bool:
        """The slow direction on one close; True when it was set or changed."""
        if self.distance is None:
            if th is not None:
                self.distance, self._hi, self._lo = th, v, v
            return False
        if self.slow == 0:
            self._hi, self._lo = max(self._hi, v), min(self._lo, v)
            q = 1 if v - self._lo >= self.distance else -1 if self._hi - v >= self.distance else 0
            if not q:
                self._count = self._pending_side = 0
                return False
            self._count = self._count + 1 if q == self._pending_side else 1
            self._pending_side = q
            if self._count < CONFIRM:
                return False
            self.slow = q
        else:
            self.extreme = max(self.extreme, v) if self.slow == 1 else min(self.extreme, v)
            self._count = self._count + 1 if self.slow * (self.extreme - v) >= self.distance else 0
            if self._count < CONFIRM:
                return False
            self.slow = -self.slow
        self.extreme, self._count = v, 0
        self.distance = th if th is not None else self.distance
        return True

    def close(self, at: datetime, high: Decimal, low: Decimal, close: Decimal, agree: int | None = None) -> None:
        """One finished hourly candle, in time order. `at`: its end."""
        if self.at is not None and at <= self.at:
            raise ValueError("hourly candles must be finished and in time order")
        self.at = at
        v = Decimal(close)
        changed = self._slow_step(v, self._distance())
        if changed:
            self._clear_probe()
            self._emit(at, "slow_confirmed", self.slow)
        elif self.slow:
            self._probe(at, v, agree)
        self.bars.append((Decimal(high), Decimal(low)))

    def _probe(self, at: datetime, v: Decimal, agree: int | None) -> None:
        s = self.slow
        if self.early:
            self.probe = min(self.probe, v) if s == 1 else max(self.probe, v)
            self._back = self._back + 1 if s * (v - self.early_edge) > 0 else 0
            if self._back >= CONFIRM or s * (v - self.anchor) >= 0:
                failed = self.probe
                self._clear_probe()
                self.failed = failed
                self._emit(at, "early_reversal_invalidated", -s)
            return
        material = s * (self.extreme - v) >= self.distance * HALF
        if agree is not None:
            material = material and agree == -s
        if self.failed is not None:
            material = material and -s * (v - self.failed) > 0
        if self.edge is not None:
            if material and -s * (v - self.edge) > 0:
                self.early, self.early_at, self.early_edge = True, at, self.edge
                self.anchor, self.probe, self._back = self.extreme, v, 0
                self._emit(at, "early_reversal", -s)
            self.edge = self.edge_at = None
        elif material and len(self.bars) == HOURS:
            edge = min(b[1] for b in self.bars) if s == 1 else max(b[0] for b in self.bars)
            if -s * (v - edge) > 0:
                self.edge, self.edge_at = edge, at

    @property
    def ready(self) -> bool:
        return self.slow != 0

    @property
    def direction(self) -> str | None:
        """The direction the channel evidence favours now: the early break's while it holds, else the slow one."""
        return NAMES[-self.slow if self.early else self.slow]

    def candidate(self) -> str | None:
        """The early direction while a confirmed two-close break holds; None otherwise."""
        return NAMES[-self.slow] if self.early else None

    def as_dict(self) -> dict:
        t = lambda x: None if x is None else x.isoformat()  # noqa: E731
        d = lambda x: None if x is None else str(x)  # noqa: E731
        return {"at": t(self.at), "slow": NAMES[self.slow], "extreme": d(self.extreme),
                "distance_pips": None if self.distance is None else str(self.distance / self.ppp),
                "candidate": self.candidate(), "candidate_at": t(self.early_at), "edge": d(self.early_edge),
                "first_close_edge": d(self.edge), "first_close_at": t(self.edge_at),
                "failed_probe_extreme": d(self.failed)}
