"""The life of a movement (specification v1.15 sections 4.3, 4.4; policy P3): when a direction may not be continued,
and what makes it valid again. One instance, shared by every strategy; a trade's loss is never read here.

A direction is STOPPED by one of these events, each with the movement's furthest price frozen:
  exhaustion         its 5-minute leg made progress, then a failed-extension swing, with the MACD histogram contracting
                     against it. Contraction alone is only slowing momentum and stops nothing;
  range rejection    the hourly range's edge the movement was going to has rejected price (two closes back);
  failed movement    its 5-minute leg's protected swing was broken by the structure's own rule;
  failed premise     a finished candle closed back through the protected swing a trade was managed by, and ended it;
  failed passage     price went past a level by less than 10 pips and a reversing candle closed back through it.
It is VALID AGAIN on the first of:
  * a finished 5-minute close strictly beyond the frozen price, while the 5-minute structure is not broken against it;
  * a new 5-minute leg that way, established after the stop (its own origin and protection);
  * the structure's own restoration: the breached protection reclaimed, or the leg restored;
  * a rejection at the range's other edge after the stop (the rotation's new origin);
  * a confirmed H1 channel break that way after the stop.
The daily close ends the exhaustion and range-rejection stops. It does not make a failed movement valid.
Nothing here is a timer, a count of losses or a distance."""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from datetime import datetime
from decimal import Decimal
from typing import Any

UP, DOWN = "up", "down"
EXHAUSTION, RANGE_REJECTION = "exhaustion", "range rejection"
FAILED_MOVEMENT, FAILED_PASSAGE, FAILED_PREMISE = "failed movement", "failed passage", "failed premise"
ENDS_AT_DAILY_CLOSE = (EXHAUSTION, RANGE_REJECTION)
RESTORED = ("reclaimed", "restored")


@dataclass(frozen=True)
class M5Fact:
    """The shared 5-minute structure at one finished candle."""
    at: datetime
    close: Decimal
    direction: str | None = None        # the leg's
    invalidated: bool = False
    phase: str = "unknown"
    established: datetime | None = None
    origin: Decimal | None = None
    protected: Decimal | None = None
    extreme: Decimal | None = None
    progressed: bool = False            # a new furthest price since the leg was established
    weakening: tuple[str, ...] = ()     # directions whose MACD histogram is contracting
    phase_at: datetime | None = None    # defining event availability, not the repeated label reading


@dataclass(frozen=True)
class Stop:
    direction: str
    kind: str
    at: datetime
    extreme: Decimal | None
    why: str


def beyond(direction: str, a: Decimal, b: Decimal) -> bool:
    return a > b if direction == UP else a < b


class Lifecycle:
    def __init__(self) -> None:
        self.stops: dict[str, Stop] = {}
        self.notes: list[dict] = []
        self.last: M5Fact | None = None
        self._edge = None
        self._channel = None
        self._facts: list[M5Fact] = []          # since the last daily close, for an event dated before the last candle

    def _stop(self, s: Stop) -> None:
        old = self.stops.get(s.direction)
        if old is not None and old.extreme is not None and s.extreme is not None:
            # one stop per direction: the furthest failed price must be passed; a failed movement outranks a pause
            far = s.extreme if beyond(s.direction, s.extreme, old.extreme) else old.extreme
            kind = old.kind if (old.kind not in ENDS_AT_DAILY_CLOSE and s.kind in ENDS_AT_DAILY_CLOSE
                                or old.kind == FAILED_MOVEMENT and s.kind == FAILED_PREMISE) else s.kind
            s = Stop(s.direction, kind, s.at, far, s.why if kind == s.kind else old.why)
        self.stops[s.direction] = s
        self._note(s.at, "stopped", s.direction, f"{s.kind}: {s.why}")

    def _valid(self, at: datetime, direction: str, why: str) -> None:
        if self.stops.pop(direction, None) is not None:
            self._note(at, "valid again", direction, why)

    def _note(self, at: datetime, event: str, direction: str, why: str) -> None:
        self.notes.append({"at": at.isoformat(), "event": event, "direction": direction, "why": why})
        del self.notes[:-100]

    def _renewed_by(self, s: Stop, f: M5Fact) -> str | None:
        if f.at <= s.at:
            return None
        against = f.direction == s.direction and f.invalidated
        if s.extreme is not None and beyond(s.direction, f.close, s.extreme) and not against:
            return f"a 5-minute close {f.close} beyond the failed price {s.extreme}"
        if f.direction == s.direction and not f.invalidated:
            if f.established is not None and f.established > s.at:
                return "a new 5-minute leg with its own origin and protection"
            if f.phase in RESTORED and s.kind != RANGE_REJECTION and f.phase_at is not None and s.at < f.phase_at <= f.at:
                return f"the 5-minute structure {f.phase} its protection"
        return None

    def candle(self, f: M5Fact) -> None:
        """One finished 5-minute candle, in time order."""
        old = self.last
        # Historical rows without provenance can only establish a new event by an
        # observed transition; a repeated phase label never establishes one.
        if f.phase_at is None and old is not None:
            if (f.phase, f.direction, f.established) != (old.phase, old.direction, old.established):
                f = replace(f, phase_at=f.at)
            elif old.phase_at is not None:
                f = replace(f, phase_at=old.phase_at)
        if f.phase_at is not None and f.phase_at > f.at:
            raise ValueError("future movement phase")
        self.last = f
        self._facts.append(f)
        for s in list(self.stops.values()):
            why = self._renewed_by(s, f)
            if why:
                self._valid(f.at, s.direction, why)
        if f.direction is None:
            return
        same = old is not None and old.direction == f.direction and old.established == f.established
        if f.invalidated:
            if not (same and old.invalidated):
                self._stop(Stop(f.direction, FAILED_MOVEMENT, f.at, f.extreme,
                                f"its protected swing {f.protected} was broken"))
        elif (f.phase == "failed_extension_swing"
              and (not (same and old.phase == f.phase) or
                   (f.phase_at is not None and old is not None and old.at < f.phase_at <= f.at))
              and f.progressed and f.direction in f.weakening):
            self._stop(Stop(f.direction, EXHAUSTION, f.at, f.extreme,
                            f"a failed extension after {f.extreme} with momentum contracting"))

    def edge(self, side: str, at: datetime, extreme: Decimal) -> None:
        """The hourly range's latest confirmed rejection (analyser/regime.py). Given again and again: read once."""
        if self._edge == (side, at):
            return
        self._edge = (side, at)
        gone, fresh = (UP, DOWN) if side == "top" else (DOWN, UP)
        s = self.stops.get(fresh)
        if s is not None and at > s.at:
            self._valid(at, fresh, f"a rejection at the range {side}: a new origin")
        s = Stop(gone, RANGE_REJECTION, at, extreme, f"rejected at the range {side}, furthest {extreme}")
        if not any(self._renewed_by(s, f) for f in self._facts):
            self._stop(s)

    def channel(self, direction: str | None, at: datetime | None) -> None:
        if direction is None or self._channel == (direction, at):
            return
        self._channel = (direction, at)
        s = self.stops.get(direction)
        if s is not None and at > s.at:
            self._valid(at, direction, "a confirmed H1 channel break")

    def passage(self, direction: str, at: datetime, level: str, furthest: Decimal) -> None:
        self._stop(Stop(direction, FAILED_PASSAGE, at, furthest, f"failed passage at {level}"))

    def swing_lost(self, direction: str, at: datetime, swing: str) -> None:
        """A finished candle closed back through the protected swing a trade was managed by: what that trade
        was opened on has failed, with the leg's furthest price frozen. (Not the structure's own invalidation: P4 does not
        close another strategy's trade on it.)"""
        f = self.last
        far = f.extreme if f is not None and f.direction == direction else None
        self._stop(Stop(direction, FAILED_PREMISE, at, far, f"the {swing} was closed through"))

    def daily_close(self, at: datetime) -> None:
        for d, s in list(self.stops.items()):
            if s.kind in ENDS_AT_DAILY_CLOSE:
                self._valid(at, d, "the daily close ends an exhaustion stop")
        self._facts = []

    def refusal(self, direction: str) -> str | None:
        s = self.stops.get(direction)
        if s is None:
            return None
        return (f"the {direction} movement is stopped since {s.at:%H:%M} UTC ({s.kind}: {s.why}); no fresh evidence that "
                "it has resumed")

    def as_dict(self) -> dict:
        def plain(s: Stop) -> dict:
            return asdict(s) | {"at": s.at.isoformat(), "extreme": None if s.extreme is None else str(s.extreme)}
        return {"stopped": {d: plain(s) for d, s in self.stops.items()}, "events": self.notes[-10:]}
