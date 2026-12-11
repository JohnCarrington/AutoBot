"""Event-based strategy modules — v2 corrections.

PROBLEM identified in v1 (strategies_event.py):
  v1 used naive edge detection (cond True AND prev False fires).  During a
  sustained trend, the condition flickers above/below threshold as price
  oscillates — every flicker generates a signal, so a single ~100p leg
  produces dozens of duplicate signals.

v2 CORRECTION:
  Each strategy maintains an "armed" state per direction.  Firing disarms
  that direction.  Re-arming requires a STRUCTURAL counter-move defined by
  the strategy's OWN mechanics — not by wall-clock cooldown.

  M (tf_momentum):
    After firing LONG, re-arm only when the (R-pip-in-K-min) condition has
    been CONTINUOUSLY FALSE for K_min minutes (= the strategy's full
    lookback window).  This means the trend has demonstrably ended — no
    30p up-move has occurred anywhere in the last 60 minutes.

  SEF (session-extreme fakeout):
    After firing SHORT at session hi H1, re-arm only when a new session hi
    H2 > H1 + K pips emerges (significantly higher — more than the retreat
    threshold).  A trivial new tick-high (within K of H1) is the same
    opportunity.

  CB (compression-breakout):
    After firing LONG at breakout above compression hi, re-arm only when
    bid returns INTO the compressed range AND BELOW compression lo (full
    retracement across the range).  A small dip below hi is not a new
    event; the trend has to structurally reverse.

  LSR (local-swing reversal):
    After firing SHORT from rolling-window hi H1, re-arm only when the
    rolling-window hi drops below H1 - R pips (the compression range) —
    the previous high is structurally invalidated.

All thresholds are derived from each strategy's own mechanics (K_min, K
retreat pip, R compression range, B breakout pip).  No wall-clock
cooldowns, no hour windows, no warmups, no min-room filters.
"""
from __future__ import annotations
import numpy as np
from numba import njit

PIP = 1e-4
NS = 1_000_000_000


# ===================== M (tf_momentum, v2 event-based) ===================== #
def tf_momentum_event_v2(ts, bid, ask, s_ns, e_ns, R_pip: float, K_min: int):
    m = (ts >= s_ns) & (ts <= e_ns)
    idx = np.where(m)[0]
    signals = []
    k_ns = K_min * 60 * NS
    debounce_ns = k_ns   # re-arm when condition has been False for K_min

    state_long_armed = True
    state_short_armed = True
    long_false_since = -1   # ts since cond_long went False
    short_false_since = -1

    for i in idx:
        lo_idx = int(np.searchsorted(ts, ts[i] - k_ns, side="left"))
        if lo_idx >= i: continue
        lb = bid[lo_idx:i]
        cur_long = (bid[i] - lb.min()) / PIP >= R_pip
        cur_short = (lb.max() - bid[i]) / PIP >= R_pip

        # Fire if armed and condition True
        if state_long_armed and cur_long:
            signals.append((int(i), +1))
            state_long_armed = False
            long_false_since = -1
        if state_short_armed and cur_short:
            signals.append((int(i), -1))
            state_short_armed = False
            short_false_since = -1

        # Re-arm checks: condition must be False for debounce_ns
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


# ===================== SEF (session-extreme fakeout, v2) ===================== #
@njit(cache=True)
def sef_event_v2_signals(bid: np.ndarray, ts: np.ndarray,
                           retreat_pip: float = 8.0,
                           watch_min: float = 10.0):
    """Fires at most once per SIGNIFICANT new session extreme.  After firing
    SHORT from session hi H1, the next SHORT requires a new hi > H1 + K.
    Similarly for LONG and lows."""
    out = []
    n = len(ts)
    if n < 2: return out
    hi = bid[0]; lo = bid[0]
    hi_idx = 0; lo_idx = 0
    # last-fired extreme prices (for significance threshold)
    last_fired_hi_px = -1e18  # not fired
    last_fired_lo_px = 1e18
    short_armed = True
    long_armed = True
    watch_ns = int(watch_min * 60 * NS)
    K_px = retreat_pip * PIP

    for i in range(1, n):
        b = bid[i]
        if b > hi:
            hi = b; hi_idx = i
            # Arm SHORT if this is a significant new hi (more than K above last fired)
            if hi > last_fired_hi_px + K_px:
                short_armed = True
        if b < lo:
            lo = b; lo_idx = i
            if lo < last_fired_lo_px - K_px:
                long_armed = True

        # SHORT fire condition
        if short_armed and (hi - b) >= K_px and (ts[i] - ts[hi_idx]) <= watch_ns:
            out.append((int(i), -1, float(hi), float(b)))
            short_armed = False
            last_fired_hi_px = hi
        # LONG fire condition
        if long_armed and (b - lo) >= K_px and (ts[i] - ts[lo_idx]) <= watch_ns:
            out.append((int(i), +1, float(lo), float(b)))
            long_armed = False
            last_fired_lo_px = lo
    return out


# ===================== CB (compression-breakout, v2) ===================== #
@njit(cache=True)
def cb_event_v2_signals(bid: np.ndarray, ts: np.ndarray,
                          compress_min: float = 10.0,
                          compress_rng_pip: float = 8.0,
                          break_pip: float = 3.0,
                          break_gap_min: float = 3.0):
    """Fires on rising edge of breakout.  Re-arms only when bid fully
    crosses the opposite side of the compression range (below lo for LONG,
    above hi for SHORT) — a structural reversal, not just a dip back to
    the breakout level."""
    out = []
    n = len(ts)
    if n < 2: return out
    T_ns = int(compress_min * 60 * NS)
    GAP_ns = int(break_gap_min * 60 * NS)
    R_px = compress_rng_pip * PIP
    B_px = break_pip * PIP
    span_min_ns = int(0.8 * T_ns)

    armed_long = True
    armed_short = True
    last_fired_long_lo = -1e18   # the compression lo at the time of LONG fire
    last_fired_short_hi = 1e18

    for i in range(1, n):
        end_ns = ts[i] - GAP_ns
        start_ns = end_ns - T_ns
        if ts[0] > start_ns: continue
        jr = i - 1
        while jr > 0 and ts[jr] > end_ns:
            jr -= 1
        if ts[jr] > end_ns: continue
        jl = jr
        while jl > 0 and ts[jl - 1] >= start_ns:
            jl -= 1
        if jl >= jr: continue
        if ts[jr] - ts[jl] < span_min_ns: continue

        hi = bid[jl]; lo = bid[jl]
        for j in range(jl + 1, jr + 1):
            if bid[j] > hi: hi = bid[j]
            if bid[j] < lo: lo = bid[j]
        rng = hi - lo
        if rng > R_px: continue

        b = bid[i]
        # Fire LONG if armed
        if armed_long and (b - hi) >= B_px:
            out.append((int(i), +1, float(hi), float(lo)))
            armed_long = False
            last_fired_long_lo = lo
        # Fire SHORT if armed
        if armed_short and (lo - b) >= B_px:
            out.append((int(i), -1, float(hi), float(lo)))
            armed_short = False
            last_fired_short_hi = hi
        # Re-arm LONG only if bid has crossed below the prior fire's compression LO
        if not armed_long and b < last_fired_long_lo:
            armed_long = True
        # Re-arm SHORT only if bid has crossed above the prior fire's compression HI
        if not armed_short and b > last_fired_short_hi:
            armed_short = True
    return out


# ===================== LSR (local-swing reversal, v2) ===================== #
@njit(cache=True)
def lsr_event_v2_signals(bid: np.ndarray, ts: np.ndarray,
                           compress_min: float = 30.0,
                           compress_rng_pip: float = 15.0,
                           retreat_pip: float = 4.0,
                           watch_min: float = 15.0,
                           touch_tol_pip: float = 0.5):
    """Fires on rising edge of retreat from a rolling-window extreme.
    After SHORT fire from H1, re-arms only when rolling-window hi has
    dropped below H1 - R_px (compression range), meaning the previous
    high is structurally invalidated."""
    out = []
    n = len(ts)
    if n < 2: return out
    T_ns = int(compress_min * 60 * NS)
    span_min_ns = int(0.8 * T_ns)
    watch_ns = int(watch_min * 60 * NS)
    R_px = compress_rng_pip * PIP
    K_px = retreat_pip * PIP

    short_armed = True
    long_armed = True
    last_fired_short_hi = 1e18   # price-space
    last_fired_long_lo = -1e18

    for i in range(1, n):
        cutoff = ts[i] - T_ns
        k = i - 1
        while k > 0 and ts[k] > cutoff:
            k -= 1
        if ts[i - 1] - ts[k] < span_min_ns: continue
        hi = bid[k]; lo = bid[k]
        hi_j = k; lo_j = k
        for j in range(k + 1, i):
            if bid[j] > hi: hi = bid[j]; hi_j = j
            if bid[j] < lo: lo = bid[j]; lo_j = j
        if hi - lo > R_px: continue

        # Re-arm checks (structural)
        if not short_armed and hi < last_fired_short_hi - R_px:
            short_armed = True
        if not long_armed and lo > last_fired_long_lo + R_px:
            long_armed = True

        b = bid[i]
        # SHORT: fire if armed AND retreat>=K AND hi was recent
        if short_armed and (hi - b) >= K_px and (ts[i] - ts[hi_j]) <= watch_ns:
            out.append((int(i), -1, float(hi), float(lo)))
            short_armed = False
            last_fired_short_hi = hi
        # LONG: symmetric
        if long_armed and (b - lo) >= K_px and (ts[i] - ts[lo_j]) <= watch_ns:
            out.append((int(i), +1, float(hi), float(lo)))
            long_armed = False
            last_fired_long_lo = lo
    return out
