"""THE shared higher-timeframe structural assessment (owner, 20 Dec 2026): one five-scale record, one clock, one price
stream. Build 1's five-scale observer (19 Dec) and the two 19 Dec research packages (movement_delivery_htf_build:
C1/C2/C3 + recognition_context; weekly_daily_increment: protected_context, broker_feed, hourly_range, expectation) are
merged here into ONE module set. There is no second copy of structure or direction: every scale has exactly one
SELECTED structural definition that drives its movement record; every other definition is reported beside it as
labelled research evidence or comparison and never changes the selected record.

Native port (20 Dec 2026) of research/movement_recovery/htf_context.py (branch research/htf-integration-20261220,
1eb0f30 + b329841), with the five scales and their provenance exactly as built and validated there; the research
files it was validated against (movement, c1, c3, protected_context, recognition_context, broker_feed, swing_ledger)
are in this package with only their imports made package-relative. The research harness (run(), the vendor/server
store paths, the local-episode study tools) stays in research.

PRODUCER ONLY (roadmap 7.4): structure in, nothing projected back. It never reads the prospective-movement record,
news or planner/projection. Context and recording only (P6-D3 level 1): it decides no trade. Weekly and daily are
carried and labelled NOT VALIDATED (prereg 02cac122..., 20 Dec 2026): context only.

Reads the candle store only; writes nothing; never contacts the broker. Native AutoBot modules are imported, not
copied (planner/structure.py, analyser/context.py + context_hourly.py, structure_watch/classify.py,
prices/calendar.py). The hourly layer is market_structure/hourly.py: the one hourly engine the strategies read.

Selected definition per scale (SOURCES below has the full provenance):
  1w  RESEARCH READING, NO APPROVED WEEKLY RULE (owner 19 Dec: "context only ... show it as unresolved ... must not
      allow or block any trade"): Williams W1 weekly swings (C1 engine ladder) arranged by planner.structure's P-B12
      sequence, protection tracked and broken by planner.broke (P-B10/P-B11 close rule borrowed from the daily/4h
      reads) - protected_context.ProtectedSequence, unchanged.
  1d  planner.structure swings + structure on daily candles (approved daily rule 3/110/6, P-B12) with protection
      retained through mixed sequences until planner.broke closes beyond the protecting swing (P-B10/P-B11) -
      protected_context.ProtectedSequence, unchanged.
  4h  planner.structure.dominant_structure on the planner's 4-hour candles (D-20 candidate C), break = the planner's
      confirmed break (Build 1, unchanged).
  1h  the Market Context hourly layer exactly as production steps it: analyser.context.ContextEngine (anchor = open
      of the previous trading week, compression input included), hourly layer only - the same engine the Breakout
      hourly-range setup steps - mapped to structure as Build 1 did (ranging box = range; developing reversal = the
      confirmed invalidation event). Its hourly-movement direction (state/trend mapping of SLOW_GRIND/LR rule 3) and
      its confirmed breakout (persistence 2 closes) are exposed from here.
  5m  original NMS strict 3/3 swing shape (foundation HistoricM5Structure); the M5/tick evidence belongs to the PMA.

Research evidence on every scale (never direction): native C1 confirmation / C2 warnings / C3 stream
(recognition_context.EvidenceEngine on the same completed candles), Williams W1/W2/W3 ladder (swing_ledger), and at
hourly marks the production Market Intelligence higher layers (analyser.context.higher_layers: daily structure,
4-hour direction + STP condition, Major/Moderate barriers, previous day/week extremes).

Status per scale (relative to that scale's own established leg; never a global permission). Each status names the
event/rule that defines it; where no existing rule supports a status, the observation is shown with
"rule": "MISSING" and nothing is asserted.
"""
from __future__ import annotations

import json
from bisect import bisect_left
from dataclasses import asdict, is_dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from . import c1
from .movement import ALL_TF, Bar as MBar, Event, HistoricM5Structure, MovementContext, Reference, Structure
from .protected_context import ProviderContext
from .broker_feed import BrokerFeed
from .swing_ledger import Bar as LBar, SwingLedger

from analyser.indicators import last_candles
from planner import structure as planner_structure
from planner.assess import direction as h4_direction
from planner.structure import dominant_structure
from prices.calendar import Boundaries, MarketHours
from prices.store import CandleStore
from structure_watch.classify import EMERGING, EST_DOWN, EST_UP, RANGING, REVERSAL, CORRECTION

from .hourly import HourlyLayer, hourly_movement  # noqa: F401  (the one hourly layer and mapping)

UTC = timezone.utc
FRAMES = ALL_TF                      # ("1w", "1d", "4h", "1h", "5m")
PROVIDER_FRAMES = ("1w", "1d")

SOURCES = {
    "1w": dict(selected="protected_context.ProtectedSequence(1w): Williams W1 weekly swings (C1 ladder) + "
                        "planner.structure P-B12 sequence + planner.broke P-B10/P-B11 close rule",
               status="RESEARCH READING (no approved weekly swing or break rule); NOT VALIDATED (prereg 02cac122, 20 Dec 2026); "
                      "context only, never a gate",
               evidence=["C1/C2/C3 weekly (research)", "Williams W1/W2/W3 ladder", "higher_layers previous-week extremes"],
               compare=["Build 1 W1+P-B12 sequence without break (= 'observed' sequence of the selected source)"]),
    "1d": dict(selected="protected_context.ProtectedSequence(1d): planner.structure.swings 3/110/6 + structure P-B12; "
                        "protection retained through mixed until planner.broke P-B10/P-B11",
               status="existing approved daily rule (planner); protection-retention is the package's research layer; NOT "
                      "VALIDATED (prereg 02cac122, 20 Dec 2026); context only, never a gate",
               evidence=["C1/C2/C3 daily (research)", "Williams ladder", "higher_layers daily layer (structure, broken, "
                         "previous day extremes, ADR)"],
               compare=["Build 1 daily: planner sequence + planner structure's own broken event"]),
    "4h": dict(selected="planner.structure.dominant_structure 4h (D-20 candidate C) + planner confirmed break",
               status="existing approved 4-hour read",
               evidence=["C1/C2/C3 4h (research)", "Williams ladder", "higher_layers 4-hour layer (direction, STP "
                         "condition, move start/extreme, invalidation)"],
               compare=["native C1 campaign direction"]),
    "1h": dict(selected="analyser.context.ContextEngine hourly layer (HourlyView + HourlyClassifier, production "
                        "anchor and compression input); ranging box = range; developing reversal = invalidation",
               status="existing approved hourly read (Market Context); LR rule 3 L2(a) and Breakout read it",
               evidence=["C1/C2/C3 1h (research)", "Williams ladder", "hourly_range.HourlyRangeProvider range rule"],
               compare=["Build 1 H1Provider (same classifier, run-start anchor, no compression input)"]),
    "5m": dict(selected="movement.HistoricM5Structure (original NMS strict 3/3 shape), no break rule",
               status="comparator only; M5 and tick behaviour belong to the PMA",
               evidence=["C1/C2/C3 5m (research)", "Williams ladder"], compare=[]),
}
MISSING_RULES = {
    "1w": "no approved weekly swing/break rule: the selected reading is research (Williams W1 + planner sequence and "
          "break rule borrowed); no approved weekly correction/exhaustion rule",
    "1d": "no approved daily range rule (range never asserted on 1d); no approved daily reversal-in-development rule",
    "4h": "no approved 4h range rule (range never asserted on 4h)",
    "5m": "no approved M5 range or break rule in the strict 3/3 comparator",
}


def raw_fact(ob, c, side: str) -> dict:
    """The shared 5-minute structure at a finished candle, as plain facts (market_structure/lifecycle.py M5Fact)."""
    out = {"at": c.end, "start": c.start, "close": getattr(c, f"{side}_close"), "phase": ob.phases.now("5m")}
    leg = ob.ctx.frames["5m"].leg
    if leg is not None:
        out |= {"direction": leg.direction, "invalidated": leg.invalidated, "established": leg.established,
                "origin": leg.origin.price, "protected": leg.protected.price, "extreme": leg.extreme,
                "progressed": leg.extreme_known is not None and leg.extreme_known > leg.established}
    return out


class ReadOnlyStore(CandleStore):
    """The existing CandleStore, read only: every write path refuses (replays and checks; no read cache here, so a
    day file still being written is always read as it stands)."""

    def _write_day(self, *a, **k):
        raise PermissionError("read-only store")

    def add(self, *a, **k):
        raise PermissionError("read-only store")

    replace_with_fuller = relabel = compress_old = remove_leftover_temp_files = note_gap = record_gap = add


class StatMemoStore(CandleStore):
    """The existing CandleStore, each day file parsed once and kept while it is unchanged on disk (its modification
    time, size and inode, checked on every read; the directory's for the list of days). A file the price service has
    written since is read again, so every read gives exactly what CandleStore gives; a step reads only what changed
    (the long-lived shared assessment re-reads the same day files at every step otherwise). No write path is used."""

    def __init__(self, store):
        super().__init__(store.folder, store.compress_after_days, warn=store.warn)
        self._day: dict = {}
        self._days: dict = {}

    @staticmethod
    def _sig(p):
        try:
            st = p.stat()
        except FileNotFoundError:
            return None
        return st.st_mtime_ns, st.st_size, st.st_ino

    def read_day(self, tf, day):
        sig = (self._sig(self._plain(tf, day)), self._sig(self._gz(tf, day)))
        hit = self._day.get((tf, day))
        if hit is not None and hit[0] == sig:
            return list(hit[1])
        out = super().read_day(tf, day)
        self._day[(tf, day)] = (sig, tuple(out))
        return out

    def days(self, tf):
        sig = self._sig(self.folder / tf)
        hit = self._days.get(tf)
        if sig is not None and hit is not None and hit[0] == sig:
            return list(hit[1])
        out = super().days(tf)
        self._days[tf] = (sig, tuple(out))
        return out


class CachedBoundaries(Boundaries):
    """prices.calendar.Boundaries, unchanged results, memoised (pure functions of their arguments)."""

    def __init__(self, *a):
        super().__init__(*a)
        self._b, self._e = {}, {}

    def bucket(self, tf, t):
        k = (tf, t)
        if k not in self._b:
            self._b[k] = super().bucket(tf, t)
        return self._b[k]

    def expected_parts(self, start, end):
        k = (start, end)
        if k not in self._e:
            self._e[k] = super().expected_parts(start, end)
        return self._e[k]


# ---- broker feed onto the stored candles ---------------------------------------------------------------------------

class StoreFeed(BrokerFeed):
    """broker_feed.BrokerFeed (unchanged) for the server's stored candles. One addition, explicitly labelled: the
    weekly/daily HISTORY IMPORTED WHOLE from the broker (stored with parts 0 of 0: no part count recorded) is
    checked against the existing calendar boundary only and recorded with complete_parts=None (unknown). A candle
    the calendar rejects is recorded in `rejected` and not used (never repaired)."""

    def __init__(self, context, boundaries):
        super().__init__(context, boundaries)
        self.rejected: list[tuple] = []
        self.imported_whole = 0

    def completed_candle(self, candle, received_at, whole=None):
        """whole: a note for a candle built or imported whole whose part count is not in 5-minute slots (broker
        history 0 of 0; the planner's 4-hour candles from complete hourly candles, P-A6): boundary check only."""
        if whole is None and candle.parts == 0 and candle.expected_parts == 0:
            whole = "imported whole from broker history (part count not recorded)"
        if whole is not None:
            start, end = candle.start, candle.end
            first = self.boundaries.hours.next_open(start)
            if first >= end or self.boundaries.bucket(candle.timeframe, first) != (start, end):
                self.rejected.append((candle.timeframe, start, end, "calendar boundary"))
                return ()
            k = (candle.timeframe, end)
            if k in self.metadata:
                if not self.metadata[k]["candle"].same_values(candle):
                    raise ValueError("conflicting stored candle")
                return ()
            side = self.context.movement.chart_side
            vals = {n: getattr(candle, f"{side}_{n}") for n in ("open", "high", "low", "close")}
            rows = self.context.completed(candle.timeframe, end=end, known_at=received_at, **vals)
            self.metadata[k] = dict(candle=candle, received_at=received_at, parts=None,
                                    expected=self.boundaries.expected_parts(start, end), complete_parts=None,
                                    note=whole)
            self.imported_whole += 1
            return rows
        try:
            return super().completed_candle(candle, received_at)
        except ValueError as e:
            if "conflicting" in str(e) or "not a completed candle" in str(e):
                raise                       # caller errors: never silently dropped
            self.rejected.append((candle.timeframe, candle.start, candle.end, str(e)))
            return ()


# ---- the shared recognition context (one MovementContext) ------------------------------------------------------------

class SharedContext(ProviderContext):
    """protected_context.ProviderContext (unchanged) as the ONE movement record. Its weekly/daily providers are the
    selected 1w/1d sources. For 4h/1h/5m the same completed candles feed only the C1/C2/C3 evidence engines: the
    selected facts there come from the native AutoBot providers (pushed with `native_structure`)."""

    def __init__(self, points_per_pip, settings, *, chart_side="sell"):
        super().__init__(points_per_pip, settings, planner_structure, chart_side=chart_side, timeframes=FRAMES)
        self._evidence_only = False
        self.captured: list = []            # movement events from the last selected-provider update
        self.last_fact: dict = {}
        real = self.movement.structure

        def capture(fact):
            if fact is None:
                return []
            ev = real(fact)
            self.captured.extend(ev)
            self.last_fact[fact.timeframe] = fact
            return ev
        self.movement.structure = capture

    def completed(self, tf, **kw):
        self._evidence_only = tf not in self.providers
        try:
            return super().completed(tf, **kw)
        finally:
            self._evidence_only = False

    def _structural_fact(self, tf, at, engine, bar, before):
        if self._evidence_only:
            return None
        return super()._structural_fact(tf, at, engine, bar, before)

    def _seed_extreme(self, tf, bar, before):
        if self._evidence_only:
            return None
        return super()._seed_extreme(tf, bar, before)

    def native_structure(self, fact):
        """A selected native provider's fact for 4h/1h/5m."""
        if fact.timeframe in self.providers:
            raise ValueError("1w/1d are selected from protected_context only")
        return self.movement.structure(fact)

    def take_captured(self):
        out, self.captured = self.captured, []
        return out


# ---- the 4-hour provider: planner/structure.dominant_structure at each 4-hour close (moved here from adapters.py) --

def h4_facts(s, h4, start, end):
    """[(known_utc, planner Structure, reading, planner direction)] at every 4H candle end in [start, end]."""
    weeks = s.planner.h4_swing_lookback_weeks
    out = []
    for i, c in enumerate(h4):
        if c.end < start or c.end > end:
            continue
        cs = [x for x in h4[:i + 1] if x.start >= c.end - timedelta(weeks=weeks)]
        ds = dominant_structure(s, cs, "4h")
        d, _ = h4_direction(s, ds)
        b = {"BULLISH": "up", "BEARISH": "down"}.get(d, "none")
        out.append((c.end, ds, b, d))
    return out


def _sref(sw, src):
    return Reference(sw.price, sw.known_utc, src, sw.candle_utc)


_H4_LAST_BREAK = {}


def h4_structure(t, ds, key="main") -> Structure:
    src = "planner.structure.dominant_structure 4h"
    hs, ls = ds.highs, ds.lows
    kw = dict(swing_high=_sref(hs[-1], "4h swing high") if hs else None,
              swing_low=_sref(ls[-1], "4h swing low") if ls else None)
    if ds.sequence in ("up", "down") and len(hs) >= 2 and len(ls) >= 2:
        origin, prot = ((ls[0], ls[-1]) if ds.sequence == "up" else (hs[0], hs[-1]))
        return Structure("4h", t, ds.sequence, src, _sref(origin, "4h origin swing"),
                         _sref(prot, "4h protecting swing"), invalidates_previous=_h4_break_event(key, ds), **kw)
    return Structure("4h", t, "mixed" if len(hs) >= 2 and len(ls) >= 2 else "unknown", src, **kw)


def _h4_break_event(key, ds) -> bool:
    """True only on the 4H close where the planner's confirmed break first appears (an event, not a state)."""
    b = None if ds.broken is None else (ds.broken[0], ds.broken[2].candle_utc, ds.broken[2].kind)
    first = b is not None and _H4_LAST_BREAK.get(key) != b
    _H4_LAST_BREAK[key] = b
    return first


# ---- the hourly layer: the production Market Context engine, hourly only ---------------------------------------------

# ---- phases (Build 1, unchanged) -----------------------------------------------------------------------------------

DEFINING = {
    "first_observed_extreme": "continuation", "extension": "continuation",
    # raw crossings (tick or bar) define nothing on their own: only breach EPISODES do (see Episodes)
    "breach_episode_open": "breach_unconfirmed", "breach_held_at_m5_close": "breach_held",
    "failed_breach_closed_inside": "reclaimed",
    "structural_invalidation": "invalidated",
    "structure_range": "range", "structure_mixed": "mixed", "structure_unknown": "unknown",
}


class Phases:
    """Latest defining event per frame -> phase, with provenance. Reads foundation events only."""

    def __init__(self, ctx: MovementContext):
        self.ctx = ctx
        self.cur = {tf: ("unknown", None) for tf in ctx.frames}
        self.prev_leg = {tf: None for tf in ctx.frames}       # (direction, invalidated) before each establishment

    def before_structure(self, tf):
        leg = self.ctx.frames[tf].leg
        self.prev_leg[tf] = None if leg is None else (leg.direction, leg.invalidated)

    def on(self, ev) -> str | None:
        tf, k = ev.timeframe, ev.kind
        leg = self.ctx.frames[tf].leg
        ph = None
        if k == "structure_established":
            prev = self.prev_leg[tf]
            ph = ("established" if prev is None else "restored" if prev == (leg.direction, True)
                  else "opposite_established" if prev[0] != leg.direction else "established")
        elif k in ("lower_high", "higher_low") and leg and not leg.invalidated and \
                ((leg.direction == "up") == (k == "lower_high")):
            ph = "failed_extension_swing"
        elif k in DEFINING:
            ph = DEFINING[k]
            if ph in ("range", "mixed", "unknown") and leg and not leg.invalidated:
                ph = None              # a mixed/range READING never deletes the last established leg's phase
        if ph is None:
            return None
        self.cur[tf] = (ph, ev)
        return ph

    def now(self, tf) -> str:
        f = self.ctx.frames[tf]
        ph, ev = self.cur[tf]
        if f.quality == "gap" and f.leg is not None and not f.leg.invalidated:
            return "gap_unresolved"
        if ph == "continuation" and f.leg and f.last_price is not None and f.leg.extreme is not None \
                and f.last_price != f.leg.extreme and not f.leg.breach:
            return "correction"
        return ph


SUPPORT = {"continuation", "established", "restored", "opposite_established", "correction", "reclaimed"}
AGAINST = {"breach_unconfirmed", "breach_held", "invalidated", "failed_extension_swing"}


class Episodes:
    """Groups raw crossings of a frame's protected reference into one breach EPISODE (no number added):
    opens at the first observation beyond (tick time, or bar end without ticks); every later raw breach/reclaim inside
    it only updates the furthest excursion; it is resolved by
      * the completed M5 close back inside   -> failed_breach_closed_inside (wick/tick visit only)
      * the completed M5 close still beyond  -> breach_held_at_m5_close (stays open; once per episode)
      * the frame's own structure (invalidation, new leg, new protection) -> episode_superseded
    The M5 close is price evidence relative to the frame's reference, never the frame's structural rule."""

    RAW_OUT = ("protection_breach_observed", "beyond_protection_at_observation")

    def __init__(self, ctx):
        self.ctx = ctx
        self.open: dict = {}
        self.closed: list[dict] = []
        self.raw = 0

    def on_raw(self, e):
        out = []
        if e.kind in self.RAW_OUT + ("protection_reclaim_observed", "inside_after_gap"):
            self.raw += 1
        if e.kind in self.RAW_OUT:
            ep = self.open.get(e.timeframe)
            if ep is None:
                leg = self.ctx.frames[e.timeframe].leg
                ep = dict(tf=e.timeframe, opened=e.known, open_price=e.price, ref=e.reference, leg=leg.direction,
                          furthest=e.price, crossings=1, held_reported=False)
                self.open[e.timeframe] = ep
                out.append(Event(e.timeframe, e.known, "breach_episode_open", e.price, e.reference, e.detail))
            else:
                ep["crossings"] += 1
        elif e.kind in ("structural_invalidation", "structure_established", "protection_updated"):
            ep = self.open.pop(e.timeframe, None)
            if ep:
                ep.update(resolved=e.known, how="superseded:" + e.kind)
                self.closed.append(ep)
                out.append(Event(e.timeframe, e.known, "episode_superseded", ep["open_price"], ep["ref"], e.kind))
        return out

    def track(self, tf, price):
        ep = self.open.get(tf)
        if ep is not None and price is not None:
            far = price < ep["furthest"] if ep["leg"] == "up" else price > ep["furthest"]
            if far:
                ep["furthest"] = price

    def at_m5_close(self, t, close):
        out = []
        for tf, ep in list(self.open.items()):
            f = self.ctx.frames[tf]
            beyond = f.leg is not None and not f.leg.invalidated and (
                close < ep["ref"].price if ep["leg"] == "up" else close > ep["ref"].price)
            if not beyond:
                ep.update(resolved=t, how="m5_close_inside", close=close)
                self.closed.append(self.open.pop(tf))
                out.append(Event(tf, t, "failed_breach_closed_inside", close, ep["ref"],
                                 f"opened {ep['opened'].isoformat()}, raw crossings {ep['crossings']}"))
            elif not ep["held_reported"]:
                ep["held_reported"] = True
                ep["held_at"] = t
                out.append(Event(tf, t, "breach_held_at_m5_close", close, ep["ref"],
                                 f"opened {ep['opened'].isoformat()}, raw crossings {ep['crossings']}"))
        return out


def premise_evidence(observer, tf: str, direction: str) -> dict:
    """What the frame's references and observed price events say about ONE premise (tf, up/down).
    Returns support / contradict / unresolved with the defining event; never a permission."""
    f = observer.ctx.frames[tf]
    ph = observer.phases.now(tf)
    _, ev = observer.phases.cur[tf]
    leg = f.leg
    if leg is None or ph in ("unknown", "mixed", "gap_unresolved") or (leg.invalidated and ph == "invalidated"):
        verdict = "unresolved"
    elif ph == "range":
        verdict = "unresolved"
    else:
        same = leg.direction == direction
        verdict = ("support" if ph in SUPPORT else "contradict") if same else \
            ("contradict" if ph in SUPPORT and ph != "reclaimed" else "support" if ph in AGAINST else "unresolved")
    return dict(timeframe=tf, premise=direction, verdict=verdict, phase=ph,
                leg=None if leg is None else leg.direction, protected=None if leg is None else leg.protected,
                evidence=None if ev is None else _ev(ev))


# ---- status: correction / continuation / reversal in development / confirmed invalidation / restored ----------------

STATUS_OF_PHASE = {
    "established": "continuation", "opposite_established": "continuation", "continuation": "continuation",
    "restored": "restored", "correction": "correction", "reclaimed": "correction",
    "failed_extension_swing": "reversal_in_development", "breach_unconfirmed": "reversal_in_development",
    "breach_held": "reversal_in_development", "invalidated": "confirmed_invalidation",
    "range": "range", "mixed": "unresolved", "unknown": "unresolved", "gap_unresolved": "unresolved",
}
STATUS_RULE = {
    "continuation": "the frame's leg at a new observed extreme (foundation extension) or just established",
    "correction": "price away from the leg's observed extreme, protection intact (foundation) / failed breach "
                  "closed back inside",
    "reversal_in_development": "EVIDENCE only: a confirmed failed-extension swing (lower high / higher low) or price "
                               "beyond the protected reference without the frame's confirmed break",
    "confirmed_invalidation": "the frame's OWN confirmed break (selected source); next direction not assumed",
    "restored": "the same direction re-established after its confirmed invalidation",
    "range": "an established range box from the existing hourly provider (1h only)",
    "unresolved": "no established leg, or mixed/unknown reading, or a price gap",
}


HOURLY_STATUS = {EST_UP: "continuation", EST_DOWN: "continuation", CORRECTION: "correction",
                 REVERSAL: "reversal_in_development", EMERGING: "emerging_from_range", RANGING: "range"}
STATUS_RULE["emerging_from_range"] = ("hourly classifier: confirmed breakout from its range (persistence closes), the "
                                      "range box kept as the reference")


def _ev(e):
    r = e.reference
    return dict(t=e.known.isoformat(), tf=e.timeframe, kind=e.kind,
                price=None if e.price is None else str(e.price),
                ref=None if r is None else dict(price=str(r.price), known=r.known.isoformat(),
                                                pivot=None if r.pivot is None else r.pivot.isoformat(), source=r.source),
                detail=e.detail)


def _p(x):
    return None if x is None else str(x)


def _refd(r):
    return None if r is None else dict(price=str(r.price), known=r.known.isoformat(),
                                       pivot=None if r.pivot is None else r.pivot.isoformat(), source=r.source)


# ---- the observer: THE shared assessment ------------------------------------------------------------------------------

class FiveScaleObserver:
    """The shared five-scale assessment. Feeds the same price stream (ticks where recorded, else completed bars) and
    each scale's selected structure into one movement record (SharedContext.movement); completed candles of every
    scale also feed the research evidence engines. Deterministic: the same inputs give the same trace.

    The single read interface for engine and strategies is `assessment()` (all five scales, point in time) and
    `premise_evidence(tf, direction)`; `hourly()` gives the hourly layer's record and confirmed breakout."""

    def __init__(self, s, store, h1, h4, *, evidence=True):
        self.s, self.store = s, store
        self.rc = SharedContext(Decimal(s.market.points_per_pip), s, chart_side=s.chart.price)
        self.ctx = self.rc.movement                       # the ONE movement record
        self.bounds = CachedBoundaries(s.candles, MarketHours(s.market_hours))
        self.feed = StoreFeed(self.rc, self.bounds)
        self.evidence = evidence
        self.phases = Phases(self.ctx)
        self.episodes = Episodes(self.ctx)
        self.trace: list[dict] = []
        self.evidence_trace: list[dict] = []             # C1/C2/C3 research events (never in the movement trace)
        self.ledgers = {tf: SwingLedger(tf) for tf in FRAMES}
        self.m5src = HistoricM5Structure()
        self.h1p = HourlyLayer(s, store)
        self.h4f = {}
        self.h4_key = object()
        self.h1_by_end = {c.end: c for c in h1}
        self.h4_by_end = {c.end: c for c in h4}
        self.d1_by_end: dict = {}
        self.w1_by_end: dict = {}
        self.prev5 = None
        self.range_on = False
        self._higher = {}
        self.marked: list = []
        self.marks_higher = False
        self._gap_at = None              # the bar start a gap was last recorded for (gap_check: once per gap)

    # -- plumbing
    def _emit(self, events, source="price"):
        for e in events:
            ph = self.phases.on(e)
            d = _ev(e)
            d["phase"] = ph
            d["via"] = source
            self.trace.append(d)
            if source != "episode":
                self._emit(self.episodes.on_raw(e), "episode")

    def _ledger(self, tf, c, known=None):
        side = self.s.chart.price
        for p in self.ledgers[tf].update(LBar(c.end, getattr(c, f"{side}_high"), getattr(c, f"{side}_low"),
                                              known or c.end)):
            self.trace.append(dict(t=p.known_at.isoformat(), tf=tf, kind=f"williams_W{p.rank}_{p.ref.side}",
                                   price=str(p.ref.price), ref=dict(formation=p.ref.formation.isoformat()),
                                   detail="reference fact (rank promotion, not direction)", phase=None, via="ledger"))

    def _read(self, fact, via):
        if fact.timeframe in ("1w", "1d", "4h"):
            self.trace.append(dict(t=fact.asof.isoformat(), tf=fact.timeframe, kind="structure_read",
                                   price=None, ref=None if fact.protected is None else dict(
                                       price=str(fact.protected.price), known=fact.protected.known.isoformat(),
                                       pivot=None, source=fact.protected.source),
                                   detail=f"{fact.direction} | {fact.source}", phase=None, via=via))

    def _structure(self, fact, via):
        """A selected NATIVE provider's fact (4h, 1h, 5m)."""
        self._read(fact, via)
        self.phases.before_structure(fact.timeframe)
        self._emit(self.rc.native_structure(fact), via)

    def _candle(self, c, known, via):
        """A completed candle through the broker feed: selected 1w/1d source, or C1 evidence for 4h/1h/5m."""
        tf = c.timeframe
        if tf not in PROVIDER_FRAMES and not self.evidence:
            return
        if tf in PROVIDER_FRAMES:
            self.phases.before_structure(tf)
        self.rc.take_captured()
        rows = self.feed.completed_candle(c, known, whole="planner four_hour_from_hourly: every open hour present "
                                          "(P-A6), parts counted in hours" if tf == "4h" else None)
        for r in rows:
            self.evidence_trace.append({k: (v.isoformat() if isinstance(v, datetime) else str(v)
                                            if isinstance(v, Decimal) else v) for k, v in r.items()})
        if tf in PROVIDER_FRAMES and rows is not None:
            fact = self.rc.last_fact.get(tf)
            if fact is not None and fact.asof == known:
                self._read(fact, via)
                d = self.rc.providers[tf].last
                self.trace.append(dict(t=known.isoformat(), tf=tf, kind="provider_decision", price=None,
                                       ref=_refd(d.protected), detail=f"{d.direction} | {d.change} | observed "
                                       f"{d.observed}", phase=None, via=via))
            self._emit(self.rc.take_captured(), via)

    def preload_weekly(self, until):
        for c in last_candles(self.store, "1w", until, 10_000):
            self._ledger("1w", c)

    def quote(self, t, bid, offer):
        if offer < bid:
            return
        self._emit(self.rc.quote(t, buy=offer, sell=bid), "tick")

    def gap_check(self, start):
        """Before the first price of the bar starting at `start`: a gap since the previous bar is recorded once."""
        if self.prev5 is not None and start != self.prev5.end and self._gap_at != start:
            self._gap_at = start
            self.rc.quote_gap(start)
            self.range_on = False
            self.trace.append(dict(t=start.isoformat(), tf="*", kind="gap", price=None, ref=None,
                                   detail=f"no M5 bars {self.prev5.end.isoformat()}..{start.isoformat()}",
                                   phase=None, via="store"))

    def five_minute_close(self, c, ticks, marks=(), quoted=False):
        """One completed M5 bar: price first (its ticks, or the bar at its end), then structure known at c.end.
        marks: decision times inside (c.start, c.end): the full assessment is recorded after the ticks up to each
        mark (higher structure as at the previous close); a mark equal to c.end is recorded by the caller after the
        close. `quoted`: the bar's ticks were already given one by one as they came (quote(), Live.tick: the PMA's
        tick-level monitoring, PMA_DIRECTIONAL_ASSESSMENT), so its price is not given again; the gap check is made
        before the first of them (Live.tick)."""
        side = self.s.chart.price
        if not quoted:
            self.gap_check(c.start)
        if quoted:
            pass                         # the bar's price was observed tick by tick (nothing is given twice)
        elif ticks:
            ms = sorted(marks)
            for t, bid, offer in ticks:
                while ms and ms[0] < t:
                    self.marked.append((ms[0], self.assessment(ms[0], higher=self.marks_higher)))
                    ms.pop(0)
                self.quote(t, bid, offer)
            for m in ms:
                self.marked.append((m, self.assessment(m, higher=self.marks_higher)))
        else:
            for m in sorted(marks):      # no ticks: nothing is observed inside the bar
                self.marked.append((m, self.assessment(m, higher=self.marks_higher)))
            self._emit(self.rc.observed_bar(known_at=c.end, high=getattr(c, f"{side}_high"),
                                            low=getattr(c, f"{side}_low"), close=getattr(c, f"{side}_close")), "bar")
        t = c.end
        close = getattr(c, f"{side}_close")
        for tf in list(self.episodes.open):
            self.episodes.track(tf, getattr(c, f"{side}_low") if self.episodes.open[tf]["leg"] == "up"
                                else getattr(c, f"{side}_high"))
        self._emit(self.episodes.at_m5_close(t, close), "episode")
        # 5m
        self._ledger("5m", c)
        self._candle(c, t, "5m evidence")
        self._structure(self.m5src.advance(MBar(c.start, c.end, c.sell_high, c.sell_low, c.sell_close)), "5m close")
        # 1h: the Market Context hourly layer steps on every M5 close, as in production
        self.h1p.step(c)
        if t in self.h1_by_end:
            self._ledger("1h", self.h1_by_end[t])
            self._candle(self.h1_by_end[t], t, "1h evidence")
        self._structure(self.h1p.structure(t), "1h provider")
        box = self.h1p.range_published()
        if box is not None:
            self.rc.range_fact("1h", lower=Reference(box[0], t, "MarketContext/hourly-structural-range"),
                               upper=Reference(box[1], t, "MarketContext/hourly-structural-range"),
                               source="MarketContext/hourly-structural-range", known_at=t)
            self.range_on = True
        elif self.range_on:
            self.rc.clear_range("1h", t)
            self.range_on = False
        # 4h at its close
        if t in self.h4_by_end:
            self._ledger("4h", self.h4_by_end[t])
            self._candle(self.h4_by_end[t], t, "4h evidence")
            ds = self.h4f.get(t)
            if ds is not None:
                self._structure(h4_structure(t, ds, key=self.h4_key), "4h close")
        # 1d / 1w at the moment the builder stores them (read points)
        if t in self.d1_by_end:
            self._ledger("1d", self.d1_by_end[t], t)
            self._candle(self.d1_by_end[t], t, "1d close")
        if t in self.w1_by_end:
            self._ledger("1w", self.w1_by_end[t], t)
            self._candle(self.w1_by_end[t], t, "1w close")
        self.prev5 = c

    # -- the read interface
    def hourly(self) -> dict:
        r = self.h1p.record()
        r["last_confirmed_breakout"] = self.h1p.last_break
        return r

    def higher(self, at):
        """The production Market Intelligence higher layers at the last finished hour (analyser.context.higher_layers,
        memoised by hour mark): daily layer, 4-hour layer, barriers. Context, never a gate."""
        from analyser.context import higher_layers, hour_mark
        mark = hour_mark(self.s, at)
        if mark not in self._higher:
            try:
                self._higher[mark] = higher_layers(self.s, self.store, mark)
            except Exception as e:  # noqa: BLE001 - report, never invent
                self._higher[mark] = f"not worked out: {type(e).__name__}: {e}"
        return self._higher[mark]

    def _evidence_of(self, tf):
        e = self.rc.engines[tf]
        c = e.campaign
        out = dict(c1_direction="unresolved" if c is None else c.direction.lower(), c1_bars=len(e.bars),
                   c1_prior_campaigns=len(e.stack))
        if c is not None:
            out["c1_origin"] = _refd(self.rc._reference(tf, c.origin))
            out["c1_established_at"] = self.rc.availability[tf][c.established].isoformat()
            out["c1_running_extreme"] = str(getattr(e.bars[e.running], c.side))
            a = e.active[c.side].get(e.running)
            warn = []
            if a is not None and a.f1 is not None and a.f2 is None:
                for kind, w in (("F1", a.f1), ("C2_warning", e.weak.get((c.side, e.running)))):
                    if w is not None:
                        warn.append(dict(kind=kind, known_at=self.rc.availability[tf][w.time].isoformat(),
                                         reaction=str(self.rc._reference(tf, w.reaction).price)))
            out["c1_warnings"] = warn
            out["c1_exhaustion_evidence"] = bool(warn)
        order = self.rc._swing_order(tf) if self.evidence else {}
        out["williams_sequence"] = {k: v["sequence"] for k, v in order.items()}
        return out

    def assessment(self, at=None, *, higher=False) -> dict:
        """Point-in-time five-scale assessment (THE read interface). Per scale: selected source and direction,
        protection (origin, protected swing, observed extreme), status with its rule, swings with identity and
        availability, range (1h), research evidence, comparison readings, missing rules. Never a permission."""
        snap = self.ctx.snapshot()
        price = self.rc.last_observation
        out = {}
        for tf in FRAMES:
            v, f = snap[tf], self.ctx.frames[tf]
            ph = self.phases.now(tf)
            leg = f.leg
            status = STATUS_OF_PHASE.get(ph, "unresolved")
            if tf in PROVIDER_FRAMES:
                d = self.rc.providers[tf].last
                direction = "unresolved" if d is None else d.direction
                if d is not None and d.direction == "unresolved":
                    status = "confirmed_invalidation" if d.break_level is not None else "unresolved"
                provider = None if d is None else dict(direction=d.direction, observed=d.observed, change=d.change,
                                                       established=_p(d.established and d.established.isoformat()),
                                                       confirmation=_p(d.confirmation and d.confirmation.isoformat()),
                                                       break_level=_refd(d.break_level))
            else:
                direction = leg.direction if leg is not None and not leg.invalidated else "unresolved"
                provider = None
            if leg is not None and leg.invalidated and tf not in PROVIDER_FRAMES:
                status = "confirmed_invalidation"
            fact = f.structure
            if fact is not None and fact.direction == "range":
                status = "range"            # an established range box (1h provider); the last leg stays recorded
            status_rule = STATUS_RULE.get(status)
            leg_dir = None if leg is None else leg.direction + (" (invalidated)" if leg.invalidated else "")
            if tf == "1h":
                # the hourly layer's own approved states define the hourly status and direction (the movement mapping
                # that LR rule 3 / Slow Grind read); the foundation leg and phase stay beside them as observations
                cls = self.h1p.eng.cls
                if cls is not None:
                    status = HOURLY_STATUS.get(cls.state, "unresolved")
                    direction = hourly_movement(cls.state, cls.direction, cls.trend) or "unresolved"
                    status_rule = f"Market Context hourly classifier state '{cls.state}' (existing hourly rule)"
            row = dict(
                timeframe=tf, selected_source=SOURCES[tf]["selected"], source_status=SOURCES[tf]["status"],
                direction=direction, reading=v["structure"], status=status, phase=ph, leg=leg_dir,
                status_rule=status_rule, defining_event=None if self.phases.cur[tf][1] is None
                else _ev(self.phases.cur[tf][1]),
                origin=_refd(v["origin"]), protected=_refd(v["protected"]),
                established=_p(v["established"] and v["established"].isoformat()),
                observed_extreme=_p(v["observed_extreme"]),
                extreme_known=_p(v["extreme_known"] and v["extreme_known"].isoformat()),
                travelled_pips=_p(v["observed_extreme_from_origin_pips"]),
                retracement_pips=_p(None if v["retracement_pips"] is None else round(v["retracement_pips"], 1)),
                swing_high=_refd(fact.swing_high if fact else None), swing_low=_refd(fact.swing_low if fact else None),
                range=None if not fact or fact.direction != "range" else dict(upper=_refd(fact.upper),
                                                                              lower=_refd(fact.lower)),
                price=None if price is None else str(price[1]), price_at=None if price is None else price[0].isoformat(),
                price_quality=v["quality"], provider_decision=provider,
                missing_rule=MISSING_RULES.get(tf))
            if tf == "1h":
                row["hourly_layer"] = {k: (_p(x) if not isinstance(x, (dict, tuple, type(None), bool)) else x)
                                       for k, x in self.hourly().items()}
            if self.evidence:
                row["research_evidence"] = self._evidence_of(tf)
            out[tf] = row
        for i, tf in enumerate(FRAMES):
            d = out[tf]["direction"]
            out[tf]["relative_to_parents"] = {
                p: ("unresolved" if "unresolved" in (d, out[p]["direction"]) else
                    "aligned" if d == out[p]["direction"] else "opposed") for p in FRAMES[:i]}
        if higher and at is not None:
            h = self.higher(at)
            if isinstance(h, str):
                out["market_intelligence"] = h
            else:
                px_ = h.price
                bars = sorted(h.barriers, key=lambda b: b.low)
                above = [b for b in bars if px_ is not None and b.low > px_][:2]
                below = [b for b in bars if px_ is not None and b.high < px_][-2:]
                out["market_intelligence"] = dict(
                    at=h.at.isoformat(), source="analyser.context.higher_layers (existing; context only)",
                    daily=dict(structure=h.daily.structure, broken=h.daily.broken, pdh=_p(h.daily.previous_day_high),
                               pdl=_p(h.daily.previous_day_low), pwh=_p(h.daily.previous_week_high),
                               pwl=_p(h.daily.previous_week_low), adr=_p(h.daily.adr)),
                    h4=dict(direction=h.h4.direction, condition=h.h4.condition, move_start=h.h4.move_start,
                            move_extreme=_p(h.h4.move_extreme), invalidation=_p(h.h4.invalidation)),
                    barriers_above=[dict(low=str(b.low), high=str(b.high), klass=b.klass, ref=b.reference) for b in above],
                    barriers_below=[dict(low=str(b.low), high=str(b.high), klass=b.klass, ref=b.reference) for b in below])
        return out

    def side_by_side(self) -> dict:
        """Build 1's compact row (kept keys) plus the selected direction and status."""
        snap = self.ctx.snapshot()
        out = {}
        for tf in FRAMES:
            v = snap[tf]
            ph = self.phases.now(tf)
            if tf in PROVIDER_FRAMES:
                d = self.rc.providers[tf].last
                direction = "unresolved" if d is None else d.direction
            else:
                leg = self.ctx.frames[tf].leg
                direction = leg.direction if leg is not None and not leg.invalidated else "unresolved"
            if tf == "1h" and self.h1p.eng.cls is not None:
                cls = self.h1p.eng.cls
                direction = hourly_movement(cls.state, cls.direction, cls.trend) or "unresolved"
            out[tf] = dict(structure=v["structure"], leg=v["last_established"], phase=ph, direction=direction,
                           status=HOURLY_STATUS.get(self.h1p.eng.cls.state, "unresolved") if (
                               tf == "1h" and self.h1p.eng.cls is not None) else
                           "range" if v["structure"] == "range" else
                           STATUS_OF_PHASE.get(ph, "unresolved") if not (
                               tf in PROVIDER_FRAMES and direction == "unresolved") else
                           ("confirmed_invalidation" if self.rc.providers[tf].last is not None and
                            self.rc.providers[tf].last.break_level is not None else "unresolved"),
                           protected=None if v["protected"] is None else str(v["protected"].price),
                           origin=None if v["origin"] is None else str(v["origin"].price),
                           extreme=None if v["observed_extreme"] is None else str(v["observed_extreme"]),
                           retrace_pips=None if v["retracement_pips"] is None else str(round(v["retracement_pips"], 1)),
                           quality=v["quality"])
        return out


HTFContext = FiveScaleObserver          # the shared assessment's name for engine/strategy consumers


def available_at(s, c, m5_starts) -> datetime:
    """When prices/builder.build_due would have stored candle c: at its end if it has every expected part, else at the
    first later 5-minute candle (moved on) or wait_for_late_candle_seconds after its end, whichever comes first.
    History imported whole (parts 0 of 0) is taken at its end. m5_starts: sorted starts of the stored 5-minute
    candles (may be empty before the 5-minute store begins: then the late bound, never earlier than the builder)."""
    if c.parts >= c.expected_parts:
        return c.end
    i = bisect_left(m5_starts, c.end)
    moved = m5_starts[i] + timedelta(minutes=5) if i < len(m5_starts) else None
    late = c.end + timedelta(seconds=s.candles.wait_for_late_candle_seconds)
    return min(x for x in (moved, late) if x is not None)


def warm_start(s, store, observer, start, h4=None, h4_replay=timedelta(weeks=4), m5_starts=()):
    """Rebuild the higher frames' records at `start` by replaying, in availability order, every completed weekly and
    daily candle in the store (through the broker feed: the selected 1w/1d providers and their evidence) and the
    planner's 4h reads over the last h4_replay. No price observation in the warm-up past."""
    W = [c for c in last_candles(store, "1w", start, 10_000)]
    Dl = [c for c in last_candles(store, "1d", start, 10_000)]
    pts = []
    for c in W + Dl:
        av = available_at(s, c, m5_starts)
        if av < start:
            pts.append((av, 0 if c.timeframe == "1w" else 1, c.timeframe, c))
    if h4:
        pts += [(t, 3, "4h", ds) for t, ds, _, _ in h4_facts(s, h4, start - h4_replay, start) if t < start]
    if observer.evidence:                # research evidence engines and Williams ladders on 4h / 1h (never direction)
        for c in h4 or ():
            if c.end < start:
                pts.append((c.end, 2, "4h candle", c))
        for c in observer.h1_by_end.values():
            av = available_at(s, c, m5_starts)
            if av < start:
                pts.append((av, 2, "1h candle", c))
    for t, _, tf, x in sorted(pts, key=lambda p: (p[0], p[1], p[2])):
        if tf in ("1w", "1d"):
            observer._ledger(tf, x, t)
            observer._candle(x, t, f"{tf} warm")
        elif tf.endswith("candle"):
            observer._ledger(x.timeframe, x, t)
            observer._candle(x, t, f"{x.timeframe} evidence warm")
        else:
            observer._structure(h4_structure(t, x, key=observer.h4_key), "4h warm")
    seed_extremes(s, store, observer, start)


def seed_extremes(s, store, observer, start):
    """4h/1h legs: the extreme so far from COMPLETED hourly candles (chart side) since the origin became known; time
    = end of the hourly candle holding it (Build 1). 1w/1d extremes are seeded by protected_context from their own
    bars. Recorded in the trace as 'extreme_seeded'."""
    side = s.chart.price
    for tf, f in observer.ctx.frames.items():
        leg = f.leg
        if tf in PROVIDER_FRAMES or leg is None or leg.invalidated or tf == "5m" or leg.origin.known >= start:
            continue
        hs = store.read_range("1h", leg.origin.known, start)
        hs = [c for c in hs if c.start >= leg.origin.known and c.end <= start]
        if not hs:
            continue
        up = leg.direction == "up"
        c = max(hs, key=lambda c: getattr(c, f"{side}_high")) if up else min(hs, key=lambda c: getattr(c, f"{side}_low"))
        leg.extreme = getattr(c, f"{side}_high" if up else f"{side}_low")
        leg.extreme_known = c.end
        observer.trace.append(dict(t=start.isoformat(), tf=tf, kind="extreme_seeded", price=str(leg.extreme),
                                   ref=dict(price=str(leg.origin.price), known=leg.origin.known.isoformat(),
                                            pivot=None, source=leg.origin.source),
                                   detail=f"from {len(hs)} completed 1h candles since the origin was known; "
                                          f"extreme candle ended {c.end.isoformat()}", phase=None, via="warm"))


# The structure events the observer publishes at each M5 close that the PMA reads (pma/evidence.py, interface
# assumption 2): the M5 swing comparisons and structure events of the strict 3/3 shape (via "5m close") and the hourly
# layer's structure reading, market_structure/hourly.py (via "1h provider"; its range reading is context only in the
# PMA). A selection of the trace as published, in its own form: nothing is computed here.
PUBLISHED_AT_M5_CLOSE = (("5m", "5m close"), ("1h", "1h provider"))


def published_at_m5_close(events) -> list[dict]:
    return [e for e in events if (e.get("tf"), e.get("via")) in PUBLISHED_AT_M5_CLOSE]


class Live:
    """THE entry point for the engine and the strategies (one interface; the research run() steps the same code).

    Live(start) builds the shared assessment as at `start` from the stores (every weekly/daily candle available before
    it, the planner's 4-hour reads over the last four weeks). Then step(c, ticks) once per finished 5-minute candle,
    with the broker ticks received during it, exactly as the price service finishes candles; the higher candles that
    the builder has stored by c.end are read at that step. Read with assessment(), hourly(), premise(tf, direction) and
    expectation.inspect(live.ob.rc, scenario). Tick-by-tick behaviour between closes belongs to the PMA."""

    def __init__(self, start, *, settings, store, evidence=True, higher=False):
        from planner.measure import four_hour_from_hourly
        self.s = settings
        self.st = store
        st, s = self.st, self.s
        h1 = [c for c in st.read_range("1h", start - timedelta(weeks=12), start) if c.end <= start]
        h4 = four_hour_from_hourly(s, h1, start)
        self.ob = FiveScaleObserver(s, st, h1, h4, evidence=evidence)
        self.m5_starts = [c.start for c in st.read_range("5m", start - timedelta(days=21), start)]
        warm_start(s, st, self.ob, start, h4, m5_starts=self.m5_starts)
        self.fed = {(c.timeframe, c.end) for tf in ("1w", "1d") for c in last_candles(st, tf, start, 10_000)
                    if available_at(s, c, self.m5_starts) < start}
        self.ob.h1_by_end, self.ob.h4_by_end, self.ob.h4f = {}, {}, {}
        self.ob.d1_by_end, self.ob.w1_by_end = {}, {}
        self.ob.marks_higher = higher
        self.clock = start
        self.past: list = []

    @classmethod
    def warmed(cls, clock, *, settings, store, evidence=True, higher=False):
        """The shared assessment as a run that never stopped would hold it at `clock` (owner, 21 December 2026:
        "initialise the shared 5-minute structure from existing completed historical candles at startup";
        PMA_DIRECTIONAL_ASSESSMENT). No look-back of its own: it starts at the Market Context hourly layer's own
        anchor, the open of the previous trading week (analyser.context.ContextEngine.anchor_for, the same anchor the
        hourly layer rebuilds from), is built there exactly as Live(anchor), and is stepped through every completed
        5-minute candle stored from the anchor up to the clock, as bars (no ticks: nothing is observed inside a past
        bar). So the 5-minute leg, its protected swing and phase are known at the first live close instead of
        forming from nothing after each restart. For a long-lived consumer to call before its first candle. `past`
        keeps the 5-minute structure after each past candle, for the movement's lifecycle (market_structure/lifecycle.py)."""
        from analyser.context import ContextEngine
        anchor = ContextEngine(settings, store).anchor_for(clock)
        live = cls(anchor, settings=settings, store=store, evidence=evidence, higher=higher)
        for c in sorted(store.read_range("5m", anchor, clock), key=lambda x: x.start):
            if anchor <= c.start and c.end <= clock:
                live.step(c)
                live.past.append(raw_fact(live.ob, c, settings.chart.price))
        live.clock = max(live.clock, clock)
        live.warmed_from = anchor
        return live

    def _higher_due(self, t):
        st, s = self.st, self.s
        known = [x for x in self.m5_starts if x + timedelta(minutes=5) <= t]
        due = []
        for tf in ("1d", "1w"):
            for c in st.read_range(tf, t - timedelta(days=21), t):
                if (tf, c.end) not in self.fed and c.end <= t and available_at(s, c, known) <= t:
                    due.append(c)
        return sorted(due, key=lambda c: (c.end, c.timeframe != "1d"))

    def step(self, c, ticks=(), marks=(), quoted=False):
        from planner.measure import four_hour_from_hourly
        s, st, ob, t = self.s, self.st, self.ob, c.end
        if c.start not in self.m5_starts:
            self.m5_starts.append(c.start)
        h = [x for x in st.read_range("1h", t - timedelta(hours=2), t) if x.end == t]
        if h:
            ob.h1_by_end[t] = h[0]
        if ob.bounds.bucket("4h", t - timedelta(seconds=1))[1] == t:      # a 4-hour candle closes now
            hs = [x for x in st.read_range("1h", t - timedelta(weeks=12), t) if x.end <= t]
            h4 = four_hour_from_hourly(s, hs, t)
            if h4 and h4[-1].end == t:
                ob.h4_by_end[t] = h4[-1]
                facts = h4_facts(s, h4, t, t)
                if facts:
                    ob.h4f[t] = facts[-1][1]
        due = self._higher_due(t)
        for tf in ("1d", "1w"):
            xs = [x for x in due if x.timeframe == tf]
            for x in xs[:-1]:               # more than one stored at once (after a pause): the older ones first
                ob._ledger(tf, x, t)
                ob._candle(x, t, f"{tf} close")
            if xs:
                (ob.d1_by_end if tf == "1d" else ob.w1_by_end)[t] = xs[-1]
            self.fed.update((x.timeframe, x.end) for x in xs)
        inside = [m for m in marks if c.start < m < t]
        for m in sorted(x for x in marks if self.clock < x <= c.start):   # times between candles (gaps)
            ob.marked.append((m, ob.assessment(m, higher=ob.marks_higher)))
        ob.five_minute_close(c, list(ticks), inside, quoted=quoted)
        if t in marks:
            ob.marked.append((t, ob.assessment(t, higher=ob.marks_higher)))
        self.clock = t
        return ob

    def prime(self) -> None:
        """The hourly layer's rebuild from its anchor up to the clock, done now rather than at the first step (the
        same ContextEngine.advance the first step would make, from the same finished candles; HourlyLayer reads the
        layer's events of every candle stepped since its last call, so the first step's result is unchanged). For a
        long-lived consumer to call before its first candle, never inside a tick."""
        h1p = self.ob.h1p
        try:
            h1p.eng.advance(self.clock)
        except Exception:
            h1p._fresh()                                # as HourlyLayer.at: a part-stepped engine is never reused
            raise

    def close(self, c, ticks=(), quoted=False) -> list[dict]:
        """step(c, ticks), then the structure events the observer published at c's close for the PMA (see
        published_at_m5_close). Every event is dated at or before c.end: nothing after the close is read. `quoted`:
        the bar's ticks were given one by one already (tick())."""
        n = len(self.ob.trace)
        self.step(c, ticks, quoted=quoted)
        return published_at_m5_close(self.ob.trace[n:])

    def tick(self, t, bid, offer) -> bool:
        """One broker price as it comes, inside the 5-minute bar forming after the clock (PMA_DIRECTIONAL_ASSESSMENT:
        tick-level monitoring of every frame's protected swing; the breach episodes it opens are resolved at the
        completed M5 close). The caller gives prices in time order and only those of the forming bar. False: not
        given (before the clock)."""
        if t < self.clock or bid is None or offer is None:
            return False
        start = t.replace(minute=t.minute - t.minute % 5, second=0, microsecond=0)
        self.ob.gap_check(start)
        self.ob.quote(t, Decimal(str(bid)), Decimal(str(offer)))
        return True

    def assessment(self, *, higher=False):
        return self.ob.assessment(self.clock, higher=higher)

    def hourly(self):
        return self.ob.hourly()

    def premise(self, tf, direction):
        return premise_evidence(self.ob, tf, direction)


def jsonable(o):
    if isinstance(o, Decimal):
        return str(o)
    if isinstance(o, datetime):
        return o.isoformat()
    if is_dataclass(o):
        return asdict(o)
    if isinstance(o, tuple):
        return list(o)
    raise TypeError(type(o))
