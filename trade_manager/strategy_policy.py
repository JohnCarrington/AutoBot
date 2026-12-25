"""Versioned strategy-specific exits, independent of entry signal generation."""
from decimal import Decimal as D
from strategies.common import SLOW_GRIND, DIRECT_MOVEMENT, LEVEL_REVERSAL, RANGE_TRADE

# stop, target, trail activation, trail distance (pips)
POLICIES = {
    SLOW_GRIND: (D(10), D(40), None, None),
    DIRECT_MOVEMENT: (D(25), D(70), D(20), D(20)),
    LEVEL_REVERSAL: (D(12), None, D(20), D(20)),
    RANGE_TRADE: (D(20), D(50), None, None),
}

POLICY_ID = "strategy-specific-v1"

def enabled(settings):
    return getattr(getattr(settings, "switches", None), "strategy_specific_management", False) is True

def policy_for(settings, strategy):
    return POLICIES.get(strategy) if enabled(settings) else None

def revised(t):
    return getattr(t, "management_policy", None) == POLICY_ID and t.strategy in POLICIES

def apply_plan(t, policy):
    if policy == POLICY_ID and t.strategy in POLICIES:
        t.management_policy = POLICY_ID
        stop, target, _, _ = POLICIES[t.strategy]
        # A restored/adopted fill may carry the broker’s actual stop distance. Keep
        # that confirmed geometry; the tick policy also enforces its intended floor.
        t.take_profit_pips = target
        t.lock = t.trail_from = t.break_even_after = t.half_at_pips = t.partials = t.protect = None
        t.level_close = t.ladder = t.targets_on_chart = t.break_even_on_chart = t.room_wait = False
        t.band_close = D(0)
        t.bars = 1
    return t
