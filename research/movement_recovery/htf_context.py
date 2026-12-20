"""THE shared higher-timeframe structural assessment (owner, 20 Dec 2026): one five-scale record, one clock, one price
stream. Build 1's five-scale observer (19 Dec) and the two 19 Dec research packages (movement_delivery_htf_build:
C1/C2/C3 + recognition_context; weekly_daily_increment: protected_context, broker_feed, hourly_range, expectation) are
merged here into ONE module set. There is no second copy of structure or direction: every scale has exactly one
SELECTED structural definition that drives its movement record; every other definition is reported beside it as
labelled research evidence or comparison and never changes the selected record.

Research only. Reads the server's stores READ-ONLY (never writes under /opt/autobot, never reads .env, never contacts
the broker). Native AutoBot modules are imported from this checkout's source (planner/structure.py,
analyser/context.py + context_hourly.py, structure_watch/classify.py, prices/calendar.py, prices/model.py), not copied.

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
from pathlib import Path

try:                                   # research checkout only: the code base already has its root on the path
    import planner  # noqa: F401
except ImportError:
    import sys as _sys
    _sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import c1
from movement import ALL_TF, Bar as MBar, Event, HistoricM5Structure, MovementContext, Reference, Structure
from protected_context import ProviderContext
from broker_feed import BrokerFeed
from swing_ledger import Bar as LBar, SwingLedger

from analyser.indicators import last_candles
from planner import structure as planner_structure
from planner.assess import direction as h4_direction
from planner.structure import dominant_structure
from prices.calendar import Boundaries, MarketHours
from prices.store import CandleStore
from structure_watch.classify import EMERGING, EST_DOWN, EST_UP, RANGING, REVERSAL, CORRECTION

UTC = timezone.utc
FRAMES = ALL_TF                      # ("1w", "1d", "4h", "1h", "5m")
PROVIDER_FRAMES = ("1w", "1d")

# ---- the server's stores (read only) ---------------------------------------------------------------------------------
LIVE_CANDLES = Path("/opt/autobot/data/candles/GBPUSD")       # broker bid/ask; 1w/1d history imported whole (0/0)
LIVE_TICKS = Path("/opt/autobot/data/ticks/GBPUSD")           # broker ticks, recorded from 14 Dec 2026 08:40 UTC
VENDOR_CANDLES = Path("/opt/autobot/data/research/replay_stores/main/GBPUSD")   # vendor bid/ask, 2024-01..2026-11-10

SOURCES = {
    "1w": dict(selected="protected_context.ProtectedSequence(1w): Williams W1 weekly swings (C1 ladder) + "
                        "planner.structure P-B12 sequence + planner.broke P-B10/P-B11 close rule",
               status="RESEARCH READING (no approved weekly swing or break rule); context only, never a gate",
               evidence=["C1/C2/C3 weekly (research)", "Williams W1/W2/W3 ladder", "higher_layers previous-week extremes"],
               compare=["Build 1 W1+P-B12 sequence without break (= 'observed' sequence of the selected source)"]),
    "1d": dict(selected="protected_context.ProtectedSequence(1d): planner.structure.swings 3/110/6 + structure P-B12; "
                        "protection retained through mixed until planner.broke P-B10/P-B11",
               status="existing approved daily rule (planner); protection-retention is the package's research layer",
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


class ReadOnlyStore(CandleStore):
    """The existing CandleStore, read only: every write path refuses; day files parsed once per process."""
    _cache: dict = {}

    def read_day(self, tf, day):
        k = (str(self.folder), tf, day)
        if k not in self._cache:
            self._cache[k] = super().read_day(tf, day)
        return list(self._cache[k])

    def _write_day(self, *a, **k):
        raise PermissionError("read-only research store")

    def add(self, *a, **k):
        raise PermissionError("read-only research store")

    replace_with_fuller = relabel = compress_old = remove_leftover_temp_files = note_gap = record_gap = add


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

def hourly_movement(state, direction, trend):
    """The single hourly movement mapping (identical to strategies/common.py hourly_movement and
    level_reversal_hourly_movement on the release candidate): established trend's direction; a temporary correction's
    corrected trend; an emerging trend's and a developing reversal's own direction; otherwise none."""
    if state == EST_UP:
        return "up"
    if state == EST_DOWN:
        return "down"
    d = trend if state == CORRECTION else direction if state in (EMERGING, REVERSAL) else None
    return d if d in ("up", "down") else None


class H1Layer:
    """analyser.context.ContextEngine stepped one finished 5-minute candle at a time, hourly layer only (its journey,
    regime, higher layers and composition are not worked out: none feeds the hourly classifier) - the same subclass
    the Breakout hourly-range setup uses. structure(t) maps the classifier exactly as Build 1's H1Provider did.

    Retirement of Breakout's own engine (strategies/breakout/hourly_range.py HourlyRangeSource, branch
    breakout-hourly-range-20261220 dade8a8): it steps this same ContextEngine subclass, and the 20 Dec agreement check
    (research/breakout_agreement_20261220/out/agreement.md) found 0 disagreements over 11,524 candles (state,
    direction, edges, anchor, 109 = 109 breakout events, 105 setup boxes). Breakout reads last_break here (persistence 2,
    the approved two closes, unchanged); no behaviour change. Design note: the 9 Dec live run showed a one-candle
    timing difference at an hour mark because two engines read the candle store at different moments; with one engine
    stepped once per finished 5-minute candle there is one read and that difference cannot arise. Retiring the
    second engine also removes about 46% of the published engine's CPU per candle."""
    SRC = "analyser.context.ContextEngine hourly layer (HourlyView/HourlyClassifier)"
    BREAK_DETAIL = "breakout confirmed"

    def __init__(self, s, store):
        from analyser.context import ContextEngine

        class HourlyLayerOnly(ContextEngine):
            def _journey(self, steps, extra):
                return None

            def _higher_at(self, mark):
                return None

            def _compose(self, as_of, m5):
                return None
        self.s = s
        self.eng = HourlyLayerOnly(s, store)
        self._prev_state = None
        self._box = None
        self.anchor = None
        self.ranging_since = None
        self.last_break = None              # the last confirmed breakout (Breakout's HourlyBreak fields)
        self.events: list = []

    def step(self, c):
        eng = self.eng
        eng.advance(c.end)
        if eng.anchor != self.anchor:       # rebuilt from a new anchor (each new trading week): events start again
            self.anchor, self.ranging_since = eng.anchor, None
        brk = None
        for t, e in eng.take_hourly_events():
            if e.get("kind") != "state change":
                continue
            to = str(e.get("to", ""))
            self.events.append((t, to, str(e.get("detail", ""))))
            if to.startswith(RANGING):
                self.ranging_since = t
            elif (t == c.start and str(e.get("from", "")).startswith(RANGING) and to.startswith(EMERGING)
                  and str(e.get("detail", "")).startswith(self.BREAK_DETAIL)):
                brk = (to, str(e["detail"]))
        cls = eng.cls
        if brk is not None and cls is not None and cls.origin_box is not None:
            top, bottom, _ = cls.origin_box
            since = self.ranging_since if self.ranging_since is not None and self.ranging_since <= c.start else None
            self.last_break = dict(at=c.end, direction="up" if brk[0].endswith("(up)") else "down", top=top,
                                   bottom=bottom, since=since, reason=brk[1])
        return cls

    def record(self):
        cls = self.eng.cls
        if cls is None:
            return dict(state=None, direction=None, trend=None, since=None, moving=None, upper=None, lower=None,
                        origin_box=None)
        return dict(state=cls.state, direction=cls.direction, trend=cls.trend, since=self.eng.since,
                    moving=hourly_movement(cls.state, cls.direction, cls.trend), upper=cls.upper, lower=cls.lower,
                    origin_box=cls.origin_box, consolidation=cls.consolidating)

    def structure(self, t) -> Structure:
        cls, view = self.eng.cls, self.eng.view
        h = view.at(t, cls.failed)
        kw = {}
        if h.highs:
            kw["swing_high"] = Reference(h.highs[-1].price, h.highs[-1].known_utc, "1h swing high", h.highs[-1].candle_utc)
        if h.lows:
            kw["swing_low"] = Reference(h.lows[-1].price, h.lows[-1].known_utc, "1h swing low", h.lows[-1].candle_utc)
        inval = cls.state == REVERSAL and self._prev_state != REVERSAL
        self._prev_state = cls.state
        box = None
        if cls.state == RANGING and cls.upper is not None and cls.lower is not None and cls.lower < cls.upper:
            box = (cls.upper, cls.lower, t)
        elif cls.state == EMERGING and cls.origin_box is not None:
            box = cls.origin_box
        if box is not None and box[1] < box[0]:
            if self._box is None or (box[0], box[1]) != self._box[:2]:
                self._box = (box[0], box[1], t)
            return Structure("1h", t, "range", self.SRC, upper=Reference(box[0], self._box[2], "1h range top"),
                             lower=Reference(box[1], self._box[2], "1h range bottom"), invalidates_previous=inval, **kw)
        if h.enough and h.sequence in ("up", "down"):
            hs, ls = h.highs, h.lows
            o, p = (ls[0], ls[-1]) if h.sequence == "up" else (hs[0], hs[-1])
            return Structure("1h", t, h.sequence, self.SRC, Reference(o.price, o.known_utc, "1h origin swing", o.candle_utc),
                             Reference(p.price, p.known_utc, "1h protecting swing", p.candle_utc),
                             invalidates_previous=inval, **kw)
        return Structure("1h", t, "mixed" if h.enough else "unknown", self.SRC, invalidates_previous=inval, **kw)

    def range_published(self):
        """hourly_range.HourlyRangeProvider's publication rule on this same classifier (state RANGING with ordered
        bounds): (lower, upper) or None. Parity with the unchanged provider is tested."""
        cls = self.eng.cls
        if cls is not None and cls.state == RANGING and cls.lower is not None and cls.upper is not None \
                and cls.lower < cls.upper:
            return cls.lower, cls.upper
        return None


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
        self.h1p = H1Layer(s, store)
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

    def five_minute_close(self, c, ticks, marks=()):
        """One completed M5 bar: price first (its ticks, or the bar at its end), then structure known at c.end.
        marks: decision times inside (c.start, c.end): the full assessment is recorded after the ticks up to each
        mark (higher structure as at the previous close); a mark equal to c.end is recorded by the caller after the
        close."""
        side = self.s.chart.price
        if self.prev5 is not None and c.start != self.prev5.end:
            self.rc.quote_gap(c.start)
            self.range_on = False
            self.trace.append(dict(t=c.start.isoformat(), tf="*", kind="gap", price=None, ref=None,
                                   detail=f"no M5 bars {self.prev5.end.isoformat()}..{c.start.isoformat()}",
                                   phase=None, via="store"))
        if ticks:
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


def open_store(folder=None):
    """The server's broker candle store, read only (research: adapters.STORE, which a harness may repoint)."""
    if folder is None:
        import adapters as A
        folder = A.STORE
    return ReadOnlyStore(Path(folder), 10 ** 6)


def run(start: datetime, end: datetime, warm: timedelta = timedelta(days=7), ticks: bool = False,
        snapshot_every: timedelta = timedelta(hours=1), local: bool = False, evidence: bool = True,
        at_times=(), higher: bool = False):
    """The shared assessment over [start - warm, end]. Returns (observer, rows): rows are (time, side_by_side) at every
    snapshot_every from start; observer.marked holds (time, assessment()) at each of at_times
    (with the Market Intelligence higher layers when higher=True)."""
    import adapters as A                # research harness only (worktree settings, tick-log reader, loaders)
    s = A.settings()
    st = open_store()
    w0 = start - warm
    m5, h1, h4 = A.load(s, st, w0, end)
    ob = FiveScaleObserver(s, st, h1, h4, evidence=evidence)
    if local:
        attach_local(ob)
    ob.h4f = {t: ds for t, ds, _, _ in h4_facts(s, h4, w0, end)}
    starts = [c.start for c in m5]
    ends = [c.end for c in m5]
    all_starts = [c.start for c in st.read_range("5m", w0 - timedelta(days=14), end)]

    def read_point(c):                  # the first M5 close at or after the builder's availability
        av = available_at(s, c, all_starts)
        i = bisect_left(ends, av)
        return ends[i] if i < len(ends) else None
    ob.d1_by_end, ob.w1_by_end, ob.late_candles = {}, {}, []
    for tf, dst in (("1d", ob.d1_by_end), ("1w", ob.w1_by_end)):
        for c in st.read_range(tf, w0 - timedelta(days=21), end):
            if c.end <= end and available_at(s, c, all_starts) >= w0:
                rp = read_point(c)
                if rp is not None:
                    dst[rp] = c
                    if rp != c.end:
                        ob.late_candles.append((tf, c.end, rp, c.parts, c.expected_parts))
    warm_start(s, st, ob, w0, h4, m5_starts=all_starts)
    rows = []
    nxt = start
    ob.readings = {tf: A.Recorder() for tf in FRAMES}
    ob.m5 = m5
    ob.tick_bars = 0
    ob.marks_higher = higher
    at_times = sorted(t for t in at_times if t > w0)
    ai = 0
    for c in m5:
        tk = A.ticks_between(c.start, c.end) if ticks else []
        ob.tick_bars += bool(tk)
        inside = []
        while ai < len(at_times) and at_times[ai] <= c.end:
            if at_times[ai] > c.start and at_times[ai] < c.end:
                inside.append(at_times[ai])
            elif at_times[ai] <= c.start:
                ob.marked.append((at_times[ai], ob.assessment(at_times[ai], higher=higher)))
            ai += 1
        if inside:
            ob.five_minute_close(c, tk, inside)
        else:
            ob.five_minute_close(c, tk)        # (attach_local / earlier_watch wrap the two-argument form)
        if ai and at_times[ai - 1] == c.end:
            ob.marked.append((c.end, ob.assessment(c.end, higher=higher)))
        for tf in FRAMES:
            ob.readings[tf].put(c.end, A.readings_of(ob.ctx, tf))
        if c.end >= nxt and c.end >= start:
            rows.append((c.end, ob.side_by_side()))
            while nxt <= c.end:
                nxt += snapshot_every
    return ob, rows


class Live:
    """THE entry point for the engine and the strategies (one interface, one code path with run()).

    Live(start) builds the shared assessment as at `start` from the stores (every weekly/daily candle available before
    it, the planner's 4-hour reads over the last four weeks). Then step(c, ticks) once per finished 5-minute candle,
    with the broker ticks received during it, exactly as the price service finishes candles; the higher candles that
    the builder has stored by c.end are read at that step. Read with assessment(), hourly(), premise(tf, direction) and
    expectation.inspect(live.ob.rc, scenario). Tick-by-tick behaviour between closes belongs to the PMA."""

    def __init__(self, start, *, evidence=True, settings=None, store=None, higher=False):
        from planner.measure import four_hour_from_hourly
        if settings is None:
            import adapters as A        # research harness default; the engine passes its own settings
            settings = A.settings()
        self.s = settings
        self.st = store or open_store()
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

    def _higher_due(self, t):
        st, s = self.st, self.s
        known = [x for x in self.m5_starts if x + timedelta(minutes=5) <= t]
        due = []
        for tf in ("1d", "1w"):
            for c in st.read_range(tf, t - timedelta(days=21), t):
                if (tf, c.end) not in self.fed and c.end <= t and available_at(s, c, known) <= t:
                    due.append(c)
        return sorted(due, key=lambda c: (c.end, c.timeframe != "1d"))

    def step(self, c, ticks=(), marks=()):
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
        ob.five_minute_close(c, list(ticks), inside) if inside else ob.five_minute_close(c, list(ticks))
        if t in marks:
            ob.marked.append((t, ob.assessment(t, higher=ob.marks_higher)))
        self.clock = t
        return ob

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


def dump(path, obj):
    path.write_text(json.dumps(obj, default=jsonable, indent=1))


# ---- Build 1b: episodes on the frame's latest Williams W1 reference against its leg (PREREGISTRATION_BUILD1B) ------

class LocalEpisodes:
    """Same episode rules as Episodes, but the reference is the latest W1 formation AGAINST the frame's established
    leg known at the moment (W1 low for an up leg, W1 high for a down leg). Bar-only: close beyond -> held episode;
    wick beyond, close inside -> failed visit."""

    def __init__(self, ctx, ledgers):
        self.ctx, self.ledgers = ctx, ledgers
        self.open: dict = {}
        self.closed: list[dict] = []
        self.raw = 0

    def ref(self, tf):
        leg = self.ctx.frames[tf].leg
        if leg is None or leg.invalidated:
            return None, None
        side = "low" if leg.direction == "up" else "high"
        w1 = [p for p in self.ledgers[tf].history if p.rank == 1 and p.ref.side == side]
        return (w1[-1], leg.direction) if w1 else (None, leg.direction)

    def _beyond(self, d, price, ref):
        return price < ref if d == "up" else price > ref

    def _close(self, tf, t, how):
        ep = self.open.pop(tf)
        ep.update(resolved=t, how=how)
        self.closed.append(ep)

    def observe(self, t, price):
        """A tick (chart-side price)."""
        for tf in self.ctx.frames:
            p, d = self.ref(tf)
            ep = self.open.get(tf)
            if ep is not None and (p is None or ep["ref_id"] != p.ref.id or ep["leg"] != d):
                self._close(tf, t, "superseded:reference_or_leg")
                ep = None
            if p is None:
                continue
            b = self._beyond(d, price, p.ref.price)
            if ep is None and b:
                self.raw += 1
                self.open[tf] = dict(tf=tf, opened=t, open_price=price, ref=p.ref, ref_id=p.ref.id, leg=d,
                                     crossings=1, held_reported=False, mode="tick", inside=False)
            elif ep is not None:
                if b and ep["inside"]:
                    ep["crossings"] += 1
                    self.raw += 1
                ep["inside"] = not b

    def m5_close(self, t, close, high, low, bar_mode):
        for tf in self.ctx.frames:
            p, d = self.ref(tf)
            ep = self.open.get(tf)
            if ep is not None and (p is None or ep["ref_id"] != p.ref.id or ep["leg"] != d):
                self._close(tf, t, "superseded:reference_or_leg")
                ep = None
            if p is None:
                continue
            if bar_mode and ep is None:
                if self._beyond(d, close, p.ref.price):
                    self.open[tf] = dict(tf=tf, opened=t, open_price=close, ref=p.ref, ref_id=p.ref.id, leg=d,
                                         crossings=1, held_reported=True, held_at=t, mode="bar", inside=False)
                elif self._beyond(d, low if d == "up" else high, p.ref.price):
                    self.closed.append(dict(tf=tf, opened=t, open_price=low if d == "up" else high, ref=p.ref,
                                            ref_id=p.ref.id, leg=d, crossings=1, held_reported=False, mode="bar",
                                            resolved=t, how="m5_close_inside"))
                continue
            if ep is None:
                continue
            if not self._beyond(d, close, p.ref.price):
                self._close(tf, t, "m5_close_inside")
            elif not ep["held_reported"]:
                ep["held_reported"], ep["held_at"] = True, t


def attach_local(ob):
    ob.local = LocalEpisodes(ob.ctx, ob.ledgers)
    q, f = ob.quote, ob.five_minute_close

    def quote(t, bid, offer):
        q(t, bid, offer)
        if offer >= bid:
            ob.local.observe(t, bid if ob.s.chart.price == "sell" else offer)

    def five(c, ticks):
        f(c, ticks)
        side = ob.s.chart.price
        ob.local.m5_close(c.end, getattr(c, f"{side}_close"), getattr(c, f"{side}_high"), getattr(c, f"{side}_low"),
                          bar_mode=not ticks)
    ob.quote, ob.five_minute_close = quote, five
    return ob
