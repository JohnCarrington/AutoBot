"""The Market Context: the Market Analyser's layered, persistent view of the market (owner's approval, 8 December 2026;
Phase 1 of the market intelligence roadmap, reports repository phase1_market_context_timeframes_20261208.md, decisions
P1-D1 to P1-D6; P1-D7 is the owner's housekeeping).

It is the FOUNDATION the later phases use in trading decisions (owner, 8 December 2026: "not another standalone
research recorder"). Trading code reads it through current() (live) or context_at() (replays and tests); both give
the same MarketContext for the same moment. While Phase 1 is being built and tested it runs behind the switch
MARKET_CONTEXT (off if left out): with the switch on, the price service works it out after the market states on
every new 5-minute candle, BEFORE the trading engine takes the candle, publishes it (current()) and records it. In
Phase 1 no trading decision reads it yet: strategy admission (Phase 4) and trade management (Phase 5) will.

THE LAYERS (each answers one question; a higher layer gives context, a lower one timing; a lower layer changes a
higher one only through that layer's own confirmation rule, never by a 5-minute reading):
  daily     WHERE ARE WE? The daily swing structure (planner/structure.py, 110-pip daily swings), price against the
            previous day's and week's ranges, the ADR and how much of it today has used, the day's exception
            directions (analyser/day_direction.py).
  4-hour    WHICH WAY IS THE JOURNEY GOING, AND HOW FAR ALONG? STP's own direction and condition calculations
            (planner/assess.py direction, condition; planner/structure.py dominant_structure), READ AS CONTEXT ONLY:
            STP's opportunities, lifecycle and trades are never read or changed, and STP gains no authority
            (STP_AUTHORISES_ENTRIES and the alignment check are not used). The current move (start, extreme, size in
            pips and ADR) and the structural invalidation.
  hourly    TRENDING OR RANGING, BETWEEN WHICH BOUNDARIES? analyser/context_hourly.py (the recorder's classifier with
            H-1 to H-3).
  5-minute  WHAT IS PRICE DOING WITHIN THAT STRUCTURE? The analyser's own five states, copied, never recalculated.
  barriers  The nearest Major and Moderate structural zones above and below price, from the planner's zone map
            (planner/zones.py), with the distance in pips and as a share of the ADR.
  journey   WHERE DID THIS MOVE START, WHERE IS IT GOING, AND WHAT HAPPENED THERE? (Phase 2, owner's approval of
            8 December 2026, P2-D1 to P2-D6: analyser/journey.py.) The active journey's origin, direction, distance,
            destination, the 4-hour structural limit, remaining travel, arrival, continuation, rejection, pause,
            reversal and invalidation; and the 4-hour journey it sits inside.
  regime    WHAT KIND OF MARKET IS THIS, AND WHAT CHANGED IT? (Phase 3, owner's approval of 8 December 2026, P3-D1 to
            P3-D5 and the ranging-market requirements PD-09: analyser/regime.py.) TREND, EMERGING, AT BARRIER,
            REVERSAL RISK, CORRECTION, RANGING or UNKNOWN, from the hourly layer and the journey, changed only by their
            confirmations; in RANGING the boundaries, position, edge zones and the latest test or rejection at an edge.
            The analyser's 5-minute state is published beside it as timing and never changes it.
The tick is execution only and is not part of the context.

TIMING AND KNOWN-AT-TIME. The daily, 4-hour and barrier layers are worked out as at the end of the last finished
hourly candle (so they change only when an hourly candle finishes); the barrier distances, today's range and the
hourly layer move with every finished 5-minute candle. Only finished candles and swings already known are used.

PERSISTENCE. The hourly layer is not reset at the weekly open: it is always worked out from the open of the PREVIOUS
trading week (the anchor), one finished 5-minute candle at a time, so a restart, a replay and a run that never
stopped give the same layer, and the weekend never wipes it. The daily, 4-hour and barrier layers are functions of
the stored candles at their time, so they persist by construction. The 5-minute layer is the analyser's, which keeps
its own weekly start (unchanged).

RECORDS (market_context.folder/<PAIR>/): current.json (the latest context), context_changes.jsonl (append only: each
change of a layer, with its reason, "provenance" LIVE or RECONSTRUCTED and "recorded_utc"), daily/<UK date>.md (the
daily review). Never contacts the broker; reads the candle store, the levels and the news calendar only.
"""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

from analyser.context_hourly import HourlyClassifier, HourlyView
from analyser.journey import (DOWN, UP, H4JourneyLayer, H4JourneyTracker, JourneyLayer, JourneyTracker,
                              creation_index, h4_confirmed, h4_journey_layer, journey_layer)
from analyser.regime import RANGING, RegimeLayer, RegimeTracker, cause_of, classify, regime_layer
from analyser.features import compute
from analyser.indicators import last_candles
from analyser.states import StateMachine
from prices.calendar import Boundaries, MarketHours
from prices.model import UK, plain
from prices.store import CandleStore

UTC = timezone.utc
FIVE = timedelta(minutes=5)
LIVE_WITHIN = timedelta(minutes=15)
FEATURE_WINDOW = 300            # 5-minute candles before each new one for the window-based compression reading
BARRIERS_EACH_SIDE = 3
BARRIER_CLASSES = ("Major", "Moderate")
HIGHER_MEMO_SIZE = 3000         # hourly re-plans kept in memory (about four months of trading hours)
_HIGHER_MEMO: dict[tuple, "Higher"] = {}
log = logging.getLogger("autobot.analyser.context")


def switched_on(settings: Any) -> bool:
    return bool(getattr(getattr(settings, "switches", None), "market_context", False))


def _iso(t: datetime | None) -> str | None:
    return None if t is None else t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _num(x: Any) -> Any:
    if isinstance(x, Decimal):
        return float(x)
    if isinstance(x, datetime):
        return _iso(x)
    if isinstance(x, (list, tuple)):
        return [_num(v) for v in x]
    if isinstance(x, dict):
        return {k: _num(v) for k, v in x.items()}
    return x


# ---- the layers ------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Barrier:
    low: Decimal
    high: Decimal
    klass: str                       # Major or Moderate
    families: tuple[str, ...]
    reference: str                   # the zone's most significant level
    levels: tuple[str, ...]          # every level in it, described
    daily_or_weekly: bool

    def distance(self, price: Decimal) -> Decimal:
        """Points from price to the zone's near edge (0 inside it)."""
        if price < self.low:
            return self.low - price
        if price > self.high:
            return price - self.high
        return Decimal(0)


@dataclass(frozen=True)
class DailyLayer:
    known_utc: datetime
    structure: str                   # up, down or mixed (daily swings)
    structure_why: str
    broken: str | None               # a confirmed daily close beyond the last swing: "up" / "down"
    previous_day_high: Decimal | None
    previous_day_low: Decimal | None
    previous_week_high: Decimal | None
    previous_week_low: Decimal | None
    adr: Decimal | None              # points
    directions: dict                 # the day's exception directions: news, trend_day, monday (buy / sell / None)


@dataclass(frozen=True)
class H4Layer:
    known_utc: datetime
    direction: str                   # BEARISH, BULLISH, TRANSITIONAL, NEUTRAL
    direction_evidence: tuple[str, ...]
    condition: str                   # STP's condition classes (CONTINUATION, CORRECTION_ACTIVE, ...)
    condition_evidence: tuple[str, ...]
    move_start: str | None           # the current move's start (the last opposite 4-hour swing)
    move_extreme: Decimal | None
    move_pips: Decimal | None
    move_adr: Decimal | None
    invalidation: Decimal | None     # a 4-hour close at or beyond this breaks the structure
    invalidation_text: str | None
    last_swing_high: Decimal | None
    last_swing_low: Decimal | None


@dataclass(frozen=True)
class HourlyLayer:
    state: str                       # established up / down trend, temporary correction, developing reversal,
    direction: str                   # emerging trend, ranging, not enough structure; up / down / none
    trend: str | None
    upper: Decimal | None
    lower: Decimal | None
    boundary: Decimal | None
    since_utc: datetime | None
    reason: str
    consolidation: bool
    failed_extremes: tuple[dict, ...]


@dataclass(frozen=True)
class M5Layer:
    state: str | None
    direction: str | None
    trend_type: str | None
    since_utc: datetime | None


@dataclass(frozen=True)
class Higher:
    """The layers worked out as at the end of the last finished hourly candle."""
    at: datetime
    daily: DailyLayer
    h4: H4Layer
    barriers: tuple[Barrier, ...]
    warnings: tuple[str, ...]
    price: Decimal | None = None             # the close at `at` (the barriers' reference for the change journal)


@dataclass(frozen=True)
class SessionRead:
    name: str
    start: datetime
    open: Decimal | None
    high: Decimal
    low: Decimal

    def travelled(self, direction: str, ppp: Decimal) -> Decimal | None:
        if self.open is None:
            return None
        return ((self.high - self.open) if direction == "buy" else (self.open - self.low)) / ppp


def session_start(t: datetime) -> tuple[str, datetime]:
    local = t.astimezone(UK)
    hour = next((h for h in (14, 10, 6, 0) if local.hour >= h))
    name = {14: "New York", 10: "London", 6: "early London", 0: "overnight"}[hour]
    return name, local.replace(hour=hour, minute=0, second=0, microsecond=0).astimezone(UTC)


@dataclass(frozen=True)
class MarketContext:
    pair: str
    as_of: datetime
    candle_utc: datetime | None              # start of the last finished 5-minute candle used
    price: Decimal | None                    # its close (sell)
    points_per_pip: Decimal
    daily: DailyLayer
    today_high: Decimal | None
    today_low: Decimal | None
    h4: H4Layer
    hourly: HourlyLayer
    m5: M5Layer
    barriers: tuple[Barrier, ...]
    warnings: tuple[str, ...] = ()
    barrier_reference_price: Decimal | None = None   # the price at the last hourly re-plan
    journey: JourneyLayer | None = None              # Phase 2: the active journey
    h4_journey: H4JourneyLayer | None = None         # Phase 2: the 4-hour journey it sits inside
    regime: RegimeLayer | None = None                # Phase 3: the market regime, with the 5-minute state as timing

    session: SessionRead | None = None
    upcoming_news: tuple[dict, ...] = ()

    # ---- what the later phases ask -------------------------------------------------------------------------------

    def pips(self, points: Decimal | None) -> Decimal | None:
        return None if points is None else (points / self.points_per_pip).quantize(Decimal("0.1"))

    def barriers_above(self) -> list[Barrier]:
        if self.price is None:
            return []
        return sorted((b for b in self.barriers if b.low > self.price), key=lambda b: b.low)

    def barriers_below(self) -> list[Barrier]:
        if self.price is None:
            return []
        return sorted((b for b in self.barriers if b.high < self.price), key=lambda b: -b.high)

    def barriers_inside(self) -> list[Barrier]:
        if self.price is None:
            return []
        return [b for b in self.barriers if b.low <= self.price <= b.high]

    def nearest_barrier(self, direction: str) -> Barrier | None:
        """The nearest barrier in a trade's way: "buy" (above) or "sell" (below); one containing price counts."""
        inside = self.barriers_inside()
        if inside:
            return inside[0]
        ahead = self.barriers_above() if direction == "buy" else self.barriers_below()
        return ahead[0] if ahead else None

    def room(self, direction: str) -> Decimal | None:
        """Pips from price to the nearest barrier in a trade's way (0 inside one); None with no barrier known."""
        b = self.nearest_barrier(direction)
        return None if b is None or self.price is None else self.pips(b.distance(self.price))

    def h4_relation(self, direction: str) -> str:
        """"with", "against" or "none": a "buy" / "sell" against the 4-hour direction."""
        if self.h4.direction not in ("BEARISH", "BULLISH"):
            return "none"
        return "with" if (self.h4.direction == "BULLISH") == (direction == "buy") else "against"

    # ---- the price journey (Phase 2) -------------------------------------------------------------------------------

    def journey_for(self, direction: str) -> JourneyLayer | None:
        """The live active journey if it goes the way of a "buy" (up) or a "sell" (down); otherwise None."""
        j = self.journey
        want = UP if direction == "buy" else DOWN
        return j if j is not None and j.live and j.direction == want else None

    def remaining(self, direction: str) -> Decimal | None:
        """Pips left to the journey's primary destination for a trade with it (0 at or inside it); None when the
        journey goes the other way, has ended, or has no destination in the map."""
        j = self.journey_for(direction)
        return None if j is None else j.remaining_near_pips

    def at_destination(self) -> bool:
        j = self.journey
        return bool(j is not None and j.live and j.at_destination)

    def rejected_at(self) -> dict | None:
        """The zone the live journey was last rejected at (low, high, class, test, time, extreme), if any."""
        j = self.journey
        return j.rejected_at if j is not None and j.live else None

    def passed_destinations(self) -> tuple:
        return () if self.journey is None else self.journey.passed

    def today_adr_share(self) -> Decimal | None:
        if self.today_high is None or self.today_low is None or not self.daily.adr:
            return None
        return ((self.today_high - self.today_low) / self.daily.adr).quantize(Decimal("0.01"))

    def hourly_position(self) -> int | None:
        """Where price is in the hourly range, 0 (bottom) to 100 (top); None outside or without one."""
        h = self.hourly
        if self.price is None or h.upper is None or h.lower is None or h.upper <= h.lower:
            return None
        if not h.lower <= self.price <= h.upper:
            return None
        return int((self.price - h.lower) / (h.upper - h.lower) * 100)

    def confirmed_rejection(self, direction: str, since: datetime | None = None) -> str | None:
        """Only a current confirmed rejection in the direction of travel, never arrival alone."""
        want = UP if direction == "buy" else DOWN
        for j in (self.journey, self.h4_journey):
            if j is None or j.direction != want or j.status != "REJECTED":
                continue
            if hasattr(j, "live") and not j.live:
                continue
            r = j.rejected_at
            if not r or not r.get("time_utc"):
                continue
            stamp = datetime.fromisoformat(r["time_utc"].replace("Z", "+00:00"))
            if stamp > self.as_of or (since is not None and stamp < since):
                continue
            resumed = getattr(j, "resumed_utc", None)
            if resumed is not None and resumed > stamp:
                continue
            return f"confirmed rejection at structural zone {r['low']}–{r['high']}"
        return None

    def read(self, state: Any, direction: str, price: Decimal) -> dict:
        """Decision facts at a candidate's price. Higher timeframes describe its journey, not a compulsory alignment."""
        forward = sorted((b for b in self.barriers if b.high >= price), key=lambda b: b.low) if direction == "buy" else sorted((b for b in self.barriers if b.low <= price), key=lambda b: -b.high)
        destination = forward[0] if forward else None
        session = self.session
        session_name, session_at = session_start(self.as_of)
        distance = session.travelled(direction, self.points_per_pip) if session and session.start == session_at else None
        return {"daily": self.daily.structure, "h4": self.h4.direction, "hourly": self.hourly.state,
                "hourly_direction": self.hourly.direction, "m5": state.state, "m5_direction": state.direction,
                "h4_relation": self.h4_relation(direction), "session": session_name,
                "session_move_pips": distance,
                "destination": None if destination is None else destination.reference,
                "room_pips": None if destination is None else self.pips(destination.distance(price)),
                "rejected": self.confirmed_rejection(direction, getattr(state, "since", None)),
                "next_news": self.upcoming_news[0] if getattr(state, "direction", None) == "none" and self.upcoming_news else None}

    # ---- records ---------------------------------------------------------------------------------------------------

    def barrier_dict(self, b: Barrier) -> dict:
        p = self.price
        dist = None if p is None else self.pips(b.distance(p))
        side = None if p is None else ("inside" if b.low <= p <= b.high else "above" if b.low > p else "below")
        return {"low": float(b.low), "high": float(b.high), "class": b.klass, "families": list(b.families),
                "reference": b.reference, "levels": list(b.levels), "side": side,
                "distance_pips": None if dist is None else float(dist),
                "adr_share": None if dist is None or not self.daily.adr else
                float((b.distance(p) / self.daily.adr).quantize(Decimal("0.01")))}

    def as_dict(self) -> dict:
        def above(n):
            return [self.barrier_dict(b) for b in n]
        return {
            "pair": self.pair, "as_of_utc": _iso(self.as_of), "candle_utc": _iso(self.candle_utc),
            "price": _num(self.price),
            "daily": {**_num(asdict(self.daily)), "today_high": _num(self.today_high), "today_low": _num(self.today_low),
                      "today_adr_share": _num(self.today_adr_share()),
                      "adr_pips": _num(self.pips(self.daily.adr))},
            "h4": _num(asdict(self.h4)),
            "hourly": {**_num(asdict(self.hourly)), "position_pct": self.hourly_position()},
            "m5": _num(asdict(self.m5)),
            "barriers": {"inside": above(self.barriers_inside()),
                         "above": above(self.barriers_above()[:BARRIERS_EACH_SIDE]),
                         "below": above(self.barriers_below()[:BARRIERS_EACH_SIDE])},
            "journey": None if self.journey is None else _num(asdict(self.journey)),
            "h4_journey": None if self.h4_journey is None else _num(asdict(self.h4_journey)),
            "regime": None if self.regime is None else _num(asdict(self.regime)),
            "warnings": list(self.warnings),
            "session": None if self.session is None else _num(asdict(self.session)),
            "upcoming_news": list(self.upcoming_news),
        }

    def keys(self) -> dict[str, tuple]:
        """What counts as a change of each layer (for the change journal)."""
        # the barriers change only at the hourly re-plan: the nearest zone above and below the price THEN (price
        # moving in and out of a zone is in current.json, not a change of the layer)
        ref = self.barrier_reference_price if self.barrier_reference_price is not None else self.price
        near = lambda bs: tuple((float(b.low), float(b.high), b.klass) for b in bs[:1])  # noqa: E731
        up = sorted((b for b in self.barriers if ref is not None and b.high >= ref), key=lambda b: b.low)
        down = sorted((b for b in self.barriers if ref is not None and b.low <= ref), key=lambda b: -b.high)
        return {
            "daily": (self.daily.structure, self.daily.broken, tuple(sorted((k, v) for k, v in self.daily.directions.items()))),
            "4-hour": (self.h4.direction, self.h4.condition, _num(self.h4.invalidation)),
            "hourly": (self.hourly.state, self.hourly.direction, _num(self.hourly.upper), _num(self.hourly.lower),
                       _num(self.hourly.boundary)),
            "5-minute": (self.m5.state, self.m5.direction, self.m5.trend_type),
            "barriers": (near(up), near(down)),
        }

    def describe(self, layer: str) -> str:
        if layer == "daily":
            d = self.daily
            dirs = ", ".join(f"{k} {v}" for k, v in d.directions.items() if v) or "no exception direction"
            return f"daily structure {d.structure} ({d.structure_why}); {dirs}"
        if layer == "4-hour":
            h = self.h4
            return (f"4-hour {h.direction}, {h.condition}" + (f"; invalidation {h.invalidation_text}"
                                                              if h.invalidation_text else ""))
        if layer == "hourly":
            h = self.hourly
            return f"hourly {h.state} ({h.direction}): {h.reason}"
        if layer == "journey":
            return "no journey yet" if self.journey is None else self.journey.describe()
        if layer == "regime":
            return "no regime yet" if self.regime is None else self.regime.describe()
        if layer == "4-hour journey":
            return "no 4-hour journey" if self.h4_journey is None else self.h4_journey.describe()
        if layer == "5-minute":
            m = self.m5
            return f"5-minute {m.state} ({m.direction}{', ' + m.trend_type if m.trend_type else ''})"
        out = []
        for name, bs in (("inside", self.barriers_inside()), ("above", self.barriers_above()),
                         ("below", self.barriers_below())):
            if bs:
                b = bs[0]
                out.append(f"{name}: {b.klass} {plain(b.low)}-{plain(b.high)} ({b.reference}), "
                           f"{self.pips(b.distance(self.price))} pips")
        return "barriers: " + ("; ".join(out) if out else "none known")


# ---- the daily, 4-hour and barrier layers ------------------------------------------------------------------------------

def hour_mark(settings: Any, as_of: datetime) -> datetime:
    """The end of the last hourly candle finished by as_of (the time the higher layers are worked out at)."""
    b = Boundaries(settings.candles, MarketHours(settings.market_hours))
    return b.regular("1h", as_of.astimezone(UTC))[0]


def higher_layers(settings: Any, store: CandleStore, at: datetime, calendar: list | None = None) -> Higher:
    """The daily, 4-hour and barrier layers as at `at` (an hourly boundary), from STP's existing calculations, read
    only. Nothing here writes anything."""
    from analyser.day_direction import day_directions
    from levels.current import build
    from planner.assess import BEARISH, BULLISH, condition, direction
    from planner.measure import pips, ppp, snapshot
    from planner.structure import dominant_structure, structure, swings
    from planner.zones import label, level_map, zones

    warnings: list[str] = []
    snap = snapshot(settings, store, at)
    h4_found = swings(settings, snap.h4.candles, "4h")
    d1_found = swings(settings, snap.d1.candles, "1d")
    h1_found = swings(settings, snap.h1.candles[-400:], "1h")
    st = dominant_structure(settings, snap.h4.candles, "4h", h4_found)
    d1 = structure(settings, snap.d1.candles, "1d", d1_found)
    dirn, dir_ev = direction(settings, st)
    try:
        cond, cond_ev, facts = condition(settings, snap, st, d1, h1_found) if snap.h4.last is not None else \
            ("INDETERMINATE", ["no finished 4-hour candle"], {})
    except Exception as e:                                       # noqa: BLE001  (context, never a crash)
        cond, cond_ev, facts = "INDETERMINATE", [f"condition not worked out ({type(e).__name__}: {e})"], {}
    beyond = Decimal(settings.planner.break_beyond_pips) * ppp(settings)
    inval = inval_text = None
    if dirn == BEARISH and st.highs:
        inval = st.highs[-1].price + beyond
        inval_text = f"a 4-hour close at or above {plain(inval)} (beyond the last 4-hour swing high {plain(st.highs[-1].price)})"
    elif dirn == BULLISH and st.lows:
        inval = st.lows[-1].price - beyond
        inval_text = f"a 4-hour close at or below {plain(inval)} (beyond the last 4-hour swing low {plain(st.lows[-1].price)})"
    size = facts.get("impulse_size_points")
    h4 = H4Layer(at, dirn, tuple(dir_ev), cond, tuple(cond_ev), facts.get("impulse_start"),
                 Decimal(str(facts["impulse_extreme"])) if facts.get("impulse_extreme") is not None else None,
                 pips(settings, size) if size is not None else None,
                 (size / snap.adr).quantize(Decimal("0.01")) if size is not None and snap.adr else None,
                 inval, inval_text, st.highs[-1].price if st.highs else None, st.lows[-1].price if st.lows else None)
    existing = build(settings, store, at)
    pdh = next((lv.price for lv in existing.levels if lv.type == "previous_day_high"), None)
    pdl = next((lv.price for lv in existing.levels if lv.type == "previous_day_low"), None)
    wk = snap.w1.last
    side = settings.chart.price
    try:
        dd = day_directions(settings, store, at, calendar)
        dirs = {"news": dd.news, "trend_day": dd.trend_day, "monday": dd.monday}
    except Exception as e:                                       # noqa: BLE001
        dirs = {"news": None, "trend_day": None, "monday": None}
        warnings.append(f"the day's directions not worked out ({type(e).__name__}: {e})")
    daily = DailyLayer(at, d1.sequence, d1.why, d1.broken[0] if d1.broken else None, pdh, pdl,
                       getattr(wk, f"{side}_high") if wk else None, getattr(wk, f"{side}_low") if wk else None,
                       snap.adr, dirs)
    barriers: list[Barrier] = []
    if snap.price is not None and snap.adr:
        lm = level_map(settings, snap, existing, h4_found, d1_found)
        for z in zones(settings, lm, snap.adr, snap.h1.candles, snap.price):
            if z.klass in BARRIER_CLASSES:
                barriers.append(Barrier(z.low, z.high, z.klass, tuple(z.families),
                                        label(z.reference) if z.reference else "", tuple(label(m) for m in z.members),
                                        z.daily_or_weekly))
    else:
        warnings.append("no zones: no price or no ADR yet")
    warnings += [f"{f.timeframe} {w} warming up" for f in (snap.h4, snap.d1) for w in f.warming]
    return Higher(at, daily, h4, tuple(barriers), tuple(warnings), snap.price)


# ---- the engine ----------------------------------------------------------------------------------------------------

class ContextEngine:
    """Works the context out, one finished 5-minute candle at a time. advance(as_of) after each new candle; the first
    call (and the first call of each trading week) rebuilds the hourly layer from the anchor."""

    def __init__(self, settings: Any, store: CandleStore, calendar: list | None = None):
        self.s, self.store, self.calendar = settings, store, calendar
        self.hours = MarketHours(settings.market_hours)
        self.ppp = Decimal(settings.market.points_per_pip)
        self.anchor: datetime | None = None
        self.cls: HourlyClassifier | None = None
        self.view: HourlyView | None = None
        self.view_hours = -1
        self.cons_machine: StateMachine | None = None
        self.done_until: datetime | None = None          # end of the last 5-minute candle stepped
        self.last_candle = None
        self.higher: Higher | None = None
        self.hourly_changes: list[tuple[datetime, dict]] = []   # (candle start, event) since the last take
        self.since: datetime | None = None
        self.news_mark = None
        self.news = ()
        self.session: SessionRead | None = None
        self.today: tuple[datetime, Decimal, Decimal] | None = None   # (day start, high, low)
        self.journeys = JourneyTracker(settings)
        self.regimes = RegimeTracker(settings)
        # REGIME_EXHAUSTION (Phase 6, X-1): the 4-hour journey's confirmed events; None while the switch is off
        self.exhaustion = True  # structural evidence, independent of the retired admission switch
        self.h4_journeys = H4JourneyTracker(settings) if self.exhaustion else None

    def anchor_for(self, as_of: datetime) -> datetime:
        week_open = self.hours.session(as_of)[0]
        return self.hours.session(week_open - timedelta(minutes=1))[0]

    def _view(self, as_of: datetime) -> HourlyView:
        start = self.anchor - timedelta(weeks=self.s.levels.turning_levels_lookback_weeks)
        hourly = [c for c in self.store.read_range("1h", start, as_of) if c.end <= as_of]
        if self.view is None or len(hourly) != self.view_hours:
            self.view, self.view_hours = HourlyView(self.s, hourly), len(hourly)
        return self.view

    def _restart(self, anchor: datetime) -> None:
        self.anchor, self.cls, self.view, self.view_hours = anchor, HourlyClassifier(self.s), None, -1
        self.cons_machine = StateMachine(self.s, anchor)
        self.done_until, self.last_candle, self.since, self.today = None, None, None, None
        self.session = None
        self.news_mark, self.news = None, ()
        self.journeys = JourneyTracker(self.s)
        self.regimes = RegimeTracker(self.s)
        self.h4_journeys = H4JourneyTracker(self.s) if self.exhaustion else None

    def _higher_at(self, mark: datetime) -> Higher:
        """The hourly re-plan at `mark`, memoised (stored candles never change; the journey needs it at every hour
        of the live journey)."""
        if self.higher is not None and self.higher.at == mark:
            return self.higher
        key = (type(self.store).__qualname__, str(getattr(self.store, "folder", "")), self.s.market.pair, mark)
        h = _HIGHER_MEMO.get(key) if self.calendar is None else None
        if h is None:
            h = higher_layers(self.s, self.store, mark, self.calendar)
            if self.calendar is None:
                if len(_HIGHER_MEMO) >= HIGHER_MEMO_SIZE:
                    _HIGHER_MEMO.pop(next(iter(_HIGHER_MEMO)))
                _HIGHER_MEMO[key] = h
        return h

    def advance(self, as_of: datetime, m5: Any = None) -> MarketContext:
        """`m5`: the analyser's current state (analyser.states.MarketState), if there is one."""
        as_of = as_of.astimezone(UTC)
        anchor = self.anchor_for(as_of)
        if anchor != self.anchor:
            self._restart(anchor)
        start = self.done_until or anchor
        new = [c for c in self.store.read_range("5m", start, as_of) if c.end <= as_of and c.start >= start]
        if new:
            view = self._view(as_of)
            warm = last_candles(self.store, "5m", new[0].start, FEATURE_WINDOW)
            feats = compute(warm + new, self.s)[len(warm):]
            side = self.s.chart.price
            day_b = Boundaries(self.s.candles, self.hours)
            steps, extra = [], []
            for c, f in zip(new, feats):
                cons, _ = self.cons_machine.consolidation(f)
                hi, lo, close = (getattr(c, f"{side}_high"), getattr(c, f"{side}_low"), getattr(c, f"{side}_close"))
                before = (self.cls.state, self.cls.direction)
                st = self.cls.step_hourly(c.start, close, view, c.end, cons, hi, lo)
                if (st.state, st.direction) != before or self.since is None:
                    self.since = c.start
                for e in st.events:
                    self.hourly_changes.append((c.start, e))
                steps.append((c.start, c.end, hi, lo, close, before, (st.state, st.direction), self.cls.reason,
                              hour_mark(self.s, c.end) == c.end))
                extra.append((st.upper, st.lower, list(st.events)))
                name, start = session_start(c.start)
                if self.session is None or self.session.start != start:
                    self.session = SessionRead(name, start, getattr(c, f"{side}_open") if c.start == start else None, hi, lo)
                else:
                    q = self.session
                    self.session = SessionRead(name, start, q.open, max(q.high, hi), min(q.low, lo))
                d0 = day_b.regular("1d", c.start)[0]
                if self.today is None or self.today[0] != d0:
                    self.today = (d0, hi, lo)
                else:
                    self.today = (d0, max(self.today[1], hi), min(self.today[2], lo))
            self._journey(steps, extra)
            self.done_until = new[-1].end
            self.last_candle = new[-1]
        mark = hour_mark(self.s, as_of)
        if self.higher is None or self.higher.at != mark:
            self.higher = self._higher_at(mark)
        if self.news_mark != mark:
            from news.calendar import big_news_windows
            try:
                windows = big_news_windows(self.s, self.s.market.pair, mark, mark + timedelta(days=1), self.calendar)
                self.news = tuple({"time_utc": _iso(w.release_utc), "event": w.event} for w in windows)
            except (OSError, ValueError, KeyError, TypeError):
                self.news = ()
                log.warning("Market context could not read economic calendar.")
            self.news_mark = mark
        return self._compose(as_of, m5)

    def _journey(self, steps: list[tuple], extra: list[tuple]) -> None:
        """Phase 2: the active journey, candle by candle. Destinations are tracked from the creation of the journey
        live after these candles (analyser/journey.py: so a live run, a restart and a replay agree).
        Phase 3: the regime after it on each candle (R-2, R-3, R-6); then the range's edges (RB-1), from the start of
        the range live after these candles, on the same principle."""
        k = creation_index(self.journeys, steps)
        changed_at = []                                  # (index, regime) of each regime change in this batch
        for i, step in enumerate(steps):
            j = self.journeys.journey
            track = i >= k or (j is not None and j.tracked and j.live)
            mark = hour_mark(self.s, step[1])
            n = len(self.journeys.events)
            self.journeys.step(*step, higher=(lambda m=mark: self._higher_at(m)) if track else None, track_new=i >= k)
            jev = [e for _, e in self.journeys.events[n:]]
            r, d = classify(step[6][0], step[6][1], self.journeys.journey)
            if self.regimes.transition(step[0], r, d, cause_of(extra[i][2], jev)):
                changed_at.append((i, r))
            if self.h4_journeys is not None:             # Phase 6 X-1: every candle, from the anchor, on the re-plan
                self.h4_journeys.step4(step[0], step[2], step[3], step[4],      # at the last 4-hour close
                                       self._higher_at(self._h4_mark(step[1])))
        self.hourly_changes += self.journeys.take_events()
        if self.h4_journeys is not None:
            self.hourly_changes += self.h4_journeys.take_events()
        if self.regimes.regime == RANGING:
            # the live range began at its last change into RANGING in this batch, or before it (already tracked)
            start = changed_at[-1][0] if changed_at else 0
            for i in range(start, len(steps)):
                t, end, hi, lo, close = steps[i][:5]
                self.regimes.edges(t, hi, lo, close, extra[i][0], extra[i][1], self._higher_at(hour_mark(self.s, end)))
        self.hourly_changes += self.regimes.take_events()
        self.hourly_changes.sort(key=lambda x: x[0])

    def _h4_mark(self, end: datetime) -> datetime:
        """Phase 6 X-1: the last 4-hour candle close at or before `end`. The 4-hour journey's direction changes only at a
        4-hour close, and its destination map is re-planned there (the 4-hour layer's own cadence)."""
        return Boundaries(self.s.candles, self.hours).regular("4h", end)[0]

    def take_hourly_events(self) -> list[tuple[datetime, dict]]:
        out, self.hourly_changes = self.hourly_changes, []
        return out

    def _compose(self, as_of: datetime, m5: Any) -> MarketContext:
        c, h, cls = self.last_candle, self.higher, self.cls
        side = self.s.chart.price
        hourly = HourlyLayer(cls.state, cls.direction, cls.trend, cls.upper, cls.lower, cls.boundary, self.since,
                             cls.reason, cls.consolidating, tuple(f.as_dict() for f in cls.failed))
        m = M5Layer(getattr(m5, "state", None), getattr(m5, "direction", None), getattr(m5, "trend_type", None),
                    getattr(m5, "since", None))
        day_ok = self.today is not None and c is not None and self.today[0] == Boundaries(
            self.s.candles, self.hours).regular("1d", as_of)[0]
        return MarketContext(self.s.market.pair, as_of, c.start if c else None,
                             getattr(c, f"{side}_close") if c else None, self.ppp, h.daily,
                             self.today[1] if day_ok else None, self.today[2] if day_ok else None, h.h4, hourly, m,
                             h.barriers, h.warnings, h.price,
                             journey_layer(self.s, self.journeys.journey, h, getattr(c, f"{side}_close") if c else None),
                             h4_confirmed(h4_journey_layer(self.s, h, getattr(c, f"{side}_close") if c else None, c),
                                          self.h4_journeys),
                             regime_layer(self.regimes, hourly, h, getattr(c, f"{side}_close") if c else None,
                                          cls.consolidating, m5), self.session,
                             tuple(w for w in self.news if w["time_utc"] >= _iso(as_of)))


def context_at(settings: Any, store: CandleStore, as_of: datetime, m5: Any = None,
               calendar: list | None = None) -> MarketContext:
    """The context at `as_of` from the stored candles (replays, tests, the command line). Writes nothing. The same as
    the live engine gave at that moment."""
    return ContextEngine(settings, store, calendar).advance(as_of, m5)


# ---- live: the latest context, for trading to read ------------------------------------------------------------------

_LATEST: dict[str, MarketContext] = {}
_RECENT: dict[str, dict[datetime, MarketContext]] = {}   # the last few published, by the start of their last candle
RECENT_KEPT = 12
_LOCK = threading.Lock()


def publish(ctx: MarketContext) -> None:
    with _LOCK:
        _LATEST[ctx.pair] = ctx
        if ctx.candle_utc is not None:
            recent = _RECENT.setdefault(ctx.pair, {})
            recent[ctx.candle_utc] = ctx
            for k in sorted(recent)[:-RECENT_KEPT]:
                del recent[k]


def published_before(settings: Any, t: datetime) -> MarketContext | None:
    """Phase 4: the published context of exactly the candles finished before `t` (its last candle ends at `t`), or
    None (never published, or no longer kept). The live strategies' ideas at a candle are checked with it, as the
    state after the last finished candle is."""
    with _LOCK:
        return _RECENT.get(settings.market.pair, {}).get(t - FIVE)


class ContextBefore:
    """Phase 4: the context of the candles finished before `t`, for strategy admission.
    Live: the one the price service published (published_before). A replay (`store` given): its own engine stepped on
    the stored candles, identical to the live one (P1-FAC-1). A failure gives None: the existing checks decide, as
    with no context (Phase 1's isolation)."""

    def __init__(self, settings: Any, store: Any = None, calendar: list | None = None):
        self.s, self.store = settings, store
        self.eng = ContextEngine(settings, store, calendar) if store is not None else None
        self.last: tuple[datetime, MarketContext | None] | None = None
        self.warned = False
        self.recent = {}

    def __call__(self, t: datetime) -> MarketContext | None:
        if t in self.recent:
            return self.recent[t]
        if self.last is not None and self.last[0] == t:
            return self.last[1]
        try:
            if self.eng is None:
                ctx = published_before(self.s, t)
            elif self.last is not None and t < self.last[0]:
                ctx = context_at(self.s, self.store, t)
            else:
                ctx = self.eng.advance(t)
        except Exception as e:                            # noqa: BLE001 - admission must never stop the strategies
            if not self.warned:
                log.warning("Market Context for strategy admission failed (%s): the existing checks decide.", e)
                self.warned = True
            ctx = None
        if self.last is None or t >= self.last[0]:
            self.last = (t, ctx)
        if ctx is not None:
            self.recent[t] = ctx
            if len(self.recent) > 600:
                del self.recent[min(self.recent)]
        return ctx


def current(settings: Any, now: datetime) -> MarketContext | None:
    """The latest published context for the pair, or None when there is none or it is out of date (its last
    5-minute candle more than [analyser] out_of_date_after_minutes behind `now`: the analyser's own rule). Callers
    must treat None as "no context" (never as a reason to trade)."""
    with _LOCK:
        ctx = _LATEST.get(settings.market.pair)
    if ctx is None or ctx.candle_utc is None:
        return None
    if now - (ctx.candle_utc + FIVE) > timedelta(minutes=settings.analyser.out_of_date_after_minutes):
        return None
    return ctx


# ---- records ---------------------------------------------------------------------------------------------------------

class Recorder:
    """current.json and the append-only change journal for one pair."""

    def __init__(self, settings: Any, clock: Callable[[], datetime] = lambda: datetime.now(UTC)):
        self.s = settings
        self.folder = Path(settings.market_context.folder) / settings.market.pair
        self.clock = clock
        self.last_keys: dict[str, tuple] | None = None
        self._last_line = self._read_last()

    def _read_last(self) -> str:
        p = self.folder / "context_changes.jsonl"
        if not p.exists():
            return ""
        last = ""
        for line in p.read_text().splitlines():
            try:
                last = max(last, json.loads(line)["time_utc"])
            except (ValueError, KeyError):
                continue
        return last

    def record(self, ctx: MarketContext, hourly_events: list[tuple[datetime, dict]]) -> int:
        from housekeeping.files import safe_write
        self.folder.mkdir(parents=True, exist_ok=True)
        now = self.clock()
        lines = []
        for t, e in hourly_events:                       # the hourly layer's own events, candle by candle
            stamp = _iso(t)
            if stamp <= self._last_line:
                continue
            lines.append({"time_utc": stamp, "layer": "hourly", **{k: _num(v) for k, v in e.items()},
                          "provenance": "LIVE" if now - (t + FIVE) <= LIVE_WITHIN else "RECONSTRUCTED",
                          "recorded_utc": _iso(now)})
        keys = ctx.keys()
        if ctx.candle_utc is not None:
            stamp = _iso(ctx.candle_utc)
            for layer, k in keys.items():
                if layer == "hourly":
                    continue                              # recorded from its own events above
                if (self.last_keys is None or self.last_keys.get(layer) != k) and stamp > self._last_line:
                    lines.append({"time_utc": stamp, "layer": layer, "kind": "layer change" if self.last_keys
                                  else "start-up", "detail": ctx.describe(layer),
                                  "provenance": "LIVE" if now - (ctx.candle_utc + FIVE) <= LIVE_WITHIN else
                                  "RECONSTRUCTED", "recorded_utc": _iso(now)})
        self.last_keys = keys
        if lines:
            with open(self.folder / "context_changes.jsonl", "a") as fh:
                fh.write("\n".join(json.dumps(x) for x in lines) + "\n")
            self._last_line = max(self._last_line, *(x["time_utc"] for x in lines))
            try:                                          # the day's review (P1-6), from the journal just written
                from analyser.context_report import write_review
                write_review(self.s, uk_day(ctx.candle_utc or now))
            except Exception as e:                        # noqa: BLE001  (a review never stops the records)
                log.warning("Market context review not written (%s: %s).", type(e).__name__, e)
        safe_write(self.folder / "current.json", (json.dumps(ctx.as_dict(), indent=1) + "\n").encode())
        return len(lines)


class ContextUpdater:
    """Called by the price service after the market states, on start-up and after each new 5-minute candle, while
    MARKET_CONTEXT is on: advances the context, publishes it for trading (current()) and records it. It can never
    stop the price service: a problem is written as a warning and the context is withdrawn (current() gives None)."""

    def __init__(self, settings: Any, store: CandleStore, states: Any = None, warn: Callable[[str], None] | None = None):
        self.s, self.store, self.states = settings, store, states
        self.engine = ContextEngine(settings, store)
        self.recorder = Recorder(settings)
        self.warn = warn or log.warning
        self.started = False

    def __call__(self, now: datetime) -> None:
        try:
            tracker = getattr(self.states, "tracker", None)
            m5 = tracker.machine.now if tracker is not None and tracker.machine is not None else None
            ctx = self.engine.advance(now, m5)
            publish(ctx)
            n = self.recorder.record(ctx, self.engine.take_hourly_events())
        except Exception as e:                                  # noqa: BLE001  never stop the price service
            with _LOCK:
                _LATEST.pop(self.s.market.pair, None)
            self.warn(f"[{self.s.market.pair}] Market context not updated ({type(e).__name__}: {e}).")
            return
        if not self.started:
            self.started = True
            log.info("[%s] Market context from %s: %s; %s; %s.", self.s.market.pair, _iso(self.engine.anchor),
                     ctx.describe("4-hour"), ctx.describe("hourly"), ctx.describe("barriers"))
        elif n:
            log.info("[%s] Market context: %d change(s); %s.", self.s.market.pair, n, ctx.describe("hourly"))


def uk_day(t: datetime) -> str:
    return t.astimezone(UK).strftime("%Y-%m-%d")
