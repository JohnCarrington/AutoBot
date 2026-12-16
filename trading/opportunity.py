"""O-1, the opportunity recorded on ideas and trades (OPPORTUNITY_RECORDING; owner, 15 December 2026: "O-1 approved as
recording only"; master roadmap section 10.1). Off if left out: nothing here is read or written and every record is
exactly as before (the field is absent, not null).

With the switch on, every `idea` decision record (the candle engine's finished-candle and live ideas, the tick
strategies LSR and Momentum, STP zone entry) and the trade record at open carry one more field, FIELD, holding what was
already published at that moment, copied, never worked out again:

  * `regime`: the Market Context's regime (name, direction, the range boundaries in RANGING, the relation to the 4-hour
    journey), read at the finished candle's end with the D-MI-1 lookup (floor to the 5-minute mark; the published
    context is kept by the exact candle start: analyser.context.published_before);
  * `journey`: the Market Context's journey (direction, status, origin, destination zones, remaining travel in pips,
    the arrival and rejection flags);
  * `stp`: every recommendation in the planner's published file now (planner.folder/<PAIR>/current.json
    `opportunities`): id, direction, status, entry zone, destinations, invalidation.

The analyser's 5-minute state is already recorded as `state`: not repeated.

Recording only (rules 1, 2, 4): nothing in admission, execution, management or safety reads the field. It has its own
readers: its own context lookup (live: the published dictionary, read only; a replay: its own context engine, so the
admission's cached engine is never moved) and its own planner file reader (live: a FileSource of its own, so the
strategies' and STP zone entry's caches are untouched; a replay: the replay's snapshot source, read only, or nothing).
A value that cannot be read is null; an exception while building the field is caught, recorded as null and warned
about once; it never delays or blocks an idea or an order."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from prices.calendar import floor_5m

log = logging.getLogger("autobot.trading.opportunity")
UTC = timezone.utc

# The record field. The approved specification names it "opportunity"; that key is already taken in the STP zone entry
# idea and order records (the recommendation's ID), so this one is "opportunity_context" on every record alike.
FIELD = "opportunity_context"


def switched_on(settings: Any) -> bool:
    return bool(getattr(getattr(settings, "switches", None), "opportunity_recording", False))


def fields(engine: Any, t: datetime) -> dict:
    """The extra keyword arguments for a record at `t`: {} while the switch is off (the record exactly as before), else
    {FIELD: the opportunity or None}. Never raises."""
    rec = getattr(engine, "opportunity", None)
    if rec is None:
        return {}
    try:
        return rec.fields(t)
    except Exception:                                   # noqa: BLE001 - recording only: never stop an idea or order
        return {}


def _iso(t: datetime | None) -> str | None:
    if t is None:
        return None
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _s(x: Any) -> Any:
    """A price or number as the records write it (a Decimal as a string), None kept."""
    if x is None:
        return None
    if isinstance(x, Decimal):
        return str(x)
    if isinstance(x, datetime):
        return _iso(x)
    return x


def _zone(z: Any) -> dict | None:
    if z is None:
        return None
    return {"low": _s(z.low), "high": _s(z.high), "class": z.klass, "reference": getattr(z, "reference", "") or ""}


def regime_of(ctx: Any) -> dict | None:
    r = getattr(ctx, "regime", None) if ctx is not None else None
    if r is None:
        return None
    ranging = r.regime == "RANGING"
    return {"regime": r.regime, "direction": r.direction, "since_utc": _iso(r.since_utc),
            "range_low": _s(r.range_low) if ranging else None, "range_high": _s(r.range_high) if ranging else None,
            "relation_to_h4_journey": r.relation_to_h4, "h4_condition": r.h4_condition}


def journey_of(ctx: Any) -> dict | None:
    j = getattr(ctx, "journey", None) if ctx is not None else None
    if j is None:
        return None
    return {"direction": j.direction, "status": j.status, "live": j.live,
            "origin": _s(j.origin), "origin_utc": _iso(j.origin_utc), "extreme": _s(j.extreme),
            "travelled_pips": _s(j.travelled_pips),
            "destination": _zone(j.destination), "intermediate": _zone(j.intermediate), "extended": _zone(j.extended),
            "remaining_near_pips": _s(j.remaining_near_pips), "remaining_far_pips": _s(j.remaining_far_pips),
            "remaining_limit_pips": _s(j.remaining_limit_pips), "structural_limit": _s(j.structural_limit),
            "at_destination": j.at_destination, "destination_tests": j.destination_tests,
            "rejected": j.rejected_at is not None or j.status == "REJECTED",
            "rejected_at": None if j.rejected_at is None else {k: _s(v) for k, v in dict(j.rejected_at).items()},
            "relation_to_h4": j.relation_to_h4}


def _destinations(d: Any) -> dict | None:
    if not isinstance(d, dict):
        return None
    out = {}
    for name, v in d.items():
        if isinstance(v, dict):
            z = v.get("zone") if isinstance(v.get("zone"), dict) else {}
            out[name] = {"price": v.get("price"), "zone_low": z.get("low"), "zone_high": z.get("high"),
                         "zone_class": z.get("class")}
        else:
            out[name] = v
    return out


def recommendation_of(o: dict) -> dict:
    z = o.get("entry_zone") if isinstance(o.get("entry_zone"), dict) else {}
    return {"id": o.get("id"), "lineage": o.get("lineage"), "direction": o.get("trade"), "status": o.get("status"),
            "created_utc": o.get("created_utc"),
            "entry_zone": {"low": z.get("low"), "high": z.get("high"), "class": z.get("class")},
            "destinations": _destinations(o.get("destinations")),
            "invalidation": o.get("invalidation")}


def stp_of(state: Any) -> dict | None:
    if not isinstance(state, dict) or not isinstance(state.get("opportunities"), list):
        return None
    return {"written_utc": state.get("written_utc"), "current": state.get("current"),
            "recommendations": [recommendation_of(o) for o in state["opportunities"] if isinstance(o, dict)]}


class OpportunityRecorder:
    """The field's own readers (see the module's description). Built by the engine; `fields(t)` gives {} while off."""

    def __init__(self, engine: Any):
        self.e = engine
        self.s = engine.s
        self.on = switched_on(engine.s)
        self.replay = bool(getattr(engine, "replay", False))
        self._context = None                            # a replay's own ContextBefore (built on first use)
        self._file = None                               # live: a FileSource of its own
        self.warned = False

    def _warn(self, what: str, ex: BaseException) -> None:
        if not self.warned:
            log.warning("OPPORTUNITY_RECORDING: %s could not be read (%s: %s); recorded as null. Recording only: no "
                        "idea or order is delayed or blocked. Warned once.", what, type(ex).__name__, ex)
            self.warned = True

    # ---- the readers (each read only) --------------------------------------------------------------------------

    def context_at(self, end: datetime) -> Any:
        """The Market Context of the candles finished by `end` (a 5-minute mark): the D-MI-1 lookup."""
        if not self.replay:
            from analyser.context import published_before
            return published_before(self.s, end)
        if self._context is None:
            from analyser.context import ContextBefore
            self._context = ContextBefore(self.s, self.e.store)
        return self._context(end)

    def stp_state(self, t: datetime) -> Any:
        if not self.replay:
            if self._file is None:
                from stp.source import FileSource
                self._file = FileSource(self.s)
            return self._file.current()
        from stp.source import ReplaySource
        for src in (getattr(getattr(self.e, "runner", None), "stp", None),
                    getattr(getattr(self.e, "runner", None), "stp_structural_source", None)):
            if isinstance(src, ReplaySource):
                return src.state_at(t)                  # a snapshot list: read only
        return None                                     # a replay has no history of the live file: nothing

    # ---- the field ---------------------------------------------------------------------------------------------

    def build(self, t: datetime) -> dict:
        end = floor_5m(t)
        out: dict = {"context_candle_end_utc": _iso(end), "regime": None, "journey": None, "stp": None}
        try:
            ctx = self.context_at(end)
            out["regime"] = regime_of(ctx)
            out["journey"] = journey_of(ctx)
        except Exception as ex:                         # noqa: BLE001
            self._warn("the Market Context", ex)
        try:
            out["stp"] = stp_of(self.stp_state(t))
        except Exception as ex:                         # noqa: BLE001
            self._warn("STP's published recommendations", ex)
        return out

    def fields(self, t: datetime) -> dict:
        if not self.on:
            return {}
        try:
            value = self.build(t)
        except Exception as ex:                         # noqa: BLE001
            self._warn("the opportunity", ex)
            value = None
        return {FIELD: value}
