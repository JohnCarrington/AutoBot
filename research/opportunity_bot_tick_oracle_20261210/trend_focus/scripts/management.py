"""Profit-protection trade management.

One function: `protect_plus_trail(initial_sl, protect_at, protect_lock, trail_pip)`.

Lifecycle inside a trade:
  1. Initial protective stop at entry − initial_sl pips (long) or entry + initial_sl
     pips (short). Hits early = book the loss.
  2. Once running pnl >= `protect_at` pips, move the stop to entry + `protect_lock`
     pips (positive = lock-in). The stop can ONLY move forward in favour of the
     trade; never backward.
  3. Separately, a trailing stop at `trail_pip` from the running peak is always
     active. Whichever (fixed-protect / trailing) implies a tighter stop at any
     time governs the exit. Trailing never widens.
  4. "Broker minimum stop distance": the protective lock is only engaged if the
     current price is at least `broker_min_stop_pip` pips above the lock level
     (for long), ensuring the broker would accept the new stop at that price.

Exit reasons:
  initial_stop     stop at entry - initial_sl hit before protect_at was reached
  protect_hit       protect-lock level was hit after activation (trade still profitable)
  trail_hit         trailing stop (peak - trail_pip) hit
  deadline         time exit
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))
from common import PIP, NS, SLIP


def protect_plus_trail(initial_sl: float, protect_at: float, protect_lock: float,
                        trail_pip: float, broker_min_stop_pip: float = 10.0):
    """Returns an exit_fn usable by common.execute()."""
    def fn(i, bid_i, ask_i, ts_i, state):
        pnl = state["running_pnl_pip"]
        # 1. Check protect activation (one-way, never deactivates)
        if not state.get("protected") and pnl >= protect_at:
            # Only activate if current price is at least broker_min_stop_pip above the lock level
            if pnl - protect_lock >= broker_min_stop_pip:
                state["protected"] = True
                state["lock_at"] = protect_lock
            # else: too close to the broker min stop — defer
        # 2. If protected, check whether the lock level has been hit
        if state.get("protected"):
            if pnl <= state["lock_at"]:
                px = bid_i if state["side"] == +1 else ask_i
                return ("protect_hit", px)
        else:
            # 3. Initial stop (only before protect activated)
            if pnl <= -initial_sl:
                px = bid_i if state["side"] == +1 else ask_i
                return ("initial_stop", px)
        # 4. Trailing stop (always active once in profit; typically wider than protect)
        if state["side"] == +1:
            dd = (state["peak"] - bid_i) / PIP
            if dd >= trail_pip: return ("trail_hit", bid_i)
        else:
            surge = (ask_i - state["trough"]) / PIP
            if surge >= trail_pip: return ("trail_hit", ask_i)
        return None
    return fn


# Preset variants (initial_sl, protect_at, protect_lock, trail)
PRESETS = {
    "PM1_sl15_at25_lock10_trail30": (15, 25, 10, 30),
    "PM2_sl10_at20_lock10_trail30": (10, 20, 10, 30),
    "PM3_sl20_at30_lock10_trail30": (20, 30, 10, 30),
    "PM4_sl15_at20_lock10_trail25": (15, 20, 10, 25),
    "PM5_sl15_at20_lock10_trail40": (15, 20, 10, 40),
    "PM6_sl12_at22_lock10_trail30": (12, 22, 10, 30),
}


def preset(name: str):
    return protect_plus_trail(*PRESETS[name])
