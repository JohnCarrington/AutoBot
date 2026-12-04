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

STP_PHASE_ADMISSION (owner, 4 December 2026; docs/design/architecture_coherence_20261204 DESIGN.md rev 2 section 2,
DECISION_REGISTER.md D-3, CL-1, CL-2): after the rule above, and only for an idea that rule allows, STP's market
assessment (planner/phase.py, published with the opportunities while STP_TREND_PHASE is on) is read. Two separate
things, in this order:
  1 MARKET PHASE (global, the same for every strategy): a with-trend idea (a sell in a BEARISH trend, a buy in a
    BULLISH one) is refused while the phase is APPROACHING_EXHAUSTION, DESTINATION_REACHED (pending the continuation
    assessment; not exhaustion, CL-1), EXHAUSTED or REVERSED (the old direction);
  2 TRADE ADMISSION (per trade, CL-2): otherwise a with-trend idea is refused when its own room, from its entry to the
    near edge of the room reference (the held destination while pending, else the next destination), is smaller than
    its own stop (strategies/common.py stop_loss_pips, or the distance to its stop price where the strategy sets one).
    The result never changes the phase.
Counter-trend ideas and ideas Stage B authorised are not affected (unchanged). A destination the tracker has not yet
seen reached is caught up with its own touch rule (planner/phase.py caught_up). No assessment (STP_TREND_PHASE off, or
not yet written): nothing refused here, recorded as not checked. Every result carries the assessment it used
(its time, phase, destination and the room) for the decision records.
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
    assessment: dict | None = None      # STP_TREND_PHASE: the market assessment used, for the decision records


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
        al = Alignment(True, note="STP alignment: a reversal Stage B authorised at a live STP opportunity in its "
                                  "own direction")
        if getattr(getattr(settings, "switches", None), "stp_trend_phase", False):   # reporting only (C-7)
            st = source.state_at(now) if source is not None else None
            try:
                al.assessment = phase_admission(settings, store, idea, st, now, report_only=True)[2]
            except Exception:                           # noqa: BLE001  reporting only
                al.assessment = None
        return al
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
        return Alignment(False, reasons, assessment=_assessment_info(settings, store, idea, state, now))
    note = "STP alignment: no unresolved opposing STP zone reached"
    sw = getattr(settings, "switches", None)
    if getattr(sw, "stp_trend_phase", False):
        # reported while STP_TREND_PHASE is on; refusing needs STP_PHASE_ADMISSION too
        try:
            ok, why, info = phase_admission(settings, store, idea, state, now,
                                            report_only=not getattr(sw, "stp_phase_admission", False))
        except Exception as e:                          # noqa: BLE001  review R1: never stops trading; refuses nothing
            ok, why, info = True, [], {"line": f"STP market assessment: not checked ({type(e).__name__})"}
        if not ok:
            return Alignment(False, why, assessment=info)
        if info is not None and info.get("line"):
            note += "; " + info["line"]
        return Alignment(True, note=note, assessment=info)
    return Alignment(True, note=note)


def market_phase_now(settings: Any, store: Any, state: dict | None, now: datetime, tick: Any = None) -> dict | None:
    """For the trading engine's trend day (TREND_DAY_FOLLOWS_PHASE): STP's market assessment as the STP alignment
    check reads it (current STP file, a usable assessment, caught up by the touch rule), or None. Read only."""
    from planner.phase import caught_up, usable
    ma = (state or {}).get("market_assessment")
    if not ma or not usable(settings, ma, now) or _not_current(settings, store, state, now, tick):
        return None
    return caught_up(settings, store, ma, now)[0]


def own_stop_pips(settings: Any, idea: Any) -> Decimal:
    """The idea's own stop distance in pips: to its stop price where the strategy sets one, else its fixed stop."""
    from strategies.common import stop_loss_pips, stop_price
    try:
        sp = stop_price(settings, idea)
    except (KeyError, TypeError):
        sp = None
    if sp is not None:
        return (abs(_d(idea.entry_price) - _d(sp)) / ppp(settings)).quantize(Decimal("0.1"))
    return _d(stop_loss_pips(settings, idea.strategy))


def _assessment_info(settings: Any, store: Any, idea: Any, state: dict | None, now: datetime) -> dict | None:
    if not getattr(getattr(settings, "switches", None), "stp_trend_phase", False):
        return None
    try:
        return phase_admission(settings, store, idea, state, now, report_only=True)[2]
    except Exception:                                   # noqa: BLE001  reporting only
        return None


def phase_admission(settings: Any, store: Any, idea: Any, state: dict | None, now: datetime,
                    report_only: bool = False) -> tuple[bool, list[str], dict | None]:
    """The market phase, then the per-trade room (module text). Returns (allowed, reasons, the assessment used).
    `report_only`: the assessment and room are worked out for the records, nothing is refused."""
    from planner.phase import SUSPENDING, caught_up, usable
    ma = (state or {}).get("market_assessment")
    if not ma or not ma.get("phase"):
        return True, [], {"line": "STP market assessment: none published: not checked"}
    if not usable(settings, ma, now):                   # review R2: a frozen or unknown assessment refuses nothing
        return True, [], {"line": f"STP market assessment of {ma.get('assessment_utc')} is not current: not checked"}
    ma, caught = caught_up(settings, store, ma, now)
    d = ma.get("destination") or {}
    z = d.get("zone") or {}
    ref = ma.get("room_reference")
    info = {"assessment_utc": ma.get("assessment_utc"), "phase": ma["phase"], "trend": ma.get("trend"),
            "destination": f"{z['low']}-{z['high']}" if z else None, "destination_status": d.get("status"),
            "room_reference": ref.get("edge") if ref else None}
    if caught:
        info["caught_up"] = caught
    trend = ma.get("trend")
    if trend is None:
        info["with_trend"] = None
        info["line"] = f"STP phase {ma['phase']} ({ma.get('assessment_utc')}): no trend, nothing checked"
        return True, [], info
    with_trend = (trend == "BEARISH") == (idea.direction == "sell")
    info["with_trend"] = with_trend
    price = _d(idea.entry_price)
    own = own_stop_pips(settings, idea)
    info["own_stop_pips"] = plain(own)
    room = None
    if ref is not None:
        edge = _d(ref["edge"])
        room = ((price - edge) if trend == "BEARISH" else (edge - price)) / ppp(settings)
        room = room.quantize(Decimal("0.1"))
        info["room_pips"] = plain(room)
    if not with_trend:
        info["line"] = f"STP phase {ma['phase']} ({ma.get('assessment_utc')}): counter-trend idea, not affected"
        return True, [], info
    if report_only:
        info["line"] = (f"STP phase {ma['phase']} ({ma.get('assessment_utc')}): reported only"
                        + (f"; room {plain(room)} pips to {ref['edge']}, own stop {plain(own)}" if room is not None else ""))
        return True, [], info
    if ma["phase"] in SUSPENDING:
        if ma["phase"] == "DESTINATION_REACHED":
            why = (f"STP phase DESTINATION_REACHED (destination {info['destination']} reached"
                   + (f" {d['reached_utc']}" if d.get("reached_utc") else "") +
                   "): with-trend entries suspended pending the continuation assessment")
        else:
            why = f"STP phase {ma['phase']}: with-trend entries suspended"
        why += f" (assessment {ma.get('assessment_utc')})"
        info["refused_by"] = "phase"
        return False, [why], info
    if room is not None and room < own:
        why = (f"room to STP destination {ref['edge']} is {plain(room)} pips, less than the {idea.strategy}'s own "
               f"{plain(own)}-pip stop (phase {ma['phase']}, assessment {ma.get('assessment_utc')})")
        info["refused_by"] = "room"
        return False, [why], info
    info["line"] = (f"STP phase {ma['phase']} ({ma.get('assessment_utc')}): with-trend allowed"
                    + (f"; room {plain(room)} pips to {ref['edge']}, own stop {plain(own)}" if room is not None else
                       "; no destination held: no room check"))
    return True, [], info
