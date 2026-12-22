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
    close: Decimal | None = None # a rejection: the close that confirmed it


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
                self.last_edge = EdgeEvent(edge, "rejected", t, e["extreme"], e["tests"], z, close)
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


# ---- Phase 4: strategy admission (owner's approval, 8 December 2026: P4-D1 to P4-D7; design
# phase4_strategy_admission_design_20261208.md; PD-09, P4-Q1, P4-R1) ---------------------------------------------------

CONTINUATION, REJECTION = "continuation", "rejection"


def _inner_limit(ctx: Any, z: Any, sell: bool, far: Any = None) -> tuple[Decimal | None, str]:
    """The first Major or Moderate zone inside the move from the edge zone `z` (below it for a sell, above it for a
    buy), short of the opposite edge zone `far` when there is one: (its near side to the edge, its text)."""
    inner = []
    for b in ctx.barriers:
        if b.klass not in ("Major", "Moderate"):
            continue
        if sell and b.high < z.low and (far is None or b.low > far.high):
            inner.append(b)
        elif not sell and b.low > z.high and (far is None or b.high < far.low):
            inner.append(b)
    if not inner:
        return None, ""
    b = max(inner, key=lambda b: b.high) if sell else min(inner, key=lambda b: b.low)
    return (b.high if sell else b.low), f"{b.klass} {plain(b.low)}-{plain(b.high)} ({b.reference})"


class Refusal(str):
    """A "chasing after the rejection" refusal: the reason's text, and `limit`, the band's end it was refused at (the
    inner zone's near side, or the rejection line). LEVEL_REVERSAL_CHASE_LIMIT_KEPT (owner, 18 December 2026:
    admission corrections C) keeps that limit for the same rejection; the text is unchanged everywhere."""
    limit: Decimal | None = None


def _chase(text: str, limit: Decimal) -> Refusal:
    r = Refusal(text)
    r.limit = limit
    return r


def _band(ctx: Any, z: Any, sell: bool, price: Decimal, how: str, fallback: Decimal, fallback_text: str,
          far: Any = None) -> tuple[str | None, str]:
    """A-2 / A-3 positioning: admitted while the entry is between the edge zone and the first inner zone (a sell
    above its top, a buy below its bottom); without an inner zone, at or beyond `fallback` (the rejection's own
    close, or the rejection line during a test). (reason or None, description)."""
    limit, text = _inner_limit(ctx, z, sell, far)
    side = "above" if sell else "below"
    if limit is not None:
        ok = price > limit if sell else price < limit
        desc = f"{how}; the band ends at the inner zone {text}: an entry {side} {plain(limit)}"
        if ok:
            return None, desc
        return _chase(f"the entry {plain(price)} is past the band at the {'top' if sell else 'bottom'} ({how}): at "
                      f"or {'below' if sell else 'above'} the inner zone {text}: chasing after the rejection", limit), desc
    ok = price >= fallback if sell else price <= fallback
    desc = f"{how}; no inner zone: the band ends at {fallback_text} {plain(fallback)}"
    if ok:
        return None, desc
    return _chase(f"the entry {plain(price)} is past the band ({how}): {'below' if sell else 'above'} {fallback_text} "
                  f"{plain(fallback)}: chasing after the rejection", fallback), desc


def _prefixed(prefix: str, why: str) -> str:
    """`why` with `prefix` in front, keeping a Refusal's limit."""
    lim = getattr(why, "limit", None)
    return prefix + why if lim is None else _chase(prefix + why, lim)


def admission(ctx: Any, group: str, direction: str, price: Decimal, near_pips: Decimal,
              exhaustion: bool = False, arrived_refusal: bool = False,
              level: Decimal | None = None) -> tuple[str | None, str]:
    """The regime's reason to refuse (A-1 to A-4), then, with `exhaustion` (REGIME_EXHAUSTION, Phase 6 X-1), the
    4-hour journey's (exhaustion_admission) for an idea A-1 to A-4 admit outside RANGING. `arrived_refusal`:
    REJECTION_ARRIVED_REFUSAL (see _admission, A-3). `level`: LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE's own level (see
    _admission, A-2; None: as before)."""
    why, read = _admission(ctx, group, direction, price, near_pips, arrived_refusal, level)
    if why is not None or not exhaustion:
        return why, read
    x_why, x_read = exhaustion_admission(ctx, group, direction, price, near_pips)
    return x_why, read + (f"; {x_read}" if x_read else "")


def _admission(ctx: Any, group: str, direction: str, price: Decimal, near_pips: Decimal,
               arrived_refusal: bool = False, level: Decimal | None = None) -> tuple[str | None, str]:
    """The regime's reason to refuse an idea, or None, and what it read (for the idea's steps). `group`: CONTINUATION
    or REJECTION (strategies/common.py, P4-D1); `direction`: buy / sell; `near_pips`: the existing 3-pip distance
    ([rejection] near_level_within_pips). A-1 to A-4 of the design; it never admits what the other checks refuse."""
    r = getattr(ctx, "regime", None) if ctx is not None else None
    if r is None or r.regime == UNKNOWN:
        return None, "no regime (the existing checks decide)"
    sell = direction == "sell"
    near = Decimal(near_pips) * ctx.points_per_pip
    name = r.regime + (f" {r.direction}" if r.direction != NONE else "")
    if r.regime == RANGING:
        where = f"regime RANGING {plain(r.range_low)}-{plain(r.range_high)}"
        if group == CONTINUATION:                                                        # A-1
            return (f"{where}: moves within the range are not a trend (continuation waits for a confirmed "
                    f"breakout)"), where
        edge = "top" if sell else "bottom"                                               # A-2
        e = r.last_edge
        if e is None or e.edge != edge:
            last = f"the latest is {e.kind} at the {e.edge} ({e.time_utc:%a %H:%M})" if e else "there is none yet"
            if level is not None and group == REJECTION:
                # LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE (owner, 20 December 2026; off if left out): the level reversal's
                # own level is positioned by the A-2 band instead of this refusal
                why, desc = own_level_band(ctx, sell, price, level, near, last)
                return (None if why is None else _prefixed(f"{where}: ", why)), f"{where}: {desc}"
            return (f"{where}: a {direction} needs the range's latest edge event at the {edge} (testing or "
                    f"rejected), and {last}"), where
        how = f"{e.kind} at the {edge} {e.zone.text()} ({e.time_utc:%a %H:%M}, test {e.test})"
        far = r.bottom_zone if sell else r.top_zone
        if e.kind == "rejected" and e.close is not None:
            fb, fbt = e.close, "the close that confirmed the rejection"
        else:
            fb = e.zone.low - near if sell else e.zone.high + near
            fbt = "the rejection line"
        why, desc = _band(ctx, e.zone, sell, price, how, fb, fbt, far)
        return (None if why is None else _prefixed(f"{where}: ", why)), f"{where}: {desc}"
    if r.regime in (AT_BARRIER, REVERSAL_RISK):                                          # A-3
        up = r.direction == UP
        with_journey = (not sell) == up
        if with_journey:
            if group == CONTINUATION:
                return (f"regime {name}: continuation into the journey's destination waits until the journey "
                        f"continues through it"), f"regime {name}"
            if arrived_refusal and r.regime == AT_BARRIER:
                # REJECTION_ARRIVED_REFUSAL (owner, 18 December 2026: admission corrections B; off if left out): the
                # journey has ARRIVED at its destination, so a rejection trade with the journey trades into it, as
                # continuation does: the same refusal. Against the journey (A-2's band, below), REVERSAL RISK, RANGING
                # and every other regime are unchanged
                j = ctx.journey
                dest = (f" {j.destination.text()}" if j is not None and getattr(j, "destination", None) is not None
                        else "")
                return (f"regime {name}: the journey has arrived at its destination{dest}; a trade with the journey "
                        f"into it waits until the journey continues through it (REJECTION_ARRIVED_REFUSAL)"), \
                    f"regime {name}"
            return None, f"regime {name}: a rejection strategy with the journey (the existing checks decide)"
        j = ctx.journey
        z = None
        if r.regime == AT_BARRIER and j is not None and j.destination is not None:
            z, how = j.destination, f"the journey is at its destination {j.destination.text()}"
        elif j is not None and j.rejected_at:
            ra = j.rejected_at
            z = ZoneRef(Decimal(str(ra["low"])), Decimal(str(ra["high"])), ra["class"], "rejected zone")
            how = f"the journey was rejected at {plain(z.low)}-{plain(z.high)} ({ra['time_utc'][11:16]}, test {ra['test']})"
        if z is None:
            return None, f"regime {name}: no zone to position against (the existing checks decide)"
        against_sell = sell                                   # against an up journey: a sell from its top
        fb = z.low - near if against_sell else z.high + near
        why, desc = _band(ctx, z, against_sell, price, how, fb, "the rejection line")
        return (None if why is None else _prefixed(f"regime {name}: ", why)), f"regime {name}: {desc}"
    return None, f"regime {name} (the existing checks decide)"                           # A-4


# ---- LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE (owner, 20 December 2026: "Level Reversal must recognise valid rejections at
# its own significant levels inside an hourly range, rather than being restricted to the range boundary"; design agreed
# with the unified-architecture session; off if left out) -----------------------------------------------------------
# In RANGING, for the level reversal only, when the range's latest edge event is NOT at its boundary (A-2's "needs the
# range's latest edge event" refusal, the one outcome replaced), its own level's zone takes the edge zone's place in the
# existing A-2 band: admitted between that zone and the first inner Major or Moderate zone short of the opposite edge
# zone; without one, up to the opposite edge zone's near side. With LEVEL_REVERSAL_OWN_LEVEL_REACH (owner, 20 December
# 2026: not yet approved, its own switch) RT-3's reach applies to that zone as to an edge's (reach_override). Every refusal is a "chasing after the rejection" Refusal with its limit (C keeps it). No new number.
OWN_LEVEL = "LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE"


def own_level_zone(ctx: Any, level: Decimal) -> ZoneRef:
    """The Market Context barrier zone containing the level (Major before Moderate, then the narrowest), otherwise
    the level itself as a point zone."""
    holding = [b for b in ctx.barriers if b.low <= level <= b.high]
    if holding:
        return zone_of(sorted(holding, key=lambda b: (b.klass != "Major", b.klass != "Moderate", b.high - b.low))[0])
    return ZoneRef(level, level, "own level", f"level {plain(level)}")


def own_level_far(r: Any, sell: bool) -> ZoneRef | None:
    """The opposite edge's zone (the bottom's for a sell, the top's for a buy); without one, the range's boundary as a
    point, as premise() takes it; None without either."""
    far = r.bottom_zone if sell else r.top_zone
    if far is None:
        lvl = r.range_low if sell else r.range_high
        if lvl is not None:
            far = ZoneRef(lvl, lvl, "boundary", f"hourly range boundary {plain(lvl)}")
    return far


def own_level_band(ctx: Any, sell: bool, price: Decimal, level: Decimal, near: Decimal,
                   last: str) -> tuple[str | None, str]:
    """A-2's band from the level reversal's own level (LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE): (reason or None, what it
    read). `last`: the latest edge event, in words (not at this trade's boundary). A level in or beyond the opposite
    edge zone is refused at once, its limit that zone's near side."""
    r = ctx.regime
    z = own_level_zone(ctx, level)
    far = own_level_far(r, sell)
    how = (f"own level {plain(level)} in {z.text()}, the latest edge event not at the {'top' if sell else 'bottom'} "
           f"({last}) ({OWN_LEVEL})")
    if far is None:
        return None, f"{how}; no opposite edge (the existing checks decide)"
    fb = far.high if sell else far.low
    edge = "bottom" if sell else "top"
    if (level <= fb) if sell else (level >= fb):
        return _chase(f"the {'sell' if sell else 'buy'} at its own level {plain(level)} is in or beyond the {edge} "
                      f"edge zone {far.text()} ({how}): no room to the opposite edge: chasing after the rejection",
                      fb), f"{how}; the level is in or beyond the {edge} edge zone {far.text()}"
    return _band(ctx, z, sell, price, how, fb, f"the {edge} edge zone {far.text()}, its near side", far)


# ---- Range trading correction RT-3 (owner, 8 December 2026: RT-D3, ranging markets only; design
# range_trading_corrections_design_20261208.md section 5) -------------------------------------------------------------


def reach_override(ctx: Any, group: str, direction: str, price: Decimal, near_pips: Any,
                   level: Decimal | None = None) -> tuple[str | None, str] | None:
    """RT-3: in RANGING, a rejection strategy's band never ends inside the edge's own reach. When the first inner
    Major or Moderate zone lies within it (the rejection line, the edge zone's near side less (a sell) or plus (a buy)
    the existing 3-pip distance, is at or inside the inner zone), the band ends at the rejection line instead of the
    inner zone: (reason or None, what it read). None when RT-3 does not apply (not RANGING, a continuation strategy,
    the latest edge event not at the strategy's boundary, no inner zone, or the inner zone beyond the reach): A-2's
    own answer stands. Pure: it reads only the context passed in; never at a journey's destination (RT-D3).
    `level` (LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE; None: as before): when the latest edge event is not at the strategy's
    boundary, the same reach rule for the own level's zone (own_level_band), with the opposite edge zone as there."""
    r = getattr(ctx, "regime", None) if ctx is not None else None
    if r is None or r.regime != RANGING or group != REJECTION:
        return None
    sell = direction == "sell"
    edge = "top" if sell else "bottom"
    e = r.last_edge
    if (e is None or e.edge != edge) and level is not None:
        return _own_level_reach(ctx, r, sell, price, Decimal(level), near_pips, e)
    if e is None or e.edge != edge:
        return None
    limit, text = _inner_limit(ctx, e.zone, sell, r.bottom_zone if sell else r.top_zone)
    if limit is None:
        return None
    near = Decimal(near_pips) * ctx.points_per_pip
    line = e.zone.low - near if sell else e.zone.high + near
    if (line > limit) if sell else (line < limit):
        return None                                     # the inner zone is beyond the reach: A-2 unchanged
    where = f"regime RANGING {plain(r.range_low)}-{plain(r.range_high)}"
    how = f"{e.kind} at the {edge} {e.zone.text()} ({e.time_utc:%a %H:%M}, test {e.test})"
    side = "above" if sell else "below"
    desc = (f"{where}: {how}; the inner zone {text} lies within the edge's reach: the band ends at the rejection line "
            f"{plain(line)} (RT-3): an entry at or {side} {plain(line)}")
    if (price >= line) if sell else (price <= line):
        return None, desc
    return _chase(f"{where}: the entry {plain(price)} is past the band at the {edge} ({how}): "
                  f"{'below' if sell else 'above'} the rejection line {plain(line)} (the inner zone {text} lies within "
                  f"the edge's reach): chasing after the rejection", line), desc


def _own_level_reach(ctx: Any, r: Any, sell: bool, price: Decimal, level: Decimal, near_pips: Any,
                     e: Any) -> tuple[str | None, str] | None:
    """RT-3's reach for the level reversal's own level's zone (LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE): None when it does
    not apply (no opposite edge, the level in or beyond it, no inner zone, or the inner zone beyond the reach)."""
    far = own_level_far(r, sell)
    if far is None or ((level <= far.high) if sell else (level >= far.low)):
        return None
    z = own_level_zone(ctx, level)
    limit, text = _inner_limit(ctx, z, sell, far)
    if limit is None:
        return None
    near = Decimal(near_pips) * ctx.points_per_pip
    line = z.low - near if sell else z.high + near
    if (line > limit) if sell else (line < limit):
        return None                                     # the inner zone is beyond the reach: the own-level band stands
    where = f"regime RANGING {plain(r.range_low)}-{plain(r.range_high)}"
    last = f"the latest is {e.kind} at the {e.edge} ({e.time_utc:%a %H:%M})" if e else "there is none yet"
    how = (f"own level {plain(level)} in {z.text()}, the latest edge event not at the {'top' if sell else 'bottom'} "
           f"({last}) ({OWN_LEVEL})")
    side = "above" if sell else "below"
    desc = (f"{where}: {how}; the inner zone {text} lies within the level zone's reach: the band ends at the rejection "
            f"line {plain(line)} (RT-3): an entry at or {side} {plain(line)}")
    if (price >= line) if sell else (price <= line):
        return None, desc
    return _chase(f"{where}: the entry {plain(price)} is past the band at its own level ({how}): "
                  f"{'below' if sell else 'above'} the rejection line {plain(line)} (the inner zone {text} lies within "
                  f"the level zone's reach, RT-3): chasing after the rejection", line), desc


# ---- Phase 5: trade management by structure (owner's approval, 8 December 2026: P5-D1 to P5-D6; design
# phase5_trade_management_design_20261208.md, M-1 to M-7) -------------------------------------------------------------
#
# M-1 premise() is recorded when a trade opens, from the same context its admission read: an EDGE trade (RANGING, a
#     rejection strategy's sell from the top or buy from the bottom: destination the opposite edge's zone, invalidated
#     by a confirmed breakout through the edge it traded from), a JOURNEY trade (EMERGING, TREND or AT BARRIER, with
#     the journey: destination the journey's, invalidated when the journey's breakout fails or stalls (RANGING), or it
#     reverses or is invalidated), a TURN trade (AT BARRIER or REVERSAL RISK, against the journey: destination the
#     first inner Major or Moderate zone, invalidated when the journey continues through the zone it turned from:
#     EMERGING or TREND again its way), otherwise none. A plain JSON dict, saved with the trade.
# management_event() reads the context of each finished candle against it: ARRIVAL at the destination (M-2), REJECTION
#     there (M-3), the premise INVALIDATED (M-4), CONTINUATION through the destination (M-5, no action). Only the
#     confirmed structural events of Phases 2-3 count; no number is new (the 3-pip touch is [rejection]
#     near_level_within_pips, as the journey's and the edges' own).

EDGE, JOURNEY, TURN = "edge trade", "journey trade", "turn trade"
ARRIVAL, REJECTION_EVENT, INVALIDATION, CONTINUATION_EVENT = "arrival", "rejection", "invalidation", "continuation"
# decision D (owner, 22 December 2026): protection: the stop to break-even if the trade is in profit (X-2's action)
PROTECT = "protect"


def _zone_json(z: Any) -> dict | None:
    return None if z is None else {"low": str(z.low), "high": str(z.high), "klass": z.klass, "reference": z.reference}


def _zone(d: dict | None) -> ZoneRef | None:
    return None if not d else ZoneRef(Decimal(d["low"]), Decimal(d["high"]), d["klass"], d["reference"])


def _inner_zone(ctx: Any, z: Any, sell: bool, far: Any = None) -> ZoneRef | None:
    """The first Major or Moderate zone inside the move from `z` (as _inner_limit), as a zone."""
    limit, _ = _inner_limit(ctx, z, sell, far)
    if limit is None:
        return None
    for b in ctx.barriers:
        if b.klass in ("Major", "Moderate") and (b.high if sell else b.low) == limit:
            return zone_of(b)
    return None


def premise(ctx: Any, group: str, direction: str, rotates: bool = False) -> dict | None:
    """M-1: the trade's premise, destination and invalidation from the context it was admitted with, or None (CORRECTION,
    UNKNOWN, no context, or a trade none of the three fits: its existing exits only). `group`: CONTINUATION or
    REJECTION (strategies/common.py); `direction`: buy / sell."""
    r = getattr(ctx, "regime", None) if ctx is not None else None
    if r is None or ctx.candle_utc is None:
        return None
    sell = direction == "sell"
    side = DOWN if sell else UP
    at = _iso(ctx.candle_utc)                               # the last candle the premise read (its start)
    base = {"side": direction, "read_candle_utc": at, "arrived": False, "done": False}
    if r.regime == RANGING:
        # `rotates` (owner, 22 December 2026, decision C): a slow grind or EMA pullback inside the range Market
        # Intelligence recognises trades the rotation toward the far edge: the same edge premise as a rejection trade
        # (destination the far edge, invalidation the range giving way against it). A breakout never: its movement
        # is beyond the range.
        if group != REJECTION and not rotates:
            return None
        edge, far_edge = ("top", "bottom") if sell else ("bottom", "top")
        z = r.top_zone if sell else r.bottom_zone
        dest = r.bottom_zone if sell else r.top_zone
        bound = r.range_high if sell else r.range_low
        if dest is None and (r.range_low if sell else r.range_high) is not None:
            lvl = r.range_low if sell else r.range_high
            dest = ZoneRef(lvl, lvl, "boundary", f"hourly range boundary {plain(lvl)}")
        inval = f"a confirmed breakout {'above' if sell else 'below'} {plain(bound)}" if bound is not None else \
            "a confirmed breakout through it"
        return base | {"kind": EDGE, "edge": edge, "far_edge": far_edge, "from_zone": _zone_json(z),
                       "destination": _zone_json(dest), "invalidation": inval,
                       "range": [str(r.range_low), str(r.range_high)]}
    j = ctx.journey
    # decision C: a trade with the journey during its CORRECTION trades the journey's resumption (its destination)
    if r.regime in (EMERGING, TREND, AT_BARRIER) and r.direction == side or (
            rotates and r.regime == CORRECTION and r.direction == side):
        dest = j.destination if (j is not None and j.live and j.direction == side) else None
        arrived = bool(dest is not None and (j.at_destination or j.status == ARRIVED))
        return base | {"kind": JOURNEY, "journey": side, "destination": _zone_json(dest), "arrived": arrived,
                       "arrived_before_entry": arrived,
                       "invalidation": "the journey's breakout fails or stalls (RANGING), or it reverses or is "
                                       "invalidated"}
    if r.regime in (AT_BARRIER, REVERSAL_RISK) and r.direction == _opp(side):
        z = None
        if r.regime == AT_BARRIER and j is not None and j.destination is not None:
            z = j.destination
        elif j is not None and j.rejected_at:
            ra = j.rejected_at
            z = ZoneRef(Decimal(str(ra["low"])), Decimal(str(ra["high"])), ra["class"], "rejected zone")
        if z is None:
            return None
        return base | {"kind": TURN, "journey": r.direction, "from_zone": _zone_json(z),
                       "destination": _zone_json(_inner_zone(ctx, z, sell)),
                       "invalidation": f"the {r.direction} journey continues through {z.text()} (EMERGING or TREND "
                                       f"{r.direction} again)"}
    return None


def premise_text(p: dict | None) -> str:
    """The premise in words, for the trade's opened record."""
    if not p:
        return "no premise (its existing exits only)"
    dest = _zone(p.get("destination"))
    bits = [f"premise: {p['kind']}"]
    if p["kind"] == EDGE:
        fz = _zone(p.get("from_zone"))
        bits[0] += f" from the {p['edge']}" + (f" {fz.text()}" if fz else "")
    elif p["kind"] == JOURNEY:
        bits[0] += f" with the {p['journey']} journey"
    else:
        fz = _zone(p.get("from_zone"))
        bits[0] += f" against the {p['journey']} journey at {fz.text()}"
    bits.append(f"destination: {dest.text() if dest else 'none in the map'}"
                + (" (already arrived at entry)" if p.get("arrived_before_entry") else ""))
    bits.append(f"invalidated by {p['invalidation']}")
    return "; ".join(bits)


def _after(t: datetime | None, iso: str) -> bool:
    return t is not None and _iso(t) > iso


def management_event(p: dict, ctx: Any, high: Decimal | None, low: Decimal | None,
                     near_pips: Decimal) -> tuple[str | None, str, dict]:
    """M-2 to M-5: the structural event for a trade with premise `p` in the context of the candle just finished (its
    sell-price `high` and `low`, for a turn trade's touch), as (event or None, its cause, the premise updated). The
    invalidation is read first, then the rejection, then the arrival; an event acted on is never given again."""
    r = getattr(ctx, "regime", None) if ctx is not None else None
    if not p or p.get("done") or r is None:
        return None, "", p
    q = dict(p)
    sell = q["side"] == "sell"
    side = DOWN if sell else UP
    opened = q["read_candle_utc"]
    near = Decimal(near_pips) * ctx.points_per_pip
    dest = _zone(q.get("destination"))
    name = r.regime + (f" {r.direction}" if r.direction != NONE else "")
    because = f"{r.cause}: {r.cause_detail}" if r.cause else name
    if q["kind"] == EDGE:
        if r.regime in (EMERGING, TREND, AT_BARRIER, REVERSAL_RISK) and _after(r.since_utc, opened):
            q["done"] = True
            if r.direction == _opp(side):                                                   # M-4
                return INVALIDATION, f"the range's {q['edge']} gave way ({name}): {because}", q
            return CONTINUATION_EVENT, f"the range broke out its way ({name}): {because}", q  # M-5
        e = r.last_edge if r.regime == RANGING else None
        if e is not None and e.edge == q["far_edge"] and _after(e.time_utc, opened):
            where = f"the {e.edge} {e.zone.text()} ({e.time_utc:%a %H:%M}, test {e.test})"
            if e.kind == "rejected":                                                         # M-3
                q["done"] = True
                return REJECTION_EVENT, f"rejected at the destination: {where}", q
            if not q["arrived"]:                                                             # M-2
                q["arrived"] = True
                return ARRIVAL, f"arrived at the destination: testing {where}", q
        return None, "", q
    if q["kind"] == JOURNEY:
        j = ctx.journey
        if r.regime == RANGING and _after(r.since_utc, opened):
            # decision E (owner, 22 December 2026): consolidation during the movement is not its end. The stop goes
            # to break-even if the trade is in profit (PROTECT) and from now on the trade is managed on the range's
            # edges as a rotation toward the far edge (M-2 arrival, M-3 rejection, M-4 the range giving way).
            # Without a range (no bounds): as before, the premise is gone.
            if r.range_low is None or r.range_high is None:
                q["done"] = True
                return INVALIDATION, f"the {q['journey']} journey's premise is gone (RANGING): {because}", q
            sell = q["side"] == "sell"
            dest = r.bottom_zone if sell else r.top_zone
            if dest is None:
                lvl = r.range_low if sell else r.range_high
                dest = ZoneRef(lvl, lvl, "boundary", f"hourly range boundary {plain(lvl)}")
            bound = r.range_high if sell else r.range_low
            q = q | {"kind": EDGE, "edge": "top" if sell else "bottom", "far_edge": "bottom" if sell else "top",
                     "from_zone": None, "destination": _zone_json(dest), "arrived": False,
                     "read_candle_utc": _iso(r.since_utc),
                     "invalidation": f"a confirmed breakout {'above' if sell else 'below'} {plain(bound)}",
                     "range": [str(r.range_low), str(r.range_high)], "from_journey": q["journey"]}
            return PROTECT, (f"consolidation during the {q['journey']} journey (RANGING {plain(r.range_low)}-"
                             f"{plain(r.range_high)}, {because}): protected; now managed toward the range's {q['far_edge']}"), q
        if r.regime in (EMERGING, TREND, AT_BARRIER) and r.direction == _opp(side) and _after(r.since_utc, opened):
            q["done"] = True
            return INVALIDATION, f"the structure reversed ({name}): {because}", q
        if j is not None and _after(j.changed_utc or j.started_utc, opened) and (
                j.status in ("REVERSED", "INVALIDATED") or j.direction != q["journey"]):
            q["done"] = True
            return INVALIDATION, f"the {q['journey']} journey ended ({j.status}): {j.reason}", q
        if j is None or j.direction != q["journey"]:
            return None, "", q
        ra = j.rejected_at
        if j.status == REJECTED and ra and ra.get("time_utc", "") > opened:                  # M-3
            q["done"] = True
            return REJECTION_EVENT, (f"the {q['journey']} journey was rejected at {ra['class']} "
                                     f"{plain(Decimal(str(ra['low'])))}-{plain(Decimal(str(ra['high'])))} "
                                     f"({ra['time_utc'][11:16]}, test {ra['test']})"), q
        now = j.destination
        if dest is not None and (now is None or now.overlap(dest.low, dest.high) < 0):
            passed = any(z.overlap(dest.low, dest.high) >= 0 for z in j.passed)
            q["destination"], q["arrived"], q["arrived_before_entry"] = _zone_json(now), False, False
            if passed:                                                                       # M-5
                return CONTINUATION_EVENT, (f"continued through {dest.text()}; next destination "
                                            f"{now.text() if now else 'none in the map'}"), q
            dest = now
        elif now is not None and (dest is None or now != dest):
            q["destination"] = _zone_json(now)                    # the same zone, redrawn at a re-plan (or new)
            dest = now
        if dest is not None and not q["arrived"] and (j.at_destination or j.status == ARRIVED):   # M-2
            q["arrived"] = True
            return ARRIVAL, f"the {q['journey']} journey arrived at its destination {dest.text()} (test " \
                            f"{j.destination_tests})", q
        return None, "", q
    # TURN
    if r.regime in (EMERGING, TREND) and r.direction == q["journey"] and _after(r.since_utc, opened):   # M-4
        q["done"] = True
        fz = _zone(q.get("from_zone"))
        return INVALIDATION, f"the {q['journey']} journey continued through {fz.text()} ({name}): {because}", q
    if dest is not None and not q["arrived"] and high is not None and low is not None:
        touched = (low <= dest.high + near) if sell else (high >= dest.low - near)          # M-2
        if touched:
            q["arrived"] = True
            return ARRIVAL, f"arrived at the inner zone {dest.text()}", q
    return None, "", q


# ---- Phase 6: exhaustion and reversal (owner's approval, 8 December 2026: P6-D1 to P6-D6; design
# phase6_exhaustion_reversal_design_20261208.md): confirmed structure only, no predictive exhaustion (P6-D3) ----------

def _h4_at_destination(ctx: Any) -> Any:
    """The confirmed 4-hour journey while it is ARRIVED at its destination or REJECTED there (not yet continued), else
    None (X-1)."""
    h = getattr(ctx, "h4_journey", None) if ctx is not None else None
    if h is None or not getattr(h, "status", "") or h.direction not in (UP, DOWN):
        return None
    if h.status == ARRIVED and h.destination is not None:
        return h
    if h.status == REJECTED and h.rejected_at:
        # a rejection counts while the zone it was rejected at is not yet behind price (J-4's own rule: for a down
        # journey a zone is behind once price is at or below its bottom, for an up journey at or above its top); the
        # re-plan may redraw the destination lower or higher, so the rejected zone itself is read (P6-FAC-3, RB-6)
        price = getattr(ctx, "price", None)
        lo, hi = Decimal(str(h.rejected_at["low"])), Decimal(str(h.rejected_at["high"]))
        if price is not None and ((price <= lo) if h.direction == DOWN else (price >= hi)):
            return None
        return h
    return None


def exhaustion_admission(ctx: Any, group: str, direction: str, price: Decimal,
                         near_pips: Decimal) -> tuple[str | None, str]:
    """X-1 in admission (A-3 one level up): while the 4-hour journey is at its destination (arrived, or rejected and
    not continued), a continuation strategy in its direction waits until it continues through; a rejection strategy
    against it is positioned by Phase 4's band against that zone. Nothing in RANGING (the range rules decide), UNKNOWN
    or without a confirmed 4-hour journey."""
    r = getattr(ctx, "regime", None) if ctx is not None else None
    if r is None or r.regime in (RANGING, UNKNOWN):
        return None, ""
    h = _h4_at_destination(ctx)
    if h is None:
        return None, ""
    sell = direction == "sell"
    with_h4 = (not sell) == (h.direction == UP)
    if h.status == ARRIVED:
        z, how = h.destination, (f"the 4-hour {h.direction} journey is at its destination {h.destination.text()}"
                                 + (f" (test {h.destination_tests})" if h.destination_tests else ""))
    else:
        ra = h.rejected_at
        z = ZoneRef(Decimal(str(ra["low"])), Decimal(str(ra["high"])), ra["class"], "rejected zone")
        how = (f"the 4-hour {h.direction} journey was rejected at {plain(z.low)}-{plain(z.high)} "
               f"({ra['time_utc'][11:16]}, test {ra['test']})")
    if with_h4:
        if group == CONTINUATION:
            return (f"4-hour journey: {how}: continuation into the 4-hour journey's destination waits until it "
                    f"continues through it"), f"4-hour journey: {how}"
        return None, f"4-hour journey: {how} (a rejection strategy with it: the existing checks decide)"
    near = Decimal(near_pips) * ctx.points_per_pip
    fb = z.low - near if sell else z.high + near
    why, desc = _band(ctx, z, sell, price, how, fb, "the rejection line")
    return (None if why is None else _prefixed("4-hour journey: ", why)), f"4-hour journey: {desc}"


DEVELOPING_REVERSAL = "developing reversal"


def h4_premise(ctx: Any, direction: str) -> dict:
    """X-1 in management: what a journey trade records of the confirmed 4-hour journey at entry (its direction and
    whether it had already arrived), for a journey trade whose hourly journey has no destination."""
    h = getattr(ctx, "h4_journey", None) if ctx is not None else None
    side = DOWN if direction == "sell" else UP
    if h is None or not getattr(h, "status", "") or h.direction != side:
        return {}
    return {"h4": {"direction": h.direction, "destination": _zone_json(h.destination),
                   "arrived": h.status == ARRIVED, "arrived_before_entry": h.status == ARRIVED}}


def exhaustion_event(p: dict, ctx: Any) -> tuple[str | None, str, dict]:
    """Phase 6 in management, for a journey trade (read after M-2 to M-5 found nothing):
      X-1 a journey trade with no hourly destination takes the confirmed 4-hour journey's (its direction): arrival
          there gives ARRIVAL (M-2), its confirmed rejection there (after entry) REJECTION_EVENT (M-3);
      X-2 the hourly layer's developing reversal against it, after entry: DEVELOPING_REVERSAL, once (the trade
          manager moves the stop to break-even if the trade is in profit).
    (event or None, cause, premise updated)."""
    r = getattr(ctx, "regime", None) if ctx is not None else None
    if not p or p.get("done") or p.get("kind") != JOURNEY or r is None:
        return None, "", p
    q = dict(p)
    opened = q["read_candle_utc"]
    hourly = getattr(ctx, "hourly", None)
    if (not q.get("reversal_warned") and r.regime == REVERSAL_RISK and r.direction == q["journey"]
            and getattr(hourly, "state", "") == "developing reversal" and _after(r.since_utc, opened)):     # X-2
        q["reversal_warned"] = True
        return DEVELOPING_REVERSAL, f"the hourly layer's developing reversal against the {q['journey']} journey: " \
                                    f"{getattr(hourly, 'reason', '')}", q
    j = ctx.journey
    if q.get("destination") is not None or (j is not None and j.destination is not None):
        return None, "", q                                # the hourly destination decides (M-2, M-3)
    h = getattr(ctx, "h4_journey", None)
    if h is None or not getattr(h, "status", "") or h.direction != q["journey"]:
        return None, "", q
    x = dict(q.get("h4") or {"direction": h.direction, "arrived": False, "arrived_before_entry": False})
    ra = h.rejected_at
    if h.status == REJECTED and ra and ra.get("time_utc", "") > opened:                                   # M-3
        q["done"] = True
        return REJECTION_EVENT, (f"the 4-hour {h.direction} journey was rejected at {ra['class']} "
                                 f"{plain(Decimal(str(ra['low'])))}-{plain(Decimal(str(ra['high'])))} "
                                 f"({ra['time_utc'][11:16]}, test {ra['test']})"), q
    dest = h.destination
    old = _zone(x.get("destination"))
    if dest is not None and (old is None or dest.overlap(old.low, old.high) < 0):
        x["destination"], x["arrived"] = _zone_json(dest), False            # a new 4-hour destination
    elif dest is not None:
        x["destination"] = _zone_json(dest)
    q["h4"] = x
    if dest is not None and not x["arrived"] and h.status == ARRIVED:                                     # M-2
        x["arrived"] = True
        q["h4"] = x
        return ARRIVAL, (f"the 4-hour {h.direction} journey arrived at its destination {dest.text()}"
                         + (f" (test {h.destination_tests})" if h.destination_tests else "")
                         + " (no hourly destination)"), q
    return None, "", q

