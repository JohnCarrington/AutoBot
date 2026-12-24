"""The accepted 4-hour direction (specification v1.15 sections 4.1, 7; policy P2): the frozen C1 Williams recognition
(market_structure/c1.py, unchanged) on finished 4-hour candles. Its campaign is the established direction, protected by
the campaign's origin swing. F1 against it is a warning; only F2 (or C1's own restoration) changes it. The planner's
own 4-hour reading is diagnostic only and is never read here."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Callable, Iterable

from . import c1

NAME = {"UP": "up", "DOWN": "down"}
HOUR, FOUR = timedelta(hours=1), timedelta(hours=4)


class FourHours:
    """One finished UTC four-hour candle (00, 04, 08 ... UTC: C1's own boundaries, not the broker day's)."""

    def __init__(self, end: datetime, side: str, parts: list):
        self.end, self.parts = end, len(parts)
        for k, v in (("open", getattr(parts[0], f"{side}_open")), ("high", max(getattr(p, f"{side}_high") for p in parts)),
                     ("low", min(getattr(p, f"{side}_low") for p in parts)), ("close", getattr(parts[-1], f"{side}_close"))):
            setattr(self, f"{side}_{k}", v)


def four_hours(hourly: Iterable[Any], side: str, open_slots: Callable[[datetime, datetime], Iterable[datetime]],
               as_of: datetime) -> list[FourHours]:
    """The UTC four-hour candles finished by `as_of`, from finished hourly candles. One is used only if it holds every
    hour the market was open in it; `open_slots(start, end)`: the market's own 5-minute slots."""
    got: dict[datetime, list] = {}
    for c in sorted(hourly, key=lambda x: x.start):
        if c.end <= as_of:
            got.setdefault(c.start.replace(hour=c.start.hour // 4 * 4, minute=0), []).append(c)
    out = []
    for start, parts in sorted(got.items()):
        if start + FOUR <= as_of and {p.start for p in parts} == {s.replace(minute=0) for s in open_slots(start, start + FOUR)}:
            out.append(FourHours(start + FOUR, side, parts))
    return out


class H4Direction:
    def __init__(self, side: str = "sell"):
        self.side, self.engine, self.last_end = side, c1.Engine(), None

    def feed(self, candles: Iterable[Any]) -> int:
        """Finished 4-hour candles in time order; ones already seen are skipped. Returns how many were new."""
        n = 0
        for c in candles:
            if self.last_end is not None and c.end <= self.last_end:
                continue
            self.engine.update(c1.Bar(c.end, *(getattr(c, f"{self.side}_{k}") for k in ("open", "high", "low", "close"))))
            self.last_end = c.end
            n += 1
        return n

    @property
    def ready(self) -> bool:
        """C1 has established a first campaign: before that, the direction is missing, not neutral."""
        return self.engine.campaign is not None

    def reading(self) -> dict:
        e = self.engine
        if e.campaign is None:
            return {"direction": None, "ready": False, "as_of": None if self.last_end is None else self.last_end.isoformat(),
                    "why": f"no Williams F2 confirmation yet in {len(e.bars)} finished 4-hour candles"}
        c = e.campaign
        # anchors at the running extreme on the campaign's own side: a break from one of them is a turn against it
        warn = [a for a in e.active[c.side].values() if a.f1 is not None and a.f2 is None
                and a.swing.formation >= c.established]
        run = None if e.running is None else getattr(e.bars[e.running], c.side)
        return {"direction": NAME[c.direction], "ready": True, "as_of": self.last_end.isoformat(),
                "origin": str(c.origin.value), "protected": str(c.origin.value),
                "established": e.bars[c.established].end.isoformat(), "extreme": None if run is None else str(run),
                "warning": None if not warn else {"kind": "F1", "at": e.bars[warn[-1].f1.time].end.isoformat(),
                                                  "from": str(warn[-1].swing.value)},
                "why": f"Williams C1 {NAME[c.direction]} campaign from {c.origin.value}"}
