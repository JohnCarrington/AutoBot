"""STP's projected destination for the current impulse (STP_TREND_PHASE; owner, 4 December 2026;
docs/design/architecture_coherence_20261204: DESIGN.md rev 2 section 2, DECISION_REGISTER.md D-1, D-2 and CL-1).
Read only on the candle store; used by planner/phase.py. Nothing here opens, refuses or closes a trade.

THE CHAIN (D-1, option D), from the planner's own level map and zones (planner/zones.py) with every running "so far"
level left out (today's or a session's high or low still forming: it moves with price, so it is never a destination):
  intermediate destination  the nearest zone, any class, wholly beyond both price and the impulse's extreme in the
                            4-hour direction (below both for a BEARISH market; the mirror for BULLISH): the next
                            place the structure expects price to reach. No claim that the trend ends there;
  next destination          the nearest zone wholly beyond the held destination's far edge (and beyond price and the
                            extreme): the room reference once the destination has been reached, and the destination
                            that replaces it when continuation is confirmed;
  termination candidate     the first zone of the chain (beyond price and the extreme) of at least
                            planner.min_entry_class (D-4: Moderate) with a Major zone beyond it on the other side,
                            for the counter-trend's own destination (the planner's existing requirement). A Major zone
                            lying nearer would itself come first, so the existing "a Major zone in between" test needs
                            nothing more.

HELD PER IMPULSE (D-2, option B). The impulse is the planner's own (planner/assess.py condition(): from the last
confirmed opposite 4-hour swing). Statuses:
  pending      projected when the impulse is confirmed: the 4-hour CONTINUATION recipe with a new extreme;
  reached      a finished 5-minute candle reaches it by STP's existing touch rule (planner/zones.py interacts, the
               [rejection] near_level_within_pips one-sided touch, coming down into it for a BEARISH market);
  replaced     continuation confirmed after it was reached (CL-1): a finished hourly close at least
               planner.break_beyond_pips beyond its far edge (the existing zone-break rule, D-20) and, at a re-plan
               since that close, the 1-hour CONTINUATION recipe. The next destination, as the chain gives it at that
               re-plan, becomes the destination (pending);
  invalidated  the impulse ended: a different impulse start (a new confirmed opposite 4-hour swing), the 4-hour
               direction no longer the same BEARISH or BULLISH, or REVERSAL_RISK.
A new "so far" low or high never moves a held destination; it is fixed when projected.

Prices are the sell price, as everywhere in the planner. No new numerical setting: the touch distance, zone-break
distance, zone classes and minimum class are the existing ones."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Sequence

from planner.measure import Snapshot, cl, ppp, side_of
from planner.zones import CLASS_RANK, MAJOR, MapLevel, Zone, interacts, label, level_map, zones
from prices.model import plain, uk_short

PENDING, REACHED, REPLACED, INVALIDATED = "pending", "reached", "replaced", "invalidated"
BEARISH, BULLISH = "BEARISH", "BULLISH"


def _iso(t: datetime | None) -> str | None:
    return None if t is None else t.strftime("%Y-%m-%dT%H:%M:%SZ")


def so_far(lv: MapLevel) -> bool:
    """A running level (today's or a session's high or low still forming): it moves with price."""
    return "(so far)" in lv.name


def map_zones(settings: Any, snap: Snapshot, existing: Any, h4_found: Sequence, d1_found: Sequence) -> list[Zone]:
    """The planner's own zones (planner/zones.py level_map and zones, unchanged) with the running "so far" levels
    left out."""
    if snap.price is None or snap.adr is None:
        return []
    levels = [lv for lv in level_map(settings, snap, existing, h4_found, d1_found) if not so_far(lv)]
    return zones(settings, levels, snap.adr, snap.h1.candles, snap.price)


def zone_dict(z: Zone | None, bear: bool) -> dict | None:
    if z is None:
        return None
    return {"low": plain(z.low), "high": plain(z.high), "class": z.klass,
            "edge": plain(z.high if bear else z.low),            # the near edge, seen from price
            "far_edge": plain(z.low if bear else z.high),
            "levels": [label(m) for m in z.members], "fixed": [m.name for m in z.members if m.fixed]}


def _beyond(zs: Sequence[Zone], limit: Decimal, bear: bool) -> list[Zone]:
    """Zones wholly beyond `limit` in the trend's direction, nearest first."""
    out = [z for z in zs if (z.high < limit if bear else z.low > limit)]
    return sorted(out, key=lambda z: -z.high if bear else z.low)


def _limit(bear: bool, *prices: Decimal | None) -> Decimal:
    have = [p for p in prices if p is not None]
    return min(have) if bear else max(have)


def chain(settings: Any, zs: Sequence[Zone], price: Decimal, extreme: Decimal | None, bear: bool,
          held_zone: dict | None = None) -> dict:
    """The chain at one moment (module text): intermediate, next (beyond the held zone, or beyond the intermediate
    when nothing is held) and the termination candidate. Zone dictionaries, or None."""
    ahead = _beyond(zs, _limit(bear, price, extreme), bear)
    inter = ahead[0] if ahead else None
    if held_zone is not None:
        far = Decimal(held_zone["far_edge"])
        nxt_list = _beyond(zs, _limit(bear, price, extreme, far), bear)
    else:
        nxt_list = ahead[1:]
    nxt = nxt_list[0] if nxt_list else None
    min_rank = CLASS_RANK[settings.planner.min_entry_class]
    term = None
    for z in ahead:
        if CLASS_RANK[z.klass] < min_rank:
            continue
        other = [o for o in zs if o.klass == MAJOR and (o.low > z.high if bear else o.high < z.low)]
        if other:
            term = z
            break
    return {"intermediate": zone_dict(inter, bear), "next": zone_dict(nxt, bear),
            "termination_candidate": zone_dict(term, bear)}


def touch(settings: Any, held: dict | None, c: Any) -> dict | None:
    """A finished 5-minute candle: a pending destination reached by STP's touch rule is marked reached."""
    if not held or held.get("status") != PENDING:
        return held
    bear = held["direction"] == BEARISH
    z = held["zone"]
    from planner.measure import hi, lo
    low, high = Decimal(z["low"]), Decimal(z["high"])
    ext = lo(c, side_of(settings)) if bear else hi(c, side_of(settings))
    if interacts(settings, c, low, high, from_below=not bear):
        how = (f"the {uk_short(c.start)} 5-minute candle reached {plain(ext)}, within "
               f"{settings.rejection.near_level_within_pips} pips of {z['low']}-{z['high']}")
    elif (hi(c, side_of(settings)) < low) if bear else (lo(c, side_of(settings)) > high):
        # review R3: a gap took the whole candle past it (reached or passed, as the STP alignment's "into" test)
        how = f"the {uk_short(c.start)} 5-minute candle was wholly beyond {z['low']}-{z['high']} (a gap past it)"
    else:
        return held
    return dict(held, status=REACHED, reached_utc=_iso(c.end), reached_candle_utc=_iso(c.start), reached_how=how)


def zone_broken(settings: Any, held: dict | None, c: Any) -> dict | None:
    """A finished hourly candle after the destination was reached: a close at least planner.break_beyond_pips beyond
    its far edge (the existing zone-break rule, D-20) is recorded as the confirmed break."""
    if not held or held.get("status") != REACHED:
        return held
    if held.get("reached_utc") and _iso(c.end) < held["reached_utc"]:
        return held
    bear = held["direction"] == BEARISH
    beyond = Decimal(settings.planner.break_beyond_pips) * ppp(settings)
    far = Decimal(held["zone"]["far_edge"])
    close = cl(c, side_of(settings))
    if held.get("broken_utc"):
        # review: a later hourly close back inside the far edge withdraws the break (the D-20 reclaim)
        if (close > far) if bear else (close < far):
            held = {k: v for k, v in held.items() if k not in ("broken_utc", "broken_how")}
        return held
    if (close <= far - beyond) if bear else (close >= far + beyond):
        held = dict(held, broken_utc=_iso(c.end),
                    broken_how=f"the {uk_short(c.start)} hourly candle closed at {plain(close)}, "
                               f"{settings.planner.break_beyond_pips} pips or more beyond {held['zone']['far_edge']}")
    return held


def update(settings: Any, held: dict | None, *, now: datetime, direction: str, condition: str, facts: dict,
           continuation_1h: bool, zs: Sequence[Zone], price: Decimal | None) -> tuple[dict | None, list[dict]]:
    """The hourly re-plan's step for the held destination (module text). Returns the held destination (or None)
    and the events: invalidated, replaced, projected. `direction` is the 4-hour direction (planner/assess.py
    direction()), `condition` and `facts` the planner's 4-hour condition() result, `continuation_1h` the
    1-hour CONTINUATION recipe (planner/phase.py)."""
    events: list[dict] = []
    impulse = facts.get("impulse_start")
    extreme = Decimal(facts["impulse_extreme"]) if facts.get("impulse_extreme") else None
    if held is not None:
        why = None
        if direction != held["direction"]:
            why = f"the 4-hour direction is now {direction}"
        elif condition == "REVERSAL_RISK":
            why = "the 4-hour condition is REVERSAL_RISK"
        elif impulse is not None and impulse != held["impulse"]:
            why = f"a new impulse began (from the {impulse})"
        if why:
            events.append({"event": INVALIDATED, "time_utc": _iso(now), "zone": held["zone"], "why": why})
            held = None
    if direction not in (BEARISH, BULLISH) or price is None:
        return held, events
    bear = direction == BEARISH
    if held is not None:
        c = chain(settings, zs, price, extreme, bear, held_zone=held["zone"])
        if held["status"] == REACHED and held.get("broken_utc") and continuation_1h:
            if c["next"] is not None:
                events.append({"event": REPLACED, "time_utc": _iso(now), "zone": held["zone"], "by": c["next"],
                               "why": f"continuation confirmed: {held['broken_how']}, and the 1-hour CONTINUATION recipe"})
                held = {"direction": direction, "impulse": held["impulse"], "zone": c["next"], "status": PENDING,
                        "projected_utc": _iso(now), "basis": f"replaced {held['zone']['low']}-{held['zone']['high']} "
                        "on confirmed continuation"}
                c = chain(settings, zs, price, extreme, bear, held_zone=held["zone"])
        held = dict(held, next=c["next"], termination_candidate=c["termination_candidate"])
        return held, events
    if condition == "CONTINUATION" and facts.get("new_extreme") and impulse is not None:
        c = chain(settings, zs, price, extreme, bear)
        if c["intermediate"] is not None:
            held = {"direction": direction, "impulse": impulse, "zone": c["intermediate"], "status": PENDING,
                    "projected_utc": _iso(now), "basis": "projected: the 4-hour CONTINUATION recipe with a new extreme"}
            c = chain(settings, zs, price, extreme, bear, held_zone=held["zone"])
            held = dict(held, next=c["next"], termination_candidate=c["termination_candidate"])
            events.append({"event": "projected", "time_utc": _iso(now), "zone": held["zone"]})
    return held, events


def room_reference(held: dict | None) -> dict | None:
    """The zone a with-trend idea's room is measured to (DESIGN section 2): the destination while pending, else the
    next destination. None: no destination held."""
    if not held:
        return None
    return held["zone"] if held.get("status") == PENDING else held.get("next")
