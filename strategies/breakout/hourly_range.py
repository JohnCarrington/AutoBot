"""BREAKOUT_HOURLY_RANGE_SETUP (off if left out; owner's programme: Market Intelligence structure replaces the Market
Analyser as the breakout's trigger: "it is a breakout of a range strategy", "breakout should watch both").

The breakout's setup comes from the Market Context's HOURLY layer (analyser/context.py, analyser/context_hourly.py, the
classifier it reuses), unchanged: the layer's own state change from "ranging" to "emerging trend"
whose detail starts "breakout confirmed" (persistence_candles, 2, closes beyond the range's top or bottom). The
5-minute candle whose close completes that confirmation is the breakout candle; the direction is the layer's. The
setup records the range the layer broke out of (the classifier's origin_box: the top and bottom the closes were
counted against, as known before the break) and when the layer's ranging state began.

WHERE IT IS READ. Not from the published context (published_before): the price service publishes the context only
after its last candle, and keeps the last few, so a candle stepped in a batch (a start-up, or a candle stored late with
the next) has no published context of its own, and a missed update gives none at all. The strategies instead step the
Market Context's own engine (ContextEngine, the same code, from the same anchor: the open of the previous trading week)
on the stored candles, one candle at a time, the hourly layer only (its journey, regime and higher layers are not
needed and not worked out). So a live run, a restart and a replay give the same breakout candles. Reads the candle
store only; writes nothing; never contacts the broker. A failure gives no setup (a warning, once): never stops the
strategies.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from analyser.states import DOWN, EMERGING, RANGING, UP, switch_on   # the hourly layer's states use the same words

log = logging.getLogger("autobot.strategies.breakout")
BREAK_DETAIL = "breakout confirmed"


def hourly_range_on(settings: Any) -> bool:
    return switch_on(settings, "breakout_hourly_range_setup")


@dataclass(frozen=True)
class HourlyBreak:
    """The hourly layer's confirmed breakout from its range on one 5-minute candle."""
    direction: str                  # up / down (the hourly layer's)
    top: Decimal                    # the range broken out of, as known before the break
    bottom: Decimal
    since: datetime | None          # when the layer's ranging state began (None: before the anchor's rebuild saw it)
    reason: str                     # the layer's own detail ("breakout confirmed: 2 closes above the range top ...")


def hourly_layer_engine(settings: Any, store: Any) -> Any:
    """The Market Context engine (analyser.context.ContextEngine, imported only here, while the switch is on) stepping
    its hourly layer only: the same anchor, view, compression reading and classifier (ContextEngine.advance,
    unchanged); the journey, the regime and the higher layers are not worked out (none of them feeds the hourly
    classifier)."""
    from analyser.context import ContextEngine

    class HourlyLayerOnly(ContextEngine):
        def _journey(self, steps: list, extra: list) -> None:
            return None

        def _higher_at(self, mark: datetime) -> None:
            return None

        def _compose(self, as_of: datetime, m5: Any) -> None:
            return None

    return HourlyLayerOnly(settings, store)


class HourlyRangeSource:
    """at(c): the hourly layer's confirmed breakout from a range on the finished 5-minute candle c, or None. Give it
    every finished candle in time order (StrategyRunner.step)."""

    def __init__(self, settings: Any, store: Any):
        self.s, self.store = settings, store
        self._fresh()
        self.warned = False

    def _fresh(self) -> None:
        self.eng = hourly_layer_engine(self.s, self.store)
        self.ranging_since: datetime | None = None
        self.anchor: datetime | None = None

    def at(self, c: Any) -> HourlyBreak | None:
        try:
            return self._at(c)
        except Exception as e:                          # noqa: BLE001 - never stop the strategies
            if not self.warned:
                log.warning("Breakout hourly range setup: the hourly layer could not be read (%s): no setup.", e)
                self.warned = True
            self._fresh()                               # a part-stepped engine is never reused: the next candle
            return None                                 # rebuilds it from its anchor (as a restart does)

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
        return HourlyBreak(UP if found[0].endswith(f"({UP})") else DOWN, top, bottom, since, found[1])
