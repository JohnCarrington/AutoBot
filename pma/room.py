"""Fix B, COUNTER_TREND_ROOM_CHECK (specification v1.15 section 5.5.2): a trade against the Daily or the 4-hour direction
needs hourly room of at least 1.5 times its own first stop. One check, at the order, for every strategy.

The room is from the executable price to the nearest of the hourly Bollinger band ahead, the next hourly structural
level and the next hourly swing. Not known: refused, and recorded as UNKNOWN. A take profit is never room. A trade
against neither direction is not touched."""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Iterable

MULTIPLE = Decimal("1.5")
UNKNOWN = "UNKNOWN"


def opposed(direction: str, daily: str | None, h4: str | None) -> list[str]:
    want = {"buy": "up", "sell": "down"}[direction]
    return [n for n, d in (("Daily", daily), ("H4", h4)) if d in ("up", "down") and d != want]


def nearest(direction: str, entry: Decimal, band: Any, levels: Iterable[tuple[str, Decimal]]) -> dict:
    """The room in price units. The band already reached or passed is no room; without a band it is not known."""
    if band is None:
        return {"room": None, "boundary": None, "why": "the hourly Bollinger band is not known"}
    sign = 1 if direction == "buy" else -1
    edge = band.upper if direction == "buy" else band.lower
    ahead = [(sign * (edge - entry), f"hourly Bollinger {'upper' if direction == 'buy' else 'lower'} {edge:.1f}")]
    ahead += [(sign * (p - entry), n) for n, p in levels if sign * (p - entry) > 0]
    room, name = min(ahead, key=lambda x: x[0])
    return {"room": max(room, Decimal(0)), "boundary": name, "why": None}


def check(direction: str, entry: Decimal, stop_distance: Decimal, daily: dict, h4: dict, room: dict,
          points_per_pip: Decimal) -> dict:
    """`daily`, `h4`: {direction, as_of}. The full record; "refused" is the reason, or None."""
    pip = Decimal(points_per_pip)
    against = opposed(direction, daily.get("direction"), h4.get("direction"))
    out = {"daily": daily, "h4": h4, "counter_trend": bool(against), "against": against, "entry": str(entry),
           "stop_pips": str(stop_distance / pip), "boundary": room["boundary"],
           "room_pips": UNKNOWN if room["room"] is None else str(room["room"] / pip), "refused": None}
    if not against:
        return out | {"result": "not counter-trend"}
    who = " and ".join(against)
    if room["room"] is None:
        return out | {"result": UNKNOWN, "refused": f"counter-trend against {who}: hourly room UNKNOWN ({room['why']})"}
    if room["room"] < MULTIPLE * stop_distance:
        return out | {"result": "not enough room", "refused":
                      f"counter-trend against {who}: {room['room'] / pip:.1f} pips of hourly room to {room['boundary']}, "
                      f"{MULTIPLE * stop_distance / pip:.1f} needed (1.5 x its {stop_distance / pip:.1f}-pip stop)"}
    return out | {"result": "enough room"}
