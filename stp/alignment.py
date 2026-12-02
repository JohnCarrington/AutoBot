"""STP structural alignment (owner's brief, 1 December 2026). Called once from trading/engine.py _place, for every
strategy, while STP_AUTHORISES_ENTRIES is on (the Stage B operating model), after the Stage B authorisation. Read
only: it never writes STP's file, adds no confirmation and changes no strategy, filter, stop, target or management.

STP identifies the structure; the strategies identify and confirm entries. An otherwise valid idea is refused only
when it would open INTO an unresolved opposing STP zone, where continuing needs a breakout:
  * opposing: a live STP opportunity (WAITING or Watch & Wait, the same statuses Stage B authorises from) in the
    other direction: a SELL zone for a buy, a BUY zone for a sell;
  * into: the entry price has reached the zone by STP's own touch rule (planner/zones.py interacts, the existing
    [rejection] near_level_within_pips), or is past it: for a buy, at or above the SELL zone's bottom less that
    distance; for a sell, at or below the BUY zone's top plus that distance;
  * unresolved: STP's own lifecycle has not ended it. A zone STP has broken (BROKEN, invalidated, completed) is no
    longer live, so continuation after a CONFIRMED structural breakout is allowed; what the tracker has not yet seen
    is caught up with the tracker's own rules (stp/authorise.py _catch_up: destination, hourly zone break, 4-hour
    structure break), so a break confirmed since its last run also counts.
Allowed, unchanged:
  * a trade with structural room: the opposing zone lies ahead and the entry has not reached it;
  * a reversal confirmed at STP structure: an idea Stage B authorised at a live opportunity in its own direction
    (the existing strategy confirmation plus the existing Stage B check) is not refused by an opposing zone;
  * every trade when no live opposing zone is involved.
If STP's file is missing, not current or stale, nothing is refused here (the check is recorded as not made); the
Stage B authorisation keeps failing closed for the strategies it gates, as before.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from planner.measure import ppp
from prices.model import parse_iso, plain

LIVE = ("WAITING", "ACTIVE")


@dataclass
class Alignment:
    allowed: bool
    reasons: list[str] = field(default_factory=list)
    checked: bool = True
    note: str = ""


def _d(x: Any) -> Decimal:
    return Decimal(str(x))


def _not_current(settings: Any, store: Any, state: dict | None, now: datetime, tick: Any) -> str | None:
    """Stage B's own freshness test (stp/authorise.py, condition 2), read only."""
    limit = timedelta(minutes=int(settings.analyser.out_of_date_after_minutes))
    if not state or not isinstance(state.get("opportunities"), list) or not state.get("written_utc"):
        return "its opportunities file is missing or unreadable"
    if now - parse_iso(state["written_utc"]) > limit:
        return "its tracker has not run within the freshness limit"
    if state.get("current") is not True:
        return "its last run is not marked current"
    if tick is not None:
        if now - tick.time > limit:
            return "the live price is stale"
    else:
        from analyser.indicators import last_candles
        last = last_candles(store, "5m", now, 1)
        if not last or now - last[-1].end > limit:
            return "no 5-minute candle within the freshness limit"
    return None


def into_zone(settings: Any, direction: str, price: Decimal, low: Decimal, high: Decimal) -> bool:
    """The entry has reached (STP's touch rule) or passed an opposing zone."""
    near = _d(settings.rejection.near_level_within_pips) * ppp(settings)
    return price >= low - near if direction == "buy" else price <= high + near


def check(settings: Any, store: Any, idea: Any, now: datetime, source: Any, partial: Any = None, tick: Any = None,
          authorised: bool = False) -> Alignment:
    if authorised:
        return Alignment(True, note="STP alignment: a reversal Stage B authorised at a live STP opportunity in its "
                                    "own direction")
    state = source.state_at(now) if source is not None else None
    why = _not_current(settings, store, state, now, tick)
    if why:
        return Alignment(True, checked=False, note=f"STP alignment not checked: STP {why}")
    from stp.authorise import _catch_up                 # the tracker's own rules over its lag (read only)
    want = "SELL" if idea.direction == "buy" else "BUY"
    price = _d(idea.entry_price)
    reasons = []
    for o in state["opportunities"]:
        if o.get("status") not in LIVE or o.get("trade") != want:
            continue
        low, high = _d(o["entry_zone"]["low"]), _d(o["entry_zone"]["high"])
        if not into_zone(settings, idea.direction, price, low, high):
            continue
        if _catch_up(settings, store, state, o, now, partial, tick):
            continue                                    # ended by STP's own rules since its last run
        reasons.append(f"the entry {plain(price)} is into the live STP {want} zone {o['entry_zone']['low']}-"
                       f"{o['entry_zone']['high']} ({o['id']}, {o['status']}) with no confirmed break: continuing "
                       f"needs a breakout")
    if reasons:
        return Alignment(False, reasons)
    return Alignment(True, note="STP alignment: no unresolved opposing STP zone reached")
