"""Slow-grind trend follower (SG) — the fifth strategy.

Recognition:
  Over a rolling W-minute window, a slow grind is present when:
    - Net directional move |bid[i] - bid[i-W]| >= N pips, AND
    - Max adverse excursion from the window-start price <= A pips
      (i.e., price moved steadily in one direction with minimal counter-trend
      retracement from the starting level).

Defaults (derived from reverse-engineering of slow-grind legs on 10
research days, particularly those missed by M on next5 days):
    W = 60 min      (same lookback as M)
    N = 15 pips     (half of M's 30 - catches moves below M's threshold)
    A = 5 pips      (strict adverse-from-start limit)

Event-based re-arm (same pattern as v3 M):
  Each direction armed/disarmed independently.  After firing, re-arm only
  when the condition has been continuously False for W minutes — matching
  the strategy's own lookback.  No wall-clock cooldown.

Management (per operator brief: "cut losers, protect +10 when feasible,
retain runners"):
  init_sl       = 15 pips    (cut losers, matches F convention)
  protect_at    = 14 pips    (minimum above lock + broker_min_stop=4)
  protect_lock  = 10 pips    (protect +10 net per brief)
  trail_pip     = 25 pips    (tighter runner trail for smaller moves)

This management is a RESEARCH CHOICE, not operator-authorised, following
the pattern of F/I profiles.  The brief's qualitative management goals
are matched by these specific values.
"""
from __future__ import annotations
import numpy as np

PIP = 1e-4
NS = 1_000_000_000


def slow_grind_signals(ts, bid, ask, s_ns, e_ns,
                        window_min: float = 60.0,
                        net_pip: float = 15.0,
                        max_adv_pip: float = 5.0):
    """Return [(signal_idx, side), ...]. Event-based, re-arms when
    condition continuously False for window_min minutes."""
    m = (ts >= s_ns) & (ts <= e_ns)
    idx = np.where(m)[0]
    signals = []
    k_ns = int(window_min * 60 * NS)
    debounce_ns = k_ns

    state_long_armed = True
    state_short_armed = True
    long_false_since = -1
    short_false_since = -1

    for i in idx:
        lo_idx = int(np.searchsorted(ts, ts[i] - k_ns, side="left"))
        if lo_idx >= i: continue
        window_bid = bid[lo_idx:i+1]
        start_px = window_bid[0]
        net = (bid[i] - start_px) / PIP
        adv_long = (start_px - window_bid.min()) / PIP
        adv_short = (window_bid.max() - start_px) / PIP
        cur_long = (net >= net_pip) and (adv_long <= max_adv_pip)
        cur_short = (net <= -net_pip) and (adv_short <= max_adv_pip)

        if state_long_armed and cur_long:
            signals.append((int(i), +1))
            state_long_armed = False
            long_false_since = -1
        if state_short_armed and cur_short:
            signals.append((int(i), -1))
            state_short_armed = False
            short_false_since = -1

        if not state_long_armed:
            if not cur_long:
                if long_false_since < 0:
                    long_false_since = int(ts[i])
                elif ts[i] - long_false_since >= debounce_ns:
                    state_long_armed = True
                    long_false_since = -1
            else:
                long_false_since = -1
        if not state_short_armed:
            if not cur_short:
                if short_false_since < 0:
                    short_false_since = int(ts[i])
                elif ts[i] - short_false_since >= debounce_ns:
                    state_short_armed = True
                    short_false_since = -1
            else:
                short_false_since = -1
    return signals
