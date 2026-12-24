"""EUR/USD and USD/JPY as evidence of broad US dollar direction (specification v1.15 section 7, Appendix A 2-3).

Observation only: neither pair is ever traded, and agreement is neither a signal nor a veto. The recovered comparison:
the sign of the change from the fifth previous to the latest daily observation both pairs have. Six finished, aligned
daily candles of each pair are needed; the current unfinished day is never used. EUR/USD up and USD/JPY down: the
dollar weakens (GBP/USD up); the mirror: down; anything else, or missing data: unresolved."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Iterable

INTERVALS = 5
PAIRS = ("EURUSD", "USDJPY")
UNRESOLVED = "unresolved"


def compare(eurusd: Iterable[Any], usdjpy: Iterable[Any], as_of: datetime, side: str = "sell",
            newest_within: timedelta | None = None) -> dict:
    """`eurusd`, `usdjpy`: daily candles. `newest_within`: the latest shared day must have finished within this of
    `as_of` (the caller's calendar decides it); None: not checked."""
    days = []
    for candles in (eurusd, usdjpy):
        done = {c.end: getattr(c, f"{side}_close") for c in candles if c.end <= as_of}
        days.append(done)
    shared = sorted(set(days[0]) & set(days[1]))[-(INTERVALS + 1):]
    out = {"direction": UNRESOLVED, "observations": len(shared), "as_of": as_of.isoformat(),
           "from": shared[0].isoformat() if shared else None, "to": shared[-1].isoformat() if shared else None}
    if len(shared) < INTERVALS + 1:
        return out | {"why": f"{len(shared)} finished daily observations shared by both pairs; {INTERVALS + 1} needed"}
    if newest_within is not None and as_of - shared[-1] > newest_within:
        return out | {"why": f"the latest shared daily observation is from {shared[-1].isoformat()}: out of date"}
    eur, jpy = (d[shared[-1]] - d[shared[0]] for d in days)
    out |= {"eurusd_change": str(eur), "usdjpy_change": str(jpy)}
    if eur > 0 > jpy:
        return out | {"direction": "up", "why": "EUR/USD up and USD/JPY down: the US dollar weakens"}
    if eur < 0 < jpy:
        return out | {"direction": "down", "why": "EUR/USD down and USD/JPY up: the US dollar strengthens"}
    return out | {"why": "the two pairs do not agree on the US dollar"}


def relation(cross: dict | None, direction: str) -> str:
    d = (cross or {}).get("direction", UNRESOLVED)
    return UNRESOLVED if d not in ("up", "down") else "supports" if d == direction else "contradicts"
