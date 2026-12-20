"""BREAKOUT_HOURLY_RANGE_SETUP (off if left out; owner's programme: Market Intelligence structure replaces the Market
Analyser as the breakout's trigger: "it is a breakout of a range strategy", "breakout should watch both").

The breakout's setup is the SHARED hourly layer's confirmed breakout from its range (market_structure/hourly.py,
owner, 20 December 2026: "Do not create additional independent copies of market structure or directional
assessment"). The Breakout's own engine (HourlyRangeSource, dade8a8) is retired onto it: the shared layer is the same
Market Context hourly layer (analyser.context.ContextEngine, hourly layer only, from the same anchor), stepped by the
same code, so the setups, boxes and entries are identical (persistence 2 closes, unchanged;
tests/functional/test_market_structure_shared_20261220.py). The names below are kept for the strategy runner and
its tests: HourlyRangeSource IS the shared layer.
"""

from __future__ import annotations

from typing import Any

from analyser.states import switch_on
from market_structure.hourly import BREAK_DETAIL, HourlyBreak, HourlyLayer, hourly_layer_engine  # noqa: F401

HourlyRangeSource = HourlyLayer         # retired onto the shared hourly layer (no second engine)


def hourly_range_on(settings: Any) -> bool:
    return switch_on(settings, "breakout_hourly_range_setup")
