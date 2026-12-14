"""The owner's Bollinger extreme exception for STP zone entry (owner, 14 December 2026: "the only additional strategic
assessment": a BUY at the upper Bollinger extreme, a SELL at the lower one, where momentum and RSI should establish
whether continuation remains credible or exhaustion is evident). INTEGRATION POINT ONLY: no rule is specified yet, so
nothing is refused here. trading/stp_zone_entry.py calls extreme_exception() for every entry it is about to send, after
STP's own checks and before the safety rules; a non-empty answer is a temporary refusal, recorded with its reason and
reassessed on the next tick.

The rule proposed for the owner's approval (implementation report, section 7), with every number an existing
approved setting and none of its own:
  1. adverse extreme: on the last FINISHED 5-minute candle before the tick (chart price; [indicators]
     bollinger_periods 20, bollinger_std_devs 2: prices/indicators.py bollinger), a BUY whose ask is at or above the
     upper band, a SELL whose bid is at or below the lower band. Anywhere else: no exception, the zone decides;
  2. at the adverse extreme, EXHAUSTION EVIDENT when both: (a) the planner's momentum-weakening rule (planner/assess.py:
     the MACD histogram moving towards zero for [planner] macd_weakening_candles = 3 candles in a row) holds on the
     5-minute MACD ([indicators] 35/45/30), and (b) the chart's RSI 3 is beyond its line in the trade's direction
     ([indicators] rsi_upper_line 70 for a BUY, rsi_lower_line 30 for a SELL). CONTINUATION CREDIBLE otherwise;
  3. exhaustion evident: no entry on this tick (a temporary refusal: the visit stays open, so a later tick in the zone
     away from the extreme may still enter); continuation credible: enter.
Evidence (autobot_reports stp_entry_location_20261213, sections 3 and 4): adverse-extreme entries were 0-8% of trades
with a share of losing pips close to their share of trades; no momentum or RSI measure separated winners from losers
there outside the sample it was chosen on (AUC about 0.5). The owner decides whether and in which form to activate it;
until then this returns None and nothing is refused."""

from __future__ import annotations

from datetime import datetime
from typing import Any


def extreme_exception(settings: Any, store: Any, direction: str, tick: Any, now: datetime) -> str | None:
    """Why this entry must wait at a Bollinger extreme, or None. Not specified yet: always None."""
    return None
