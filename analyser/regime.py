"""The market regime: part of the Market Context (owner's approval, 8 December 2026: Phase 3 of the market intelligence
roadmap, reports repository phase3_classification_transitions_design_20261208.md, decisions P3-D1 to P3-D5 with
P3-FAC-9 to P3-FAC-12, and the ranging-market requirements PD-09).

One regime at a time, from the structure Phases 1 and 2 already work out, changed ONLY by their confirmation rules
(the hourly layer's 2-close breakout and false breakout, its 24-candle stall; the journey's 3-pip arrival and 2-close
continuation and rejection). A 5-minute reading never changes it: the analyser's five states are the TIMING layer,
published beside it (R-5). No number is new.

  R-2  the hourly layer decides the family: ranging -> RANGING; temporary correction -> CORRECTION (the trend's
       direction); developing reversal -> REVERSAL RISK (the direction at risk: the trend's); emerging / established
       trend -> EMERGING / TREND, unless R-3; not enough structure -> UNKNOWN.
  R-3  the journey refines a directional regime: journey ARRIVED in the same direction -> AT BARRIER; journey REJECTED
       at its destination since its latest start or resumption -> REVERSAL RISK; a continuation through the
       destination returns it to EMERGING / TREND. Inside RANGING, arrivals and rejections at an edge do NOT change the
       regime: they are recorded as the range's edge events (RB-1, RB-4; P3-D2).
  R-4  the 4-hour journey qualifies (with / against / none) and its condition is carried; it never decides.
  R-6  every change carries its cause (the structural event and that event's own reason).
  R-7  the five-state equivalent, for Phase 4: TREND -> trend; EMERGING -> emerging trend; AT BARRIER and REVERSAL RISK
       -> possible reversal (its direction: the possible reversal's, opposite the direction at risk); CORRECTION ->
       trend (the trend's direction); RANGING -> ranging, or consolidation with compression; UNKNOWN -> none.

THE RANGE'S EDGES (RB-1, P3-FAC-12). In RANGING the regime carries the hourly range's boundaries, price's position in
it (0 bottom, 100 top), each edge's structural zone (the Major or Moderate zone containing the boundary, otherwise the
boundary itself), and the edge events: price TESTING an edge (a candle within 3 pips of its zone, coming from inside
the range: planner/zones.py interacts) and a REJECTION there (after the test, 2 closes in a row back inside, outside
the 3-pip arrival distance), with the test's extreme, re-armed by a candle wholly clear of the zone (wholly_clear).
These are the facts Phase 4 needs to admit a SELL only at the resistance boundary after rejection and a BUY only at
the support boundary (PD-09, P4-R1); Phase 3 decides nothing with them.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from analyser.journey import ARRIVED, REJECTED, ZoneRef, zone_of
from prices.model import plain

TREND, EMERGING, AT_BARRIER, REVERSAL_RISK = "TREND", "EMERGING", "AT BARRIER", "REVERSAL RISK"
CORRECTION, RANGING, UNKNOWN = "CORRECTION", "RANGING", "UNKNOWN"
UP, DOWN, NONE = "up", "down", "none"


def _opp(d: str) -> str:
    return {UP: DOWN, DOWN: UP}.get(d, NONE)


def _iso(t: datetime | None) -> str | None:
    return None if t is None else t.strftime("%Y-%m-%dT%H:%M:%SZ")


def classify(hourly_state: str, hourly_direction: str, journey: Any) -> tuple[str, str]:
    """(regime, direction) from the hourly layer's state and the journey (R-2, R-3)."""
    if hourly_state == "ranging":
        return RANGING, NONE
    if hourly_state == "not enough structure" or hourly_direction not in (UP, DOWN):
        return UNKNOWN, NONE
    d = hourly_direction
    if hourly_state == "temporary correction":
        return CORRECTION, _opp(d)                       # the hourly layer gives the correction's direction
    if hourly_state == "developing reversal":
        return REVERSAL_RISK, _opp(d)                    # the direction at risk: the trend's
    j = journey
    if j is not None and j.live and j.direction == d:
        if j.status == ARRIVED:
            return AT_BARRIER, d
        if j.status == REJECTED and j.rejected_at and (
                j.resumed_utc is None or j.rejected_at["time_utc"] > _iso(j.resumed_utc)):
            return REVERSAL_RISK, d
    return (TREND if hourly_state.startswith("established") else EMERGING), d


def five_state(regime: str, direction: str, compression: bool) -> tuple[str | None, str]:
    """R-7: the analyser's five-state name and direction equivalent to the regime (a proposal for Phase 4)."""
    if regime == TREND:
        return "trend", direction
    if regime == EMERGING:
        return "emerging trend", direction
    if regime in (AT_BARRIER, REVERSAL_RISK):
        return "possible reversal", _opp(direction)
    if regime == CORRECTION:
        return "trend", direction
    if regime == RANGING:
        return ("consolidation" if compression else "ranging"), NONE
    return None, NONE


@dataclass(frozen=True)
class EdgeEvent:
    edge: str                    # top / bottom
    kind: str                    # testing / rejected
    time_utc: datetime
    extreme: Decimal             # the test's furthest price toward the edge
    test: int                    # the test's number at this edge since the range began
    zone: ZoneRef


class RegimeTracker:
    """Steps the regime one finished 5-minute candle at a time, after the journey. transition() on every candle (cheap);
    edges() in RANGING, with the hourly re-plan from the start of the live range only (as the journey's destinations:
    a live run, a restart and a replay agree; analyser/context.py)."""

    def __init__(self, settings: Any):
        self.s = settings
        self.ppp = Decimal(settings.market.points_per_pip)
        self.near = Decimal(settings.rejection.near_level_within_pips) * self.ppp
        self.need = settings.market_states.persistence_candles
        self.regime, self.direction = UNKNOWN, NONE
        self.since: datetime | None = None
        self.cause, self.cause_detail = "", ""
        self.edges_: dict[str, dict] = {}                # per edge: level, zone, armed, testing, closes back, tests
        self.last_edge: EdgeEvent | None = None          # the latest test or rejection at an edge of the live range
        self.range_key: tuple | None = None
        self.tracking = False                            # edges tracked since the live range began
        self.events: list[tuple[datetime, dict]] = []

    def take_events(self) -> list[tuple[datetime, dict]]:
        out, self.events = self.events, []
        return out

    def transition(self, t: datetime, r: str, d: str, cause: tuple[str, str] | None) -> bool:
        """R-6: change the regime, with its cause. True when it changed."""
        if (r, d) == (self.regime, self.direction):
            return False
        kind, detail = cause or ("structure", "the hourly layer and the journey together")
        before = self.regime + (f" {self.direction}" if self.direction != NONE else "")
        after = r + (f" {d}" if d != NONE else "")
        self.events.append((t, {"layer": "regime", "kind": "regime change", "to": after, "from": before,
                                "cause": kind, "detail": f"from {before}: {kind}: {detail}"}))
        self.regime, self.direction, self.since, self.cause, self.cause_detail = r, d, t, kind, detail
        if r != RANGING:
            self.edges_, self.range_key, self.last_edge, self.tracking = {}, None, None, False
        return True

    def edges(self, t: datetime, high: Decimal, low: Decimal, close: Decimal, upper: Decimal | None,
              lower: Decimal | None, higher: Any) -> None:
        """RB-1: the range's edges, their structural zones, and tests and rejections there. `higher`: the hourly
        re-plan at the candle's hour mark, or None while the live range is not tracked yet."""
        if self.regime != RANGING or upper is None or lower is None:
            return
        if higher is None:
            self.tracking = False
            return
        if not self.tracking:                            # the live range: edges from its start
            self.edges_, self.range_key, self.last_edge, self.tracking = {}, None, None, True
        key = (lower, upper)
        if key != self.range_key:                        # the boundaries moved: an edge still in its zone is the same
            old = self.edges_
            self.edges_ = {}
            for edge, level in (("top", upper), ("bottom", lower)):
                prev = old.get(edge)
                if prev is not None and prev["level"] == level:
                    self.edges_[edge] = prev
                elif prev is not None and prev["zone"] is not None and prev["zone"].low <= level <= prev["zone"].high:
                    self.edges_[edge] = {**prev, "level": level, "mark": None}   # same edge zone: keeps its tests
                else:
                    self.edges_[edge] = {"level": level, "zone": None, "mark": None, "armed": True, "testing": False,
                                         "back": 0, "tests": 0, "extreme": None}
            self.range_key = key
        from planner.zones import interacts, wholly_clear
        candle = _Candle(self.s.chart.price, high, low)
        for edge, e in self.edges_.items():
            if e["mark"] != higher.at:                   # the edge's structural zone at this re-plan
                e["zone"], e["mark"] = edge_zone(higher.barriers, e["level"]), higher.at
            z, top = e["zone"], edge == "top"
            if not e["armed"] and not e["testing"] and wholly_clear(self.s, candle, z.low, z.high):
                e["armed"] = True
            if e["armed"] and interacts(self.s, candle, z.low, z.high, from_below=top):
                e["armed"], e["testing"], e["back"], e["tests"] = False, True, 0, e["tests"] + 1
                e["extreme"] = high if top else low
                self.last_edge = EdgeEvent(edge, "testing", t, e["extreme"], e["tests"], z)
                self.events.append((t, {"layer": "regime", "kind": f"testing the {edge}",
                                        "detail": f"price tests the range {edge} {z.text()} (test {e['tests']}): "
                                                  f"{'high' if top else 'low'} {plain(e['extreme'])}, within "
                                                  f"{self.s.rejection.near_level_within_pips} pips"}))
            elif e["testing"]:
                e["extreme"] = max(e["extreme"], high) if top else min(e["extreme"], low)
            if not e["testing"]:
                continue
            if (close > z.high) if top else (close < z.low):
                e["testing"], e["back"] = False, 0       # through the edge: the hourly layer judges the breakout
                continue
            line = z.low - self.near if top else z.high + self.near
            e["back"] = e["back"] + 1 if ((close < line) if top else (close > line)) else 0
            if e["back"] >= self.need:
                e["testing"] = False
                self.last_edge = EdgeEvent(edge, "rejected", t, e["extreme"], e["tests"], z)
                self.events.append((t, {"layer": "regime", "kind": f"rejected at the {edge}",
                                        "detail": f"rejected at the range {edge} {z.text()} (test {e['tests']}): "
                                                  f"{self.need} closes back {'below' if top else 'above'} "
                                                  f"{plain(line)}; extreme {plain(e['extreme'])}"}))

    def edge_zones(self) -> tuple[ZoneRef | None, ZoneRef | None]:
        return (self.edges_.get("top", {}).get("zone"), self.edges_.get("bottom", {}).get("zone"))


_JOURNEY_CAUSE = {"arrived": "arrival", "continued through": "continuation", "rejected at destination": "rejection",
                  "journey resumed": "resumption", "journey reversed": "reversal", "journey started": "new journey",
                  "journey invalidated": "invalidation", "journey paused": "stall", "journey rejected": "false breakout",
                  "destination": "destination re-planned"}


def cause_of(hourly_events: list[dict], journey_events: list[dict]) -> tuple[str, str] | None:
    """R-6: the structural event behind a change on this candle: the hourly layer's state change (with the journey's
    event of the same candle, if any), otherwise the journey's event."""
    j = [e for e in journey_events if e.get("kind") in _JOURNEY_CAUSE]
    h = [e for e in hourly_events if e.get("kind") == "state change"]
    if h:
        why = h[-1].get("detail", "")
        low = why.lower()
        kind = ("false breakout" if "false breakout" in low else "stall" if "stalled" in low
                else "breakout" if "breakout" in low else "new range" if "range formed" in low else "hourly structure")
        return kind, why + "".join(f"; {e['detail'].replace(': ' + why, '')}" for e in j)
    if j:
        return _JOURNEY_CAUSE[j[-1]["kind"]], j[-1].get("detail", "")
    return None


def edge_zone(barriers: Any, level: Decimal) -> ZoneRef:
    """The structural zone at a range boundary: the Major or Moderate zone containing it (the stronger, then the
    narrower), otherwise the boundary itself."""
    holding = [b for b in barriers if b.low <= level <= b.high]
    if holding:
        b = sorted(holding, key=lambda b: (b.klass != "Major", b.high - b.low))[0]
        return zone_of(b)
    return ZoneRef(level, level, "boundary", f"hourly range boundary {plain(level)}")


class _Candle:
    def __init__(self, side: str, high: Decimal, low: Decimal):
        setattr(self, f"{side}_high", high)
        setattr(self, f"{side}_low", low)


@dataclass(frozen=True)
class RegimeLayer:
    regime: str
    direction: str
    since_utc: datetime | None
    cause: str
    cause_detail: str
    relation_to_h4: str                      # with / against / none
    h4_condition: str
    five_state: str | None                   # R-7 (a proposal for Phase 4)
    five_direction: str
    compression: bool
    range_low: Decimal | None
    range_high: Decimal | None
    position: int | None                     # 0 bottom .. 100 top, in RANGING
    top_zone: ZoneRef | None
    bottom_zone: ZoneRef | None
    last_edge: EdgeEvent | None              # the latest test or rejection at a range edge
    timing_state: str | None                 # the analyser's 5-minute state (R-5)
    timing_direction: str | None
    disagreement: str | None                 # the 5-minute state read against the regime, in words

    def describe(self) -> str:
        bits = [self.regime + (f" {self.direction}" if self.direction != NONE else "")]
        if self.regime == RANGING and self.range_low is not None:
            bits.append(f"{plain(self.range_low)}-{plain(self.range_high)}"
                        + (f", position {self.position}" if self.position is not None else ""))
        if self.relation_to_h4 != "none" and self.regime != RANGING:
            bits.append(f"{self.relation_to_h4} the 4-hour journey")
        if self.last_edge is not None:
            e = self.last_edge
            bits.append(f"{e.kind} at the {e.edge} {e.zone.text()} ({e.time_utc:%a %H:%M}, test {e.test})")
        if self.disagreement:
            bits.append(self.disagreement)
        return "; ".join(bits)


def regime_layer(tracker: RegimeTracker, hourly: Any, higher: Any, price: Decimal | None, compression: bool,
                 m5: Any) -> RegimeLayer:
    r, d = tracker.regime, tracker.direction
    h4d = {"BULLISH": UP, "BEARISH": DOWN}.get(getattr(higher.h4, "direction", None)) if higher else None
    rel = "none" if h4d is None or d == NONE else ("with" if h4d == d else "against")
    fs, fd = five_state(r, d, compression)
    pos = None
    lo_, hi_ = (hourly.lower, hourly.upper) if r == RANGING else (None, None)
    if r == RANGING and price is not None and lo_ is not None and hi_ is not None and hi_ > lo_ and lo_ <= price <= hi_:
        pos = int((price - lo_) / (hi_ - lo_) * 100)
    top, bottom = tracker.edge_zones() if r == RANGING else (None, None)
    ts, td = getattr(m5, "state", None), getattr(m5, "direction", None)
    dis = None
    if ts in ("emerging trend", "trend", "possible reversal") and td in (UP, DOWN):
        if r == RANGING:
            dis = (f"5-minute {ts} {td} inside RANGING" + (f" at position {pos}" if pos is not None else "")
                   + ": a move within the range, not a new trend")
        elif r in (TREND, EMERGING) and td != d:
            dis = f"5-minute {ts} {td} against the {r} {d} regime"
    return RegimeLayer(r, d, tracker.since, tracker.cause, tracker.cause_detail, rel,
                       getattr(higher.h4, "condition", "") if higher else "", fs, fd, compression, lo_, hi_, pos, top,
                       bottom, tracker.last_edge if r == RANGING else None, ts, td, dis)
