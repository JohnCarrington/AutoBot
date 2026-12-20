"""The shared hourly layer: the ONE place the strategies read the hourly structure (owner, 20 December 2026: "Do not
create additional independent copies of market structure or directional assessment").

It is the Market Context's own hourly layer, unchanged: analyser.context.ContextEngine (the same anchor, the open of
the previous trading week; the same view, compression reading and classifier, analyser/context_hourly.py and
structure_watch/classify.py) stepped one finished 5-minute candle at a time, hourly layer only (its journey, regime,
higher layers and composition are not worked out: none of them feeds the hourly classifier). Nothing here is a new
rule or a new number.

What it gives:
  - at(c): the layer's confirmed breakout from its range on the finished 5-minute candle c (the Breakout setup,
    BREAKOUT_HOURLY_RANGE_SETUP): the state change from "ranging" to "emerging trend" whose detail starts "breakout
    confirmed" (persistence_candles, 2 closes, the approved setting, unchanged), with the range it broke out of (the
    classifier's origin_box) and when the ranging state began. This was strategies/breakout/hourly_range.py's own
    engine (HourlyRangeSource, dade8a8); that engine is retired onto this one with the same code path, so the setups,
    boxes and entries are identical (tests/functional/test_market_structure_shared_20261220.py).
  - hourly_movement(state, direction, trend): the single hourly movement mapping (an established trend's direction; a
    temporary correction's corrected trend; an emerging trend's and a developing reversal's own direction; otherwise
    none). Level Reversal's rule 3 (L2(a), LEVEL_REVERSAL_HOURLY_STRUCTURE) reads it.
  - record() and structure(t): the hourly scale of the five-scale assessment (market_structure/htf.py).

Timing (design note). On 9 Dec the live run showed a one-candle difference at an hour mark between the Breakout's
engine and the published Market Context, because two engines read the candle store at different moments. One engine,
stepped once per finished candle, makes one read; the difference cannot arise. Retiring the second engine also saves
about 46% of the published engine's CPU per candle (agreement check, 20 Dec 2026).

Reads the candle store only; writes nothing; never contacts the broker. A failure gives no setup (a warning, once) and
the next candle rebuilds the engine from its anchor, as a restart does: it never stops the strategies.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from analyser.states import DOWN, EMERGING, RANGING, UP
from structure_watch.classify import CORRECTION, EST_DOWN, EST_UP, REVERSAL

from .movement import Reference, Structure

log = logging.getLogger("autobot.market_structure.hourly")
BREAK_DETAIL = "breakout confirmed"
SOURCE = "analyser.context.ContextEngine hourly layer (HourlyView/HourlyClassifier)"

# The hourly classifier's own state names (structure_watch/classify.py), re-exported for the strategies' readers.
HOURLY_EST_UP, HOURLY_EST_DOWN, HOURLY_CORRECTION = EST_UP, EST_DOWN, CORRECTION
HOURLY_EMERGING, HOURLY_REVERSAL, HOURLY_RANGING = EMERGING, REVERSAL, RANGING


def hourly_movement(state: Any, direction: Any, trend: Any) -> str | None:
    """The direction the hourly structure is moving in (UP / DOWN), or None: an established trend's direction; a
    temporary correction's corrected trend (its `trend`, not the correction's own `direction`); an emerging trend's and
    a developing reversal's own direction; ranging and not enough structure: none."""
    if state == EST_UP:
        return UP
    if state == EST_DOWN:
        return DOWN
    d = trend if state == CORRECTION else direction if state in (EMERGING, REVERSAL) else None
    return d if d in (UP, DOWN) else None


def movement_of(hourly: Any) -> str | None:
    """hourly_movement read from an hourly view object (the published context's `hourly`, or None)."""
    return hourly_movement(getattr(hourly, "state", None), getattr(hourly, "direction", None),
                           getattr(hourly, "trend", None))


@dataclass(frozen=True)
class HourlyBreak:
    """The hourly layer's confirmed breakout from its range on one 5-minute candle."""
    direction: str                  # up / down (the hourly layer's)
    top: Decimal                    # the range broken out of, as known before the break
    bottom: Decimal
    since: datetime | None          # when the layer's ranging state began (None: before the anchor's rebuild saw it)
    reason: str                     # the layer's own detail ("breakout confirmed: 2 closes above the range top ...")


def hourly_layer_engine(settings: Any, store: Any) -> Any:
    """The Market Context engine (analyser.context.ContextEngine, imported only here) stepping its hourly layer only:
    the same anchor, view, compression reading and classifier (ContextEngine.advance, unchanged)."""
    from analyser.context import ContextEngine

    class HourlyLayerOnly(ContextEngine):
        def _journey(self, steps: list, extra: list) -> None:
            return None

        def _higher_at(self, mark: datetime) -> None:
            return None

        def _compose(self, as_of: datetime, m5: Any) -> None:
            return None

    return HourlyLayerOnly(settings, store)


class HourlyLayer:
    """The shared hourly layer. Give it every finished 5-minute candle in time order: at(c) (the strategies'
    StrategyRunner.step, and the five-scale assessment) steps it and returns the confirmed breakout on c, or None."""

    def __init__(self, settings: Any, store: Any):
        self.s, self.store = settings, store
        self.warned = False
        self._fresh()

    def _fresh(self) -> None:
        self.eng = hourly_layer_engine(self.s, self.store)
        self.ranging_since: datetime | None = None
        self.anchor: datetime | None = None
        self.last_break: dict | None = None             # the last confirmed breakout (HourlyBreak's fields + at)
        self._prev_state = None
        self._box = None

    def at(self, c: Any) -> HourlyBreak | None:
        try:
            return self._at(c)
        except Exception as e:                          # noqa: BLE001 - never stop the strategies
            if not self.warned:
                log.warning("Shared hourly layer: the hourly layer could not be read (%s): no setup.", e)
                self.warned = True
            self._fresh()                               # a part-stepped engine is never reused: the next candle
            return None                                 # rebuilds it from its anchor (as a restart does)

    step = at                                           # the five-scale assessment's name for the same call

    def _at(self, c: Any) -> HourlyBreak | None:
        eng = self.eng
        if eng.done_until is not None and c.end <= eng.done_until and eng.anchor == eng.anchor_for(c.end):
            return None                                 # already stepped (never in time order): nothing new
        eng.advance(c.end)
        if eng.anchor != self.anchor:                   # rebuilt from a new anchor: its events start again
            self.anchor, self.ranging_since = eng.anchor, None
        found = None
        for t, e in eng.take_hourly_events():           # every candle stepped since the last call, in order
            if e.get("kind") != "state change":
                continue
            to = str(e.get("to", ""))
            if to.startswith(RANGING):
                self.ranging_since = t
            elif (t == c.start and str(e.get("from", "")).startswith(RANGING) and to.startswith(EMERGING)
                  and str(e.get("detail", "")).startswith(BREAK_DETAIL)):
                found = (to, str(e["detail"]))
        if found is None or eng.cls is None or eng.cls.origin_box is None:
            return None
        top, bottom, _ = eng.cls.origin_box             # c is the last candle stepped: its break's own box
        since = self.ranging_since if self.ranging_since is not None and self.ranging_since <= c.start else None
        b = HourlyBreak(UP if found[0].endswith(f"({UP})") else DOWN, top, bottom, since, found[1])
        self.last_break = dict(at=c.end, direction=b.direction, top=b.top, bottom=b.bottom, since=b.since,
                               reason=b.reason)
        return b

    # ---- the hourly scale of the five-scale assessment ---------------------------------------------------------------

    @property
    def cls(self) -> Any:
        return self.eng.cls

    def record(self) -> dict:
        cls = self.eng.cls
        if cls is None:
            return dict(state=None, direction=None, trend=None, since=None, moving=None, upper=None, lower=None,
                        origin_box=None)
        return dict(state=cls.state, direction=cls.direction, trend=cls.trend, since=self.eng.since,
                    moving=hourly_movement(cls.state, cls.direction, cls.trend), upper=cls.upper, lower=cls.lower,
                    origin_box=cls.origin_box, consolidation=cls.consolidating)

    def structure(self, t: datetime) -> Structure:
        """The classifier mapped to a structure fact: a ranging box (or an emerging trend's origin box) is a range;
        the first developing reversal is the confirmed invalidation event; otherwise the view's swing sequence."""
        cls, view = self.eng.cls, self.eng.view
        h = view.at(t, cls.failed)
        kw = {}
        if h.highs:
            kw["swing_high"] = Reference(h.highs[-1].price, h.highs[-1].known_utc, "1h swing high",
                                         h.highs[-1].candle_utc)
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
            return Structure("1h", t, "range", SOURCE, upper=Reference(box[0], self._box[2], "1h range top"),
                             lower=Reference(box[1], self._box[2], "1h range bottom"), invalidates_previous=inval,
                             **kw)
        if h.enough and h.sequence in ("up", "down"):
            hs, ls = h.highs, h.lows
            o, p = (ls[0], ls[-1]) if h.sequence == "up" else (hs[0], hs[-1])
            return Structure("1h", t, h.sequence, SOURCE,
                             Reference(o.price, o.known_utc, "1h origin swing", o.candle_utc),
                             Reference(p.price, p.known_utc, "1h protecting swing", p.candle_utc),
                             invalidates_previous=inval, **kw)
        return Structure("1h", t, "mixed" if h.enough else "unknown", SOURCE, invalidates_previous=inval, **kw)

    def range_published(self) -> tuple | None:
        """The hourly range as published (state RANGING with ordered bounds): (lower, upper) or None."""
        cls = self.eng.cls
        if cls is not None and cls.state == RANGING and cls.lower is not None and cls.upper is not None \
                and cls.lower < cls.upper:
            return cls.lower, cls.upper
        return None
