"""Price Movement Analyser (PMA): the scenario evidence contract (roadmap 19 Dec 2026, section 6; owner, 20 Dec 2026).

Owner, 20 Dec 2026: "The Price Movement Analyser (PMA), replacing NMS, continuously watches actual price behaviour using
ticks and M5 structure. It determines whether price is behaving as expected for the proposed trade." "Do not introduce
additional gates, filters, thresholds, restrictions or management changes without approval." "PMA must validate that
actual price behaviour supports the particular trading opportunity." "Do not create additional independent copies of
market structure or directional assessment."

Nothing here sends an order, authorises, vetoes, delays or manages a trade, and nothing here feeds back into any
strategy's recommendation logic (roadmap 7.7). Native AutoBot module: standard library and pma.watcher only.

INPUT
  * a Scenario: one proposed trade's expected movement, taken from the strategy's OWN premise (strategy, identity,
    direction, entry/origin, stop, destination, invalidation, the structural reference it relies on). Field names are
    a superset of expectation.ExpectedMovement (identity, timeframe, direction, known_at, origin, destination,
    invalidation), so expectation.inspect-style readers can take a Scenario unchanged.
  * the real price stream (chart-side ticks) and completed M5 candles, in time order;
  * the M5 structure EVENTS of the existing foundation (movement.Frame.update over HistoricM5Structure, the strict
    3-left/3-right swing shape) and the hourly provider's range reading, as published by the shared five-scale observer
    (htf_context.FiveScaleObserver). The PMA reads those events; it computes no structure or direction of its own.
  * tick-level reference: pma.watcher.LatestSwingWatch, a line-for-line port of the FROZEN research price watcher
    (research/movement_recovery/earlier_watch.py, sha256 8b7f9292..., not modified): its pivots(), "latest swing"
    reference, K from its preregistered set, "m5close" resolution; parity with the frozen file is tested
    (research/movement_recovery/test_pma_parity.py).
  * levels: any object with price / known / source (pma.evidence.Level, or the foundation's movement.Reference).

OUTPUT, continuously: Evidence records (time known, kind, supporting / contradicting / unresolved for THIS scenario,
price, reference, basis, definition source, validation status) and assess(): the scenario's current verdict
(supported / contradicted / unresolved) = the relation of the LATEST defining evidence (the same "latest defining
event" principle as htf_context.Phases; no votes, no counts, no weights), with the expectation.inspect position fields
(progress_pips, remaining_pips, observed_beyond_invalidation). There is no authorisation field.

INTERFACE ASSUMPTIONS (for the higher-timeframe integration, research/htf-integration-20261220; that module was not yet
committed when this was written, so the PMA is coded against expectation.py and the Build 1 observer):
  1. Scenario carries every expectation.ExpectedMovement field with the same name and meaning (identity, timeframe,
     direction "up"/"down", known_at, origin, destination, invalidation; movement.Reference values with known <=
     known_at), so the shared expectation.inspect can read a Scenario; expected_movement_fields() returns them.
  2. Structure events arrive as dicts in htf_context trace form (tf, kind, t, price, ref, detail, via); the PMA reads
     only 5m swing comparisons / structure_established / structure_mixed (via "5m close") and the 1h structure_range
     reading (via "1h provider"). If the integrated module renames them, only _structure() needs a mapping.
  3. Higher-timeframe facts (1w/1d/4h/1h direction, phase, protection) are NOT read into the PMA verdict: they stay
     the shared context's (consumers show them beside the PMA verdict, as pma_stp_trace.py does with
     htf_context.premise_evidence).
  4. No authorisation field exists on either side; the PMA verdict is evidence for a strategy's own validation step,
     whose use is a specific rule for the owner per strategy.

No number is introduced here. Every definition is an existing one (source given per kind in DEFINITIONS) or a frozen
research value (WATCHER_K from the preregistered K = (1, 2, 3)); tick-derived evidence is labelled "not independently
validated" until validation B (pending, ~26 Dec).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from pma.watcher import FROZEN_WATCHER_SHA256, K, LatestSwingWatch


def dt(t):
    if t.tzinfo is None or t.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    return t


def px(p):
    p = Decimal(str(p))
    if not p.is_finite() or p <= 0:
        raise ValueError("invalid price")
    return p


@dataclass(frozen=True)
class Level:
    """A strategy's own level, as it was known (same fields as the foundation's movement.Reference)."""
    price: Decimal
    known: datetime
    source: str
    pivot: datetime | None = None

    def __post_init__(self):
        object.__setattr__(self, "price", px(self.price))
        dt(self.known)
        if not self.source:
            raise ValueError("level source required")


SCHEMA = "pma-scenario-evidence/1"

# The frozen watcher's preregistered swing-pivot widths are K = (1, 2, 3) (earlier_watch.K). Validation C (20 Dec,
# 21 vendor weeks): K = 1 at the M5 close holds up pooled and in 20 of 21 weeks on the 5m frame. The report leaves the
# choice of candidate to the owner; the PMA takes K as a parameter and defaults to 1 only as the validation-C result,
# recorded in every evidence record. Hold-time variants (T = 0/60/300 s) are NOT selected: the PMA reports the first
# tick crossing (a raw price fact) and the M5-close resolution, and the observed time beyond, never a T.
WATCHER_K = 1
assert WATCHER_K in K

SUPPORTING, CONTRADICTING, UNRESOLVED = "supporting", "contradicting", "unresolved"
CONTEXT = "context"                        # context only: never defining, never a verdict or status

# The owner's four movement categories (20 Dec 2026, roadmap 7.1 step 5: "whether the anticipated movement is
# materialising, continuing, failing or reversing"). Each is a SEQUENCE of the evidence kinds below, no number:
MOVEMENT_STATUS = {
    "materialising": "latest defining evidence supports the scenario and the movement has not yet shown confirmed "
                     "continuation (no M5 structure in its direction, no confirmed extension swing, destination "
                     "not reached)",
    "continuing": "latest defining evidence supports the scenario after confirmed continuation (an M5 structure "
                  "established in its direction, a confirmed extension swing, or the destination reached)",
    "failing": "latest defining evidence contradicts the scenario (deterioration, failed extension, breach of its "
               "own invalidation or stop) without an opposite M5 structure",
    "reversing": "an M5 structure has been established opposite the scenario and no supporting evidence has "
                 "followed (foundation structure, never a tick breach alone)",
    "unresolved": "latest defining evidence is unresolved (mixed M5 swing shape, hourly range reading)",
    "not yet observed": "active, no defining evidence yet",
    "awaiting arrival": "the premise expects price to come to the origin first and it has not yet",
    "ended": "the strategy ended the scenario",
}
VERDICT = {SUPPORTING: "supported", CONTRADICTING: "contradicted", UNRESOLVED: "unresolved", None: "unresolved"}

V_TICK = "tick-derived: not independently validated (validation B pending)"
V_BAR = "bar-only (no recorded ticks): order and time within the bar unknown; not independently validated"
V_WATCH_C = ("frozen watcher latest-swing reference at the M5 close: passed validation C (21 vendor weeks, 5m "
             "frame-leg turns); its application to a strategy scenario is not independently validated")
V_FOUNDATION = "existing foundation definition; not yet validated as scenario evidence"
V_CONTEXT = "shared higher-timeframe provider reading (context, not PMA's own); not yet validated as scenario evidence"
V_PRICE = "price fact against the strategy's own level; not independently validated"

DEFINITIONS = {
    "arrival_at_origin": "price first at/beyond the scenario's own origin from the approach side, for a premise that "
                         "expects the approach first (e.g. STP 'DOWN into support, then UP'); informational",
    "progress": "a new best price in the scenario's direction beyond its origin during the completed M5 bar "
                "(foundation 'extension' concept, movement.Frame.observe, applied to the scenario's direction)",
    "progress_swing": "foundation confirmed M5 swing comparison in the scenario's direction (higher_high for up, "
                      "lower_low for down): movement.Frame.update over HistoricM5Structure (strict 3/3)",
    "protection_held": "foundation confirmed M5 swing on the protecting side (higher_low for up, lower_high for down)",
    "failed_extension": "foundation confirmed M5 swing that fails to extend (lower_high for up, higher_low for down); "
                        "htf_context 'failed_extension_swing': a fact, not a reversal",
    "deterioration_swing": "foundation confirmed M5 swing against the scenario (lower_low for up, higher_high for down)",
    "deterioration": "first tick beyond the frozen watcher's latest K-bar swing against the scenario, formed after "
                     "the scenario became active (earlier_watch.Tracker 'pivot', episode opened)",
    "deterioration_held_at_m5_close": "the same episode with an M5 close still beyond (earlier_watch 'm5close')",
    "reclaim": "an M5 close back inside after a breach episode (Build 1 Episodes / earlier_watch lifecycle: "
               "'m5 close inside'), against the watcher reference or the scenario's own invalidation",
    "resumption": "the first progress / M5 structure in the scenario's direction after contradicting evidence "
                  "(a reclaim in between is not progress); a sequence of the events above, no number",
    "m5_structure_aligned": "foundation M5 structure established in the scenario's direction (HH/HL or LH/LL)",
    "emerging_opposite_move": "foundation M5 structure established opposite the scenario's direction",
    "m5_structure_mixed": "foundation M5 swing shape mixed; NO approved M5 range rule exists (htf_context "
                          "MISSING_RULES): never called consolidation",
    "consolidation": "the hourly provider's range reading (Market Context hourly layer ranging box, adapters."
                     "H1Provider), read from the shared observer: the range at its own scale",
    "invalidation_breach": "first tick beyond the scenario's own invalidation level: a price fact, never the "
                           "strategy's structural close or cancellation (expectation.inspect semantics)",
    "invalidation_held_at_m5_close": "the same episode with an M5 close still beyond (Build 1 episode resolution)",
    "stop_level_reached": "first tick at/beyond the scenario's own stop level (price fact; management is the strategy's)",
    "destination_reached": "first tick at/beyond the scenario's own destination",
    "scenario_ended": "the strategy ended the scenario (its own rule); no further evidence; informational",
}

# M5 swing comparisons (movement.Frame.update kinds) -> evidence kind, for an UP scenario; mirrored for DOWN
_SWING_UP = {"higher_high": ("progress_swing", SUPPORTING), "higher_low": ("protection_held", SUPPORTING),
             "lower_high": ("failed_extension", CONTRADICTING), "lower_low": ("deterioration_swing", CONTRADICTING),
             "equal_high": ("equal_swing", UNRESOLVED), "equal_low": ("equal_swing", UNRESOLVED)}
_MIRROR = {"higher_high": "lower_low", "lower_low": "higher_high", "higher_low": "lower_high",
           "lower_high": "higher_low", "equal_high": "equal_low", "equal_low": "equal_high"}


def direction_of(side: str) -> str:
    """'BUY'/'buy'/'up' -> 'up'; 'SELL'/'sell'/'down' -> 'down'."""
    d = {"buy": "up", "up": "up", "sell": "down", "down": "down"}.get(str(side).lower())
    if d is None:
        raise ValueError(f"unknown direction {side!r}")
    return d


@dataclass(frozen=True)
class Scenario:
    """One proposed trade's expected movement, from the strategy's own premise. No PMA field adds a level or number."""
    strategy: str
    identity: str
    direction: str                         # "up" / "down"
    known_at: datetime                     # when the strategy actually had this scenario
    origin: Level                      # entry / trigger: where the expected movement starts
    destination: Level | None = None   # the strategy's own target / destination
    invalidation: Level | None = None  # the strategy's own invalidation level (price fact only here)
    stop: Level | None = None          # the strategy's own stop
    structural_reference: Level | None = None   # the level/structure the premise relies on
    timeframe: str = "5m"                  # the scale of the premise (expectation.ExpectedMovement.timeframe)
    approach_first: bool = False           # premise expects price to come to the origin first (approach, then move)
    premise: str = "directional"           # "directional", or "rotation" (range premise, judged by price against its
                                           # own range-edge levels; the hourly range reading is context only)
    note: str = ""

    def __post_init__(self):
        if not self.strategy or not self.identity:
            raise ValueError("strategy and scenario identity required")
        if self.direction not in ("up", "down"):
            raise ValueError("direction must be up or down")
        if self.premise not in ("directional", "rotation"):
            raise ValueError("premise must be directional or rotation")
        dt(self.known_at)
        for r in (self.origin, self.destination, self.invalidation, self.stop, self.structural_reference):
            if r is not None and r.known > self.known_at:
                raise ValueError("future scenario level")
        s = self.sign
        if self.destination is not None and s * (self.destination.price - self.origin.price) <= 0:
            raise ValueError("destination not in expected direction")
        for r in (self.invalidation, self.stop):
            if r is not None and s * (r.price - self.origin.price) > 0:
                raise ValueError("invalidation/stop ahead of origin")

    @property
    def sign(self) -> int:
        return 1 if self.direction == "up" else -1

    def expected_movement_fields(self) -> dict:
        """The expectation.ExpectedMovement fields, for the shared contract (expectation.py)."""
        return dict(identity=self.identity, timeframe=self.timeframe, direction=self.direction,
                    known_at=self.known_at, origin=self.origin, destination=self.destination,
                    invalidation=self.invalidation)


@dataclass(frozen=True)
class Evidence:
    scenario: str
    seq: int                   # order within the scenario (deterministic)
    t: datetime                # when it became known (tick time or M5 close)
    kind: str
    relation: str              # supporting / contradicting / unresolved, for THIS scenario
    defining: bool             # False: informational (never sets the verdict)
    basis: str                 # tick / bar / m5_close / m5_structure / context
    validation: str
    price: Decimal | None = None
    reference: Decimal | None = None
    reference_source: str = ""
    detail: str = ""

    def as_dict(self) -> dict:
        return dict(scenario=self.scenario, seq=self.seq, t=self.t.isoformat(), kind=self.kind,
                    relation=self.relation, defining=self.defining, basis=self.basis, validation=self.validation,
                    price=None if self.price is None else str(self.price),
                    reference=None if self.reference is None else str(self.reference),
                    reference_source=self.reference_source, detail=self.detail,
                    definition=DEFINITIONS.get(self.kind, ""))


def _watcher(direction: str, since: datetime, bars: list, k: int) -> LatestSwingWatch:
    """The frozen watcher's latest-swing reference against the SCENARIO's direction, formed after `since` (the
    scenario's activation), resolved at the M5 close."""
    return LatestSwingWatch(direction, since, bars, k)


class _State:
    def __init__(self, sc: Scenario, now: datetime):
        self.sc = sc
        self.active = not sc.approach_first
        self.activated = sc.known_at if self.active else None
        self.best = None                  # best price in the scenario direction since activation
        self.bar_best = None              # best within the current M5 bar (emitted at its close)
        self.tracker = None
        self.seen_open: set = set()
        self.closed_n = 0
        self.inv_ep = None
        self.stop_hit = self.dest_hit = False
        self.ended = None
        self.events: list[Evidence] = []
        self.last_price = None
        self.last_price_t = None
        self.last_rel = None              # relation of the latest DEFINING evidence
        self.after_contra = False         # contradicting evidence since the last progress-type support
        self.confirmed = False            # the movement has shown confirmed continuation (see MOVEMENT_STATUS)
        self.opposite = False             # an opposite M5 structure since the last supporting evidence


class PMA:
    """The scenario evidence contract. Feed ticks (on_tick) and completed M5 bars with the shared observer's M5/1h
    structure events (on_m5_close) in time order; add scenarios when the strategy has them (add)."""

    def __init__(self, points_per_pip, k: int = WATCHER_K):
        if k not in K:
            raise ValueError("K must be one of the frozen watcher's preregistered values")
        self.ppp, self.k = px(points_per_pip), k
        self.bars: list = []                        # completed 5m bars (start, end, high, low)
        self.states: dict[str, _State] = {}
        self.clock: datetime | None = None
        self.bar_has_ticks = False
        self.last_price: Decimal | None = None      # the latest chart-side price observed (tick, or bar close)
        self.last_price_t: datetime | None = None

    # ---- time -----------------------------------------------------------------------------------------------------
    def at(self, t: datetime) -> None:
        """Time passes without a price (e.g. a scenario becomes known between two ticks)."""
        self._advance(t)

    def _advance(self, t):
        dt(t)
        if self.clock is not None and t < self.clock:
            raise ValueError("out-of-order observation; do not rewrite history")
        self.clock = t

    # ---- scenarios ------------------------------------------------------------------------------------------------
    def add(self, sc: Scenario) -> None:
        if sc.identity in self.states:
            raise ValueError("scenario identity already present")
        if self.clock is not None and sc.known_at > self.clock:
            raise ValueError("scenario not available yet: add it once the stream has reached its known_at")
        if self.clock is None:
            self._advance(sc.known_at)
        st = self.states[sc.identity] = _State(sc, self.clock)   # evidence from the moment it is added
        if st.active:
            st.tracker = _watcher(sc.direction, self.clock, self.bars, self.k)

    def end(self, identity: str, at: datetime, why: str = "") -> None:
        self._advance(at)
        st = self.states[identity]
        if st.ended is None:
            self._emit(st, at, "scenario_ended", UNRESOLVED, False, "strategy", V_PRICE, detail=why)
            st.ended = at

    # ---- evidence -------------------------------------------------------------------------------------------------
    def _emit(self, st, t, kind, rel, defining, basis, validation, price=None, ref=None, src="", detail=""):
        if defining and st.sc.approach_first and not st.active and kind not in (
                "invalidation_breach", "invalidation_held_at_m5_close", "stop_level_reached"):
            defining, rel = False, UNRESOLVED
            detail = ("before arrival at the scenario origin (the premise expects this approach); " + detail).strip()
        resumable = kind in ("progress", "progress_swing", "m5_structure_aligned", "protection_held")
        underlying = kind
        if defining and rel == SUPPORTING and resumable and st.after_contra:
            detail = f"{kind} after contradicting evidence; {detail}".strip("; ")
            kind = "resumption"
        st.events.append(Evidence(st.sc.identity, len(st.events), t, kind, rel, defining, basis, validation,
                                  None if price is None else Decimal(price), None if ref is None else Decimal(ref),
                                  src, detail))
        if defining:
            st.last_rel = rel
            if rel == SUPPORTING:
                st.opposite = False
                if underlying in ("m5_structure_aligned", "progress_swing", "destination_reached"):
                    st.confirmed = True
            elif kind == "emerging_opposite_move":
                st.opposite = True
            if rel == CONTRADICTING:
                st.after_contra = True
            elif rel == SUPPORTING and resumable:
                st.after_contra = False

    def _live(self):
        return [st for st in self.states.values() if st.ended is None]

    def _price_checks(self, st, t, hi, lo, basis, validation):
        """Own-level price facts: arrival, invalidation, stop, destination (tick: hi == lo == price)."""
        sc, s = st.sc, st.sc.sign
        fav, adv = (hi, lo) if s == 1 else (lo, hi)
        if not st.active and s * (adv - sc.origin.price) <= 0:
            st.active, st.activated = True, t
            st.tracker = _watcher(sc.direction, t, self.bars, self.k)
            self._emit(st, t, "arrival_at_origin", UNRESOLVED, False, basis, validation, adv, sc.origin.price,
                       sc.origin.source)
        if sc.invalidation is not None and st.inv_ep is None and s * (adv - sc.invalidation.price) < 0:
            st.inv_ep = dict(opened=t, held=False)
            self._emit(st, t, "invalidation_breach", CONTRADICTING, True, basis, validation, adv,
                       sc.invalidation.price, sc.invalidation.source)
        if sc.stop is not None and not st.stop_hit and s * (adv - sc.stop.price) <= 0:
            st.stop_hit = True
            self._emit(st, t, "stop_level_reached", CONTRADICTING, True, basis, validation, adv, sc.stop.price,
                       sc.stop.source)
        if st.active:
            if st.bar_best is None or s * (fav - st.bar_best) > 0:
                st.bar_best = fav
            if sc.destination is not None and not st.dest_hit and s * (fav - sc.destination.price) >= 0:
                st.dest_hit = True
                self._emit(st, t, "destination_reached", SUPPORTING, True, basis, validation, fav,
                           sc.destination.price, sc.destination.source)

    def _watch_diff(self, st, basis_validation):
        tr = st.tracker
        if tr is None:
            return
        ep = tr.open
        if ep is not None and id(ep) not in st.seen_open:
            st.seen_open.add(id(ep))
            self._emit(st, ep["opened"], "deterioration", CONTRADICTING, True, "tick" if self.bar_has_ticks else
                       "bar", basis_validation, ep["open_price"], ep["ref"],
                       f"frozen watcher latest {self.k}-bar M5 swing against the scenario")
        for e in tr.closed[st.closed_n:]:
            if e["how"] == "m5 close inside":
                self._emit(st, e["resolved"], "reclaim", SUPPORTING, True, "m5_close", basis_validation, None,
                           e["ref"], f"frozen watcher K={self.k} swing", f"breach opened {e['opened'].isoformat()}; "
                           f"observed beyond for {(e['resolved'] - e['opened']).total_seconds():.0f} s")
            # 'superseded' (a newer swing replaced the reference) is not evidence either way: nothing emitted
        st.closed_n = len(tr.closed)

    def on_tick(self, t: datetime, price) -> None:
        """One chart-side price (the foundation's chart side)."""
        self._advance(t)
        price = px(price)
        self.bar_has_ticks = True
        self.last_price, self.last_price_t = price, t
        for st in self._live():
            st.last_price, st.last_price_t = price, t
            self._price_checks(st, t, price, price, "tick", V_TICK)
            if st.tracker is not None:
                st.tracker.observe(t, price)
                self._watch_diff(st, V_TICK)

    def on_m5_close(self, start: datetime, end: datetime, high, low, close, structure_events=(),
                    has_ticks: bool | None = None) -> None:
        """A completed chart-side M5 bar, then the shared observer's structure events published at its close
        (dicts in htf_context trace form: tf, kind, t, price, detail). Without ticks the bar is the only price."""
        self._advance(end)
        high, low, close = px(high), px(low), px(close)
        ticks = self.bar_has_ticks if has_ticks is None else has_ticks
        if not ticks:
            self.last_price, self.last_price_t = close, end
            for st in self._live():
                st.last_price, st.last_price_t = close, end
                self._price_checks(st, end, high, low, "bar", V_BAR)
        self.bars.append((start, end, high, low))          # frozen watcher order: bar, then resolution
        # never trimmed: the frozen Tracker caches its reference by the bar COUNT (len), so a trimmed list would freeze
        # the reference; the Tracker itself reads only the last 400 bars (~290 bars a trading day kept in memory)
        val = V_TICK if ticks else V_BAR
        for st in self._live():
            if st.tracker is not None:
                if not ticks:
                    st.tracker.observe(end, close)
                    self._watch_diff(st, V_BAR)
                st.tracker.m5_close(end, close)
                ep = st.tracker.open
                if ep is not None and ep.get("held_at") == end and not ep.get("_pma_held"):
                    ep["_pma_held"] = True
                    self._emit(st, end, "deterioration_held_at_m5_close", CONTRADICTING, True, "m5_close", V_WATCH_C,
                               close, ep["ref"], f"frozen watcher K={self.k} swing",
                               f"breach opened {ep['opened'].isoformat()}")
                self._watch_diff(st, val)
            sc, s = st.sc, st.sc.sign
            if st.inv_ep is not None:
                if s * (close - sc.invalidation.price) >= 0:
                    self._emit(st, end, "reclaim", SUPPORTING, True, "m5_close", val, close, sc.invalidation.price,
                               sc.invalidation.source, f"back inside the scenario's invalidation; breach opened "
                               f"{st.inv_ep['opened'].isoformat()}")
                    st.inv_ep = None
                elif not st.inv_ep["held"]:
                    st.inv_ep["held"] = True
                    self._emit(st, end, "invalidation_held_at_m5_close", CONTRADICTING, True, "m5_close", val, close,
                               sc.invalidation.price, sc.invalidation.source)
            if st.active and st.bar_best is not None:
                if s * (st.bar_best - sc.origin.price) > 0 and (st.best is None or s * (st.bar_best - st.best) > 0):
                    prev = st.best
                    st.best = st.bar_best
                    self._emit(st, end, "progress", SUPPORTING, True, "tick" if ticks else "bar", val, st.best,
                               sc.origin.price, sc.origin.source, "first beyond origin" if prev is None else
                               f"beyond previous best {prev}")
            st.bar_best = None
            for e in structure_events:
                self._structure(st, end, e)
        self.bar_has_ticks = False

    def _structure(self, st, t, e):
        tf, kind = e.get("tf"), e.get("kind")
        sc = st.sc
        if tf == "5m":
            if kind in _SWING_UP:
                k = kind if sc.direction == "up" else _MIRROR[kind]
                ek, rel = _SWING_UP[k]
                self._emit(st, t, ek, rel, rel != UNRESOLVED, "m5_structure", V_FOUNDATION, e.get("price"),
                           (e.get("ref") or {}).get("price"), "foundation M5 confirmed swing", kind)
            elif kind == "structure_established":
                d = "up" if "HH/HL" in (e.get("detail") or "") else "down" if "LH/LL" in (e.get("detail") or "") \
                    else None
                if d is None:
                    return
                if d == sc.direction:
                    self._emit(st, t, "m5_structure_aligned", SUPPORTING, True, "m5_structure", V_FOUNDATION,
                               detail=e.get("detail", ""))
                else:
                    self._emit(st, t, "emerging_opposite_move", CONTRADICTING, True, "m5_structure", V_FOUNDATION,
                               detail=e.get("detail", ""))
            elif kind == "structure_mixed":
                self._emit(st, t, "m5_structure_mixed", UNRESOLVED, True, "m5_structure", V_FOUNDATION,
                           detail=e.get("detail", ""))
        elif tf == "1h" and kind == "structure_range":
            # owner, 20 December 2026 (independent review item 2): "Market Intelligence provides structural context;
            # PMA assesses actual price behaviour against the specific anticipated movement". The hourly range reading
            # is CONTEXT: never defining, never a verdict or status, for every premise (a rotation is judged by price
            # against its own range-edge levels)
            self._emit(st, t, "consolidation", CONTEXT, False, "context", V_CONTEXT, detail=e.get("detail", ""))

    # ---- reading --------------------------------------------------------------------------------------------------
    def evidence(self, identity: str, until: datetime | None = None) -> list[Evidence]:
        ev = self.states[identity].events
        return ev if until is None else [e for e in ev if e.t <= until]

    @staticmethod
    def _status(st, last) -> str:
        if st.ended:
            return "ended"
        if not st.active:
            return "awaiting arrival"
        if last is None:
            return "not yet observed"
        if last.relation == SUPPORTING:
            return "continuing" if st.confirmed else "materialising"
        if last.relation == CONTRADICTING:
            return "reversing" if st.opposite else "failing"
        return "unresolved"

    def assess(self, identity: str) -> dict:
        """The scenario's evidence now. A verdict for the strategy's own validation step; never an authorisation."""
        st = self.states[identity]
        sc, s = st.sc, st.sc.sign
        if self.clock is None or sc.known_at > self.clock:
            raise ValueError("scenario not available yet")
        defining = [e for e in st.events if e.defining]
        last = defining[-1] if defining else None
        price = st.last_price

        def dist(r):
            return None if price is None or r is None else s * (price - r.price) / self.ppp
        lastof = lambda rel: next((e.as_dict() for e in reversed(defining) if e.relation == rel), None)  # noqa: E731
        return dict(schema=SCHEMA, identity=sc.identity, strategy=sc.strategy, direction=sc.direction,
                    asof=self.clock.isoformat(), state="ended" if st.ended else "active" if st.active else
                    "awaiting arrival at origin",
                    verdict=VERDICT[None if last is None else last.relation],
                    movement_status=self._status(st, last),
                    defining_evidence=None if last is None else last.as_dict(),
                    last_supporting=lastof(SUPPORTING), last_contradicting=lastof(CONTRADICTING),
                    validation=None if last is None else last.validation,
                    price=None if price is None else str(price), price_known_at=None if st.last_price_t is None
                    else st.last_price_t.isoformat(),
                    progress_pips=dist(sc.origin), remaining_pips=None if dist(sc.destination) is None
                    else -dist(sc.destination),
                    observed_beyond_invalidation=None if dist(sc.invalidation) is None else dist(sc.invalidation) < 0,
                    best_price=None if st.best is None else str(st.best),
                    destination_reached=st.dest_hit, evidence_count=len(st.events))


# Roadmap 7.7: the observed price response to a release, kept separate from the economic expectation. Each evidence
# kind above belongs to one response category; every item keeps its own structural reference.
RESPONSE_CATEGORY = {
    "progress": "progression", "progress_swing": "progression", "m5_structure_aligned": "progression",
    "protection_held": "progression", "destination_reached": "progression",
    "failed_extension": "failed extension", "reclaim": "reclaim", "emerging_opposite_move": "reversal",
    "consolidation": "consolidation", "m5_structure_mixed": "consolidation", "resumption": "resumption",
    "deterioration": "deterioration", "deterioration_held_at_m5_close": "deterioration",
    "deterioration_swing": "deterioration", "invalidation_breach": "deterioration",
    "invalidation_held_at_m5_close": "deterioration", "stop_level_reached": "deterioration",
}


def response(pma: PMA, identity: str, start: datetime, end: datetime) -> dict:
    """The PMA's observed price response for one scenario between start and end (e.g. a release and the end of the
    existing big-news window): the defining evidence grouped by RESPONSE_CATEGORY, each with its structural reference
    and validation label, and the latest category. The economic side (forecast, actual, surprise) is NOT read: a
    consumer shows it beside this, and neither proves the anticipated direction. No evidence -> 'unresolved'."""
    if pma.clock is None or end > pma.clock:
        raise ValueError("response window not yet observed")
    evs = [e for e in pma.evidence(identity) if start <= e.t <= end and e.defining]
    cats: dict = {}
    for e in evs:
        cats.setdefault(RESPONSE_CATEGORY.get(e.kind, "other"), []).append(dict(
            t=e.t.isoformat(), kind=e.kind, relation=e.relation, price=None if e.price is None else str(e.price),
            reference=None if e.reference is None else str(e.reference), reference_source=e.reference_source,
            validation=e.validation))
    last = evs[-1] if evs else None
    return dict(scenario=identity, start=start.isoformat(), end=end.isoformat(), categories=cats,
                latest=None if last is None else RESPONSE_CATEGORY.get(last.kind, "other"),
                latest_relation=UNRESOLVED if last is None else last.relation)


def attach(pma: PMA, observer, before_tick=None):
    """Feed a PMA from the shared five-scale observer (htf_context.FiveScaleObserver): the same ticks, the same
    completed M5 bars, and the M5 / hourly structure events the observer publishes at each M5 close. before_tick(t)
    runs before each tick reaches the observer (for point-in-time reads and adding scenarios); bars without ticks are
    the caller's to handle (wrap five_minute_close)."""
    side = observer.s.chart.price
    q, f5 = observer.quote, observer.five_minute_close

    def quote(t, bid, offer):
        if before_tick:
            before_tick(t)
        q(t, bid, offer)
        if offer >= bid:
            pma.on_tick(t, bid if side == "sell" else offer)

    def five(c, ticks):
        n = len(observer.trace)
        f5(c, ticks)
        evs = [e for e in observer.trace[n:] if (e.get("tf"), e.get("via")) in (("5m", "5m close"),
                                                                                 ("1h", "1h provider"))]
        pma.on_m5_close(c.start, c.end, getattr(c, f"{side}_high"), getattr(c, f"{side}_low"),
                        getattr(c, f"{side}_close"), evs, has_ticks=bool(ticks))
    observer.quote, observer.five_minute_close = quote, five
    return observer
