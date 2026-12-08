"""The price journey: part of the Market Context (owner's approval, 8 December 2026: Phase 2 of the market intelligence
roadmap, reports repository phase2_price_journey_design_20261208.md, decisions P2-D1 to P2-D6).

On every finished 5-minute candle the context says, for the ACTIVE JOURNEY (the move price is making now, started and
ended by the hourly layer) and for the 4-HOUR JOURNEY it sits inside: where the move started (origin), which way and how
far it has come, the structural zone it is heading for (destination) and the 4-hour limit beyond which the larger
structure breaks, how far is left, whether price has arrived, and whether the journey continued through the
destination, was rejected there, paused, reversed or was invalidated. Every rule reuses an existing one; no number is
new:

  J-1 start      the hourly layer confirms a move (a breakout confirmed by 2 closes, an established trend, a developing
                 reversal). The same direction as the current journey RESUMES it (keeps its origin: a continuation);
                 the opposite direction ends it (REVERSED) and starts a new one.
  J-2 origin     the most extreme price against the journey's direction since the hourly layer last confirmed a move
                 the other way, from finished 5-minute candles, so it is known at once (not 4 hours later when the
                 hourly swing is confirmed). It never moves while the journey lives.
  J-3 distance   origin to the journey's extreme, in pips and ADR; then the retracement from the extreme.
  J-4 destination the planner's rule from price in the journey's direction: primary = the first Major zone not yet
                 behind price (ahead of it, or containing it), intermediate = the nearest Moderate or Major zone not yet
                 behind price, extended = the next Major after the primary; the STRUCTURAL LIMIT is the 4-hour
                 invalidation for a journey against the 4-hour direction. At each hourly re-plan the destination keeps
                 its identity while a redrawn Major zone overlaps it. No distance or ADR limit (FC-03).
  J-5 remaining  price to the primary destination's near and far edges and to the structural limit (0 at or inside).
  J-6 arrival    a finished 5-minute candle reaches the primary destination by the planner's touch rule (within 3 pips,
                 from the journey's side: planner/zones.py interacts). Each arrival is a test of that zone; a new test
                 needs a candle wholly clear of it first (planner/zones.py wholly_clear, as count_tests).
  J-7 continuation after arrival, 2 finished 5-minute closes in a row beyond the destination's far edge ([market_states]
                 persistence_candles): the zone is PASSED and the next Major becomes the primary destination.
  J-8 rejection  after arrival, 2 closes in a row back beyond its near edge, outside the 3-pip arrival distance:
                 REJECTED. A rejection does not end the journey; a return is a retest. (J-7 counts closes beyond the
                 far edge whether or not the journey was marked as arrived: price can cross a zone in one candle, or
                 after a rejection.)
  J-9 pause, reversal, invalidation  the hourly layer's stall (or a new range) PAUSES the journey; its false breakout
                 REJECTS the journey that breakout started or resumed (at the range boundary); an opposite confirmation
                 REVERSES it; a finished hourly close [planner] break_beyond_pips (3) beyond the origin INVALIDATES it.
  J-10 4-hour    the Phase 1 4-hour layer's move (STP's calculations, context only) with a destination, remaining travel
                 and arrival by the same rules.

DESTINATION TRACKING AND REPLAYS. Arrival, continuation and rejection need the zone map as it stood at each hourly
re-plan. The engine therefore tracks destinations from the CREATION of the journey that is live at the end of the
candles it steps (an earlier journey's destinations do not affect the current one), so a live run, a restart and a
replay give the same journey. The hourly re-plan is memoised per hour (stored candles never change).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

from prices.model import plain

UNDER_WAY, ARRIVED, REJECTED, PAUSED = "UNDER WAY", "ARRIVED", "REJECTED", "PAUSED"
REVERSED, INVALIDATED = "REVERSED", "INVALIDATED"
ENDED = (REVERSED, INVALIDATED)
UP, DOWN = "up", "down"
_CONFIRMING = ("emerging trend", "established up trend", "established down trend", "developing reversal")


def _uk(t: datetime | None) -> str:
    from prices.model import UK
    return "" if t is None else t.astimezone(UK).strftime("%a %H:%M")


@dataclass(frozen=True)
class ZoneRef:
    low: Decimal
    high: Decimal
    klass: str
    reference: str

    def text(self) -> str:
        return f"{self.klass} {plain(self.low)}-{plain(self.high)}" + (f" ({self.reference})" if self.reference else "")

    def overlap(self, low: Decimal, high: Decimal) -> Decimal:
        return min(self.high, high) - max(self.low, low)


def zone_of(b: Any) -> ZoneRef:
    return ZoneRef(b.low, b.high, b.klass, getattr(b, "reference", ""))


@dataclass
class Journey:
    """The active journey's working state (the engine's; the context carries a frozen JourneyLayer)."""
    direction: str
    started_utc: datetime
    how: str
    origin: Decimal
    origin_utc: datetime
    extreme: Decimal
    extreme_utc: datetime
    status: str = UNDER_WAY
    resumed_utc: datetime | None = None
    retrace_to: Decimal | None = None           # the furthest price back from the extreme since it was made
    tracked: bool = False                       # destinations tracked since the journey's creation
    destination: ZoneRef | None = None
    destination_mark: datetime | None = None    # the hourly re-plan the destination's edges come from
    tests: int = 0
    armed: bool = True                          # a new arrival counts (a candle wholly clear of the zone since)
    at_destination: bool = False
    beyond_far: int = 0
    beyond_near: int = 0
    passed: list = field(default_factory=list)  # (ZoneRef, candle start)
    rejected_at: dict | None = None
    reason: str = ""
    changed_utc: datetime | None = None
    ended_utc: datetime | None = None

    @property
    def up(self) -> bool:
        return self.direction == UP

    @property
    def live(self) -> bool:
        return self.status not in ENDED


class JourneyTracker:
    """Steps the active journey one finished 5-minute candle at a time (J-1 to J-9)."""

    def __init__(self, settings: Any):
        self.s = settings
        self.ppp = Decimal(settings.market.points_per_pip)
        self.near = Decimal(settings.rejection.near_level_within_pips) * self.ppp
        self.beyond = Decimal(settings.planner.break_beyond_pips) * self.ppp
        self.need = settings.market_states.persistence_candles
        self.journey: Journey | None = None
        self.low_since_down: tuple[Decimal, datetime] | None = None   # lowest since the last confirmed down move
        self.high_since_up: tuple[Decimal, datetime] | None = None    # highest since the last confirmed up move
        self.events: list[tuple[datetime, dict]] = []

    # ---- helpers ---------------------------------------------------------------------------------------------------

    def _pips(self, points: Decimal) -> Decimal:
        return (points / self.ppp).quantize(Decimal("0.1"))

    def _emit(self, t: datetime, kind: str, detail: str) -> None:
        j = self.journey
        if j is not None:
            j.reason, j.changed_utc = detail, t
        self.events.append((t, {"layer": "journey", "kind": kind, "detail": detail}))

    def take_events(self) -> list[tuple[datetime, dict]]:
        out, self.events = self.events, []
        return out

    # ---- J-1, J-2, J-3, J-9: driven by the hourly layer ----------------------------------------------------------------

    def step(self, t: datetime, end: datetime, high: Decimal, low: Decimal, close: Decimal, before: tuple[str, str],
             after: tuple[str, str], reason: str, hour_close: bool, higher: Any = None, track_new: bool = True) -> None:
        """One candle. `before`/`after`: the hourly layer's (state, direction) around it; `reason` its reason after;
        `hour_close`: this candle closes an hourly candle; `higher`: the hourly re-plan (Higher) at the candle's end,
        needed only while destinations are tracked; `track_new`: a journey created on this candle tracks destinations."""
        lo = self.low_since_down
        self.low_since_down = (low, t) if lo is None or low < lo[0] else lo
        hi = self.high_since_up
        self.high_since_up = (high, t) if hi is None or high > hi[0] else hi
        j = self.journey
        confirmed = after[1] if after[0] in _CONFIRMING and after[1] in (UP, DOWN) and not (
            before[0] in _CONFIRMING and before[1] == after[1]) else None
        if confirmed:
            self._confirm(t, confirmed, after, reason, high, low, track_new)
            if confirmed == UP:
                self.high_since_up = (high, t)
            else:
                self.low_since_down = (low, t)
        elif j is not None and j.live and after[0] == "ranging" and before[0] in _CONFIRMING and before[1] == j.direction:
            if reason.startswith("FALSE BREAKOUT"):
                j.status = REJECTED              # at the range boundary; the destination's own outcome still follows
                self._emit(t, "journey rejected", f"the {j.direction} journey's breakout failed: {reason}")
            else:
                j.status = PAUSED
                self._emit(t, "journey paused", f"the {j.direction} journey paused: {reason}")
        j = self.journey
        if j is None or not j.live:
            return
        # J-3: extreme and retracement
        if (high > j.extreme) if j.up else (low < j.extreme):
            j.extreme, j.extreme_utc, j.retrace_to = (high if j.up else low), t, None
        else:
            back = low if j.up else high
            if j.retrace_to is None or ((back < j.retrace_to) if j.up else (back > j.retrace_to)):
                j.retrace_to = back
        # J-9: invalidation by a finished hourly close beyond the origin
        if hour_close and ((close <= j.origin - self.beyond) if j.up else (close >= j.origin + self.beyond)):
            j.status, j.ended_utc = INVALIDATED, t
            j.at_destination = False
            self._emit(t, "journey invalidated", f"the {j.direction} journey is invalidated: an hourly close at "
                       f"{plain(close)}, {self.s.planner.break_beyond_pips} pips or more beyond its origin {plain(j.origin)}")
            return
        if j.tracked and higher is not None:
            self._destination(t, high, low, close, higher() if callable(higher) else higher)

    def _confirm(self, t: datetime, d: str, after: tuple[str, str], reason: str, high: Decimal, low: Decimal,
                 track_new: bool) -> None:
        j = self.journey
        how = f"hourly {after[0]} ({after[1]}): {reason}"
        if j is not None and j.live and j.direction == d:
            j.resumed_utc = t
            j.status = ARRIVED if j.at_destination else UNDER_WAY
            self._emit(t, "journey resumed", f"the {d} journey resumed (a continuation; origin {plain(j.origin)} kept): {how}")
            return
        if j is not None and j.live:
            j.status, j.ended_utc = REVERSED, t
            j.at_destination = False
            self._emit(t, "journey reversed", f"the {j.direction} journey ended: the hourly layer confirmed a move {d}")
        src = self.low_since_down if d == UP else self.high_since_up
        origin, origin_t = src if src is not None else ((low, t) if d == UP else (high, t))
        ext = high if d == UP else low
        self.journey = Journey(d, t, how, origin, origin_t, ext, t, tracked=track_new)
        self._emit(t, "journey started", f"{d} journey started from the origin {plain(origin)} ({_uk(origin_t)}): {how}")

    # ---- J-4 to J-8: destinations ----------------------------------------------------------------------------------

    def _majors_ahead(self, close: Decimal, higher: Any) -> list[ZoneRef]:
        j = self.journey
        out = []
        for b in higher.barriers:
            if b.klass != "Major":
                continue
            if any(p.overlap(b.low, b.high) >= 0 for p, _ in j.passed):
                continue
            if (b.high > close) if j.up else (b.low < close):        # not yet behind price
                out.append(zone_of(b))
        return sorted(out, key=lambda z: z.low if j.up else -z.high)

    def _choose(self, t: datetime, close: Decimal, higher: Any, why: str) -> None:
        j = self.journey
        ahead = self._majors_ahead(close, higher)
        j.destination = ahead[0] if ahead else None
        j.destination_mark = higher.at
        j.tests, j.armed, j.at_destination, j.beyond_far, j.beyond_near = 0, True, False, 0, 0
        was_arrived = j.status == ARRIVED
        if was_arrived:
            j.status = UNDER_WAY                          # the zone it had arrived at is no longer in the map
        if j.destination is not None:
            self._emit(t, "destination", f"the {j.direction} journey's primary destination: {j.destination.text()} ({why})")
        elif was_arrived:                                 # explained, like every journey change (P2-FAC-8)
            self._emit(t, "destination", f"the {j.direction} journey's destination left the Major zones at the hourly "
                                         f"re-plan; no Major destination in the map")

    def _destination(self, t: datetime, high: Decimal, low: Decimal, close: Decimal, higher: Any) -> None:
        from planner.zones import interacts, wholly_clear
        j = self.journey
        if j.destination is not None and j.destination_mark != higher.at:
            # the hourly re-plan redrew the map: the destination keeps its identity while a Major zone overlaps it
            best = max((b for b in higher.barriers if b.klass == "Major" and j.destination.overlap(b.low, b.high) >= 0),
                       key=lambda b: j.destination.overlap(b.low, b.high), default=None)
            if best is not None:
                j.destination, j.destination_mark = zone_of(best), higher.at
            else:
                j.destination = None
        if j.destination is None:
            self._choose(t, close, higher, "the first Major zone not yet behind price")
        z = j.destination
        if z is None:
            return
        candle = _Candle(self.s.chart.price, high, low)
        if not j.armed and wholly_clear(self.s, candle, z.low, z.high):
            j.armed = True
        if j.armed and interacts(self.s, candle, z.low, z.high, from_below=j.up):
            j.tests += 1
            j.armed, j.at_destination, j.beyond_far, j.beyond_near = False, True, 0, 0
            j.status = ARRIVED
            self._emit(t, "arrived", f"the {j.direction} journey arrived at its destination {z.text()}"
                       + (f" (test {j.tests})" if j.tests > 1 else "")
                       + f": the candle reached {plain(high if j.up else low)}, within "
                       f"{self.s.rejection.near_level_within_pips} pips")
        far = (close > z.high) if j.up else (close < z.low)
        # back outside the arrival distance on the side the journey came from (a touch from just short of the zone
        # followed by closes still just short of it is not yet a rejection)
        near = (close < z.low - self.near) if j.up else (close > z.high + self.near)
        j.beyond_far = j.beyond_far + 1 if far else 0
        j.beyond_near = j.beyond_near + 1 if near and j.at_destination else 0
        if j.beyond_far >= self.need:                    # through it (also when price crossed it without a touch)
            j.passed.append((z, t))
            j.status, j.at_destination = UNDER_WAY, False
            self._emit(t, "continued through", f"the {j.direction} journey continued through {z.text()}: "
                       f"{self.need} closes beyond its {'top' if j.up else 'bottom'} {plain(z.high if j.up else z.low)}")
            self._choose(t, close, higher, f"the next Major zone after {plain(z.low)}-{plain(z.high)}")
            if j.destination is not None and interacts(self.s, candle, j.destination.low, j.destination.high,
                                                       from_below=j.up):
                j.tests, j.armed, j.at_destination, j.status = 1, False, True, ARRIVED
                self._emit(t, "arrived", f"the {j.direction} journey arrived at its destination {j.destination.text()}")
        elif j.beyond_near >= self.need:
            j.status, j.at_destination = REJECTED, False
            j.rejected_at = {"low": float(z.low), "high": float(z.high), "class": z.klass, "test": j.tests,
                             "time_utc": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "extreme": float(j.extreme)}
            self._emit(t, "rejected at destination", f"the {j.direction} journey was rejected at {z.text()}"
                       + (f" (test {j.tests})" if j.tests > 1 else "")
                       + f": {self.need} closes back {'below' if j.up else 'above'} {plain(z.low if j.up else z.high)}; "
                       f"extreme {plain(j.extreme)}")


class _Candle:
    """The planner's touch rules read a candle's high and low on the chart side only."""

    def __init__(self, side: str, high: Decimal, low: Decimal):
        setattr(self, f"{side}_high", high)
        setattr(self, f"{side}_low", low)


def creation_index(tracker: JourneyTracker, steps: list[tuple]) -> int:
    """The index in `steps` of the creation of the journey live after them (len(steps) if none is created among them:
    the journey already there, if any, carries on as it is). Worked out on a copy, structure only."""
    probe = copy.copy(tracker)                          # the settings are shared; the journey is copied
    probe.journey = copy.deepcopy(tracker.journey)
    probe.events = []
    k = len(steps)
    for i, s in enumerate(steps):
        before = probe.journey
        probe.step(*s, higher=None, track_new=False)
        if probe.journey is not before:
            k = i
    return k


# ---- the frozen views the context carries ----------------------------------------------------------------------------

@dataclass(frozen=True)
class JourneyLayer:
    direction: str
    status: str
    live: bool
    started_utc: datetime
    resumed_utc: datetime | None
    how: str
    origin: Decimal
    origin_utc: datetime
    extreme: Decimal
    extreme_utc: datetime
    travelled_pips: Decimal
    travelled_adr: Decimal | None
    retracement_pips: Decimal | None
    retracement_share: Decimal | None
    relation_to_h4: str                      # with, against, none
    structural_limit: Decimal | None         # the 4-hour invalidation, for a journey against the 4-hour direction
    destination: ZoneRef | None              # primary
    destination_tests: int
    at_destination: bool
    intermediate: ZoneRef | None
    extended: ZoneRef | None
    passed: tuple[ZoneRef, ...]
    rejected_at: dict | None
    remaining_near_pips: Decimal | None
    remaining_far_pips: Decimal | None
    remaining_limit_pips: Decimal | None
    remaining_near_adr: Decimal | None
    tracked: bool
    reason: str
    changed_utc: datetime | None

    def describe(self) -> str:
        bits = [f"{self.direction} journey {self.status} from {plain(self.origin)} ({_uk(self.origin_utc)}), "
                f"{plain(self.travelled_pips)} pips" + (f" ({plain(self.travelled_adr)} ADR)" if self.travelled_adr else "")
                + f" to {plain(self.extreme)}"]
        if self.destination is not None:
            bits.append(f"destination {self.destination.text()}" + (f", test {self.destination_tests}"
                                                                     if self.destination_tests else "")
                        + ("" if self.remaining_near_pips is None else f", {plain(self.remaining_near_pips)} pips away"))
        elif self.live and self.tracked:
            bits.append("no Major destination in the map")
        if self.structural_limit is not None:
            bits.append(f"4-hour limit {plain(self.structural_limit)}"
                        + ("" if self.remaining_limit_pips is None else f" ({plain(self.remaining_limit_pips)} pips)"))
        return "; ".join(bits)


@dataclass(frozen=True)
class H4JourneyLayer:
    direction: str                           # up / down / none
    origin: Decimal | None
    origin_text: str | None
    extreme: Decimal | None
    travelled_pips: Decimal | None
    travelled_adr: Decimal | None
    condition: str
    invalidation: Decimal | None
    destination: ZoneRef | None
    remaining_near_pips: Decimal | None
    remaining_far_pips: Decimal | None
    arrived: bool
    # REGIME_EXHAUSTION (Phase 6, X-1): the confirmed events (J-6 to J-8, as the hourly journey's); "" while off
    status: str = ""                         # UNDER WAY / ARRIVED / REJECTED
    destination_tests: int = 0
    rejected_at: dict | None = None
    passed: tuple = ()

    @property
    def confirmed(self) -> bool:
        return self.status != ""

    def describe(self) -> str:
        if self.direction == "none":
            return f"no 4-hour journey ({self.condition})"
        return (f"4-hour {self.direction} journey from {plain(self.origin) if self.origin is not None else '?'}"
                + (f", {plain(self.travelled_pips)} pips" if self.travelled_pips is not None else "")
                + f", {self.condition}"
                + (f"; destination {self.destination.text()}" if self.destination else "; no Major destination in the map")
                + (" (arrived)" if self.arrived else "")
                + (f" [{self.status}" + (f", test {self.destination_tests}" if self.destination_tests else "") + "]"
                   if self.status else ""))


def _ahead(barriers: Any, price: Decimal, up: bool, classes: tuple[str, ...]) -> list[ZoneRef]:
    zs = [zone_of(b) for b in barriers if b.klass in classes and ((b.high > price) if up else (b.low < price))]
    return sorted(zs, key=lambda z: z.low if up else -z.high)


def journey_layer(settings: Any, j: Journey | None, higher: Any, price: Decimal | None) -> JourneyLayer | None:
    if j is None or higher is None:
        return None
    ppp = Decimal(settings.market.points_per_pip)
    pips = lambda x: None if x is None else (abs(x) / ppp).quantize(Decimal("0.1"))  # noqa: E731
    adr = higher.daily.adr
    travelled = abs(j.extreme - j.origin)
    retr = None if j.retrace_to is None else abs(j.extreme - j.retrace_to)
    h4d = {"BULLISH": UP, "BEARISH": DOWN}.get(higher.h4.direction)
    relation = "none" if h4d is None else ("with" if h4d == j.direction else "against")
    limit = higher.h4.invalidation if relation == "against" else None
    up = j.up
    z = j.destination
    near = far = lim = None
    if price is not None:
        if z is not None:
            near = max(Decimal(0), (z.low - price) if up else (price - z.high))
            far = max(Decimal(0), (z.high - price) if up else (price - z.low))
        if limit is not None:
            lim = max(Decimal(0), (limit - price) if up else (price - limit))
    inter = ext = None
    if price is not None:
        ahead_any = [x for x in _ahead(higher.barriers, price, up, ("Major", "Moderate"))
                     if not any(p.overlap(x.low, x.high) >= 0 for p, _ in j.passed)]
        inter = ahead_any[0] if ahead_any else None
        if z is not None:
            majors = [x for x in _ahead(higher.barriers, price, up, ("Major",))
                      if (x.low > z.high if up else x.high < z.low)]
            ext = majors[0] if majors else None
    return JourneyLayer(
        j.direction, j.status, j.live, j.started_utc, j.resumed_utc, j.how, j.origin, j.origin_utc, j.extreme,
        j.extreme_utc, pips(travelled), (travelled / adr).quantize(Decimal("0.01")) if adr else None, pips(retr),
        (retr / travelled).quantize(Decimal("0.01")) if retr is not None and travelled else None, relation, limit,
        z, j.tests, j.at_destination, inter, ext, tuple(p for p, _ in j.passed), j.rejected_at, pips(near), pips(far),
        pips(lim), (near / adr).quantize(Decimal("0.01")) if near is not None and adr else None, j.tracked, j.reason,
        j.changed_utc)


def h4_journey_layer(settings: Any, higher: Any, price: Decimal | None, last: Any) -> H4JourneyLayer | None:
    if higher is None:
        return None
    from planner.zones import interacts
    h = higher.h4
    d = {"BULLISH": UP, "BEARISH": DOWN}.get(h.direction, "none")
    ppp = Decimal(settings.market.points_per_pip)
    pips = lambda x: None if x is None else (abs(x) / ppp).quantize(Decimal("0.1"))  # noqa: E731
    if d == "none":
        return H4JourneyLayer("none", None, None, None, None, None, h.condition, None, None, None, None, False)
    origin = h.last_swing_low if d == UP else h.last_swing_high
    z = near = far = None
    arrived = False
    if price is not None:
        ahead = [x for x in _ahead(higher.barriers, price, d == UP, ("Major",))
                 if (x.low > price if d == UP else x.high < price)]       # wholly ahead (the planner's rule)
        z = ahead[0] if ahead else None
        if z is not None:
            near = max(Decimal(0), (z.low - price) if d == UP else (price - z.high))
            far = max(Decimal(0), (z.high - price) if d == UP else (price - z.low))
            arrived = last is not None and interacts(settings, last, z.low, z.high, from_below=d == UP)
    return H4JourneyLayer(d, origin, h.move_start, h.move_extreme, h.move_pips, h.move_adr, h.condition, h.invalidation,
                          z, pips(near), pips(far), arrived)


# ---- Phase 6, X-1: the 4-hour journey's confirmed events (owner's approval, 8 December 2026: P6-D1, P6-D5; design
# phase6_exhaustion_reversal_design_20261208.md section 4) ----------------------------------------------------------------

class H4JourneyTracker(JourneyTracker):
    """The 4-hour journey given the hourly journey's own confirmation rules, with no number new: arrival (J-6, the
    planner's 3-pip touch from the journey's side, each a test, re-armed by a candle wholly clear of the zone),
    continuation (J-7, 2 closes beyond the far edge; the next Major zone becomes the destination) and rejection (J-8,
    2 closes back beyond the near edge, outside the 3-pip distance), on the same code path (_destination). Its
    direction and origin still come from the 4-hour layer (STP's swing calculations, context only); its condition class
    is not read. A new 4-hour direction starts a new journey. Stepped on every finished 5-minute candle from the
    context's anchor, so a live run, a restart and a replay agree. Behind REGIME_EXHAUSTION only."""

    def step4(self, t: datetime, high: Decimal, low: Decimal, close: Decimal, higher: Any) -> None:
        h = higher.h4
        d = {"BULLISH": UP, "BEARISH": DOWN}.get(getattr(h, "direction", None))
        j = self.journey
        if d is None:
            self.journey = None
            return
        if j is None or j.direction != d:
            origin = (h.last_swing_low if d == UP else h.last_swing_high) or (low if d == UP else high)
            self.journey = Journey(d, t, f"4-hour {h.direction}", origin, t, high if d == UP else low, t, tracked=True)
            j = self.journey
        if (high > j.extreme) if j.up else (low < j.extreme):
            j.extreme, j.extreme_utc = (high if j.up else low), t
        self._destination(t, high, low, close, higher)

    def _emit(self, t: datetime, kind: str, detail: str) -> None:
        j = self.journey
        if j is not None:
            detail = detail.replace(f"the {j.direction} journey", f"the {j.direction} 4-hour journey", 1)
            j.reason, j.changed_utc = detail, t
        self.events.append((t, {"layer": "4-hour journey", "kind": kind, "detail": detail}))


def h4_confirmed(layer: H4JourneyLayer | None, tracker: H4JourneyTracker | None) -> H4JourneyLayer | None:
    """The 4-hour journey layer with the tracker's confirmed destination, arrival, tests, rejection and passed zones
    in place of the per-candle reading (X-1)."""
    if layer is None or tracker is None:
        return layer
    j = tracker.journey
    if j is None or j.direction != layer.direction:
        return layer
    import dataclasses
    return dataclasses.replace(layer, destination=j.destination, arrived=j.at_destination, status=j.status,
                               destination_tests=j.tests, rejected_at=j.rejected_at,
                               passed=tuple(z for z, _ in j.passed))

