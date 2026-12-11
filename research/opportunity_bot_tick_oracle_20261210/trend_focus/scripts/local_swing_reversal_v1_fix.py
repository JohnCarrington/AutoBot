"""Local-swing reversal v1_fix — SURGICAL ambiguity-only correction.

Starts from v1 (the original profitable implementation) VERBATIM.
Changes ONLY the signal-generation ambiguity resolution:

BEFORE (v1 lines 97-105):
    # SHORT: hi touched within W AND retreat >= K
    if ts[i] - ts[hi_idx] <= watch_ns and hi - b >= K_px:
        out.append(... -1 ...)
        last_fire_ns = ts[i]
        continue                    # <-- SHORT always wins on ambiguity
    # LONG: lo touched within W AND retreat >= K
    if ts[i] - ts[lo_idx] <= watch_ns and b - lo >= K_px:
        out.append(... +1 ...)
        last_fire_ns = ts[i]

AFTER (ambiguity resolved by chronological recency of extreme touches):
    short_eligible = (ts[i] - ts[hi_idx] <= watch_ns) and (hi - b >= K_px)
    long_eligible  = (ts[i] - ts[lo_idx] <= watch_ns) and (b - lo >= K_px)
    if short_eligible and long_eligible:
        # Most recently touched extreme wins
        if ts[hi_idx] > ts[lo_idx]:
            out.append(... -1 ...)      # HIGH more recent → SELL
        else:
            out.append(... +1 ...)      # LOW more recent → BUY
        last_fire_ns = ts[i]
    elif short_eligible:
        out.append(... -1 ...)          # IDENTICAL to v1 SHORT
        last_fire_ns = ts[i]
    elif long_eligible:
        out.append(... +1 ...)          # IDENTICAL to v1 LONG
        last_fire_ns = ts[i]

Every non-ambiguous raw signal is byte-identical to v1.  Only the
BOTH-eligible branch is changed.

All other code — rolling window, compression check, hour gate,
cooldown, etc. — is preserved verbatim from v1.
"""
from __future__ import annotations
import numpy as np
from numba import njit

from compression_breakout import _hour_of_day

PIP = 1e-4
NS = 1_000_000_000


@njit(cache=True)
def local_swing_reversal_v1_fix_signals(
    bid: np.ndarray, ts: np.ndarray,
    compress_min: float = 30.0,
    compress_rng_pip: float = 15.0,
    retreat_pip: float = 4.0,
    watch_min: float = 15.0,
    touch_tol_pip: float = 0.5,
    cooldown_s: float = 1800.0,
    hours_start: int = 7,
    hours_end: int = 18,
):
    """v1 + ambiguity-only surgical fix.  Returns a list where each element
    is (fire_idx, side, hi, lo, ambiguous_flag).  ambiguous_flag = 1 if
    both directions were eligible at the fire tick."""
    out = []
    n = len(ts)
    if n < 2: return out
    T_ns = int(compress_min * 60 * NS)
    cd_ns = int(cooldown_s * NS)
    watch_ns = int(watch_min * 60 * NS)
    R_px = compress_rng_pip * PIP
    K_px = retreat_pip * PIP

    last_fire_ns = -10**18

    for i in range(1, n):
        h = _hour_of_day(ts[i])
        if h < hours_start or h >= hours_end: continue
        if ts[i] - last_fire_ns < cd_ns: continue

        cutoff = ts[i] - T_ns
        k = i - 1
        while k > 0 and ts[k] > cutoff:
            k -= 1
        if ts[i-1] - ts[k] < int(0.8 * T_ns): continue

        hi = bid[k]; lo = bid[k]
        hi_idx = k; lo_idx = k
        for j in range(k + 1, i):
            if bid[j] > hi: hi = bid[j]; hi_idx = j
            if bid[j] < lo: lo = bid[j]; lo_idx = j
        rng = hi - lo
        if rng > R_px: continue

        b = bid[i]

        # ===== SURGICAL CHANGE: evaluate both eligibilities independently =====
        short_eligible = (ts[i] - ts[hi_idx] <= watch_ns) and (hi - b >= K_px)
        long_eligible  = (ts[i] - ts[lo_idx] <= watch_ns) and (b - lo >= K_px)

        if short_eligible and long_eligible:
            # Ambiguity resolved by chronological recency of extreme touches
            if ts[hi_idx] > ts[lo_idx]:
                out.append((int(i), -1, float(hi), float(lo), 1))
            else:
                out.append((int(i), +1, float(hi), float(lo), 1))
            last_fire_ns = ts[i]
        elif short_eligible:
            # IDENTICAL to v1 SHORT branch
            out.append((int(i), -1, float(hi), float(lo), 0))
            last_fire_ns = ts[i]
        elif long_eligible:
            # IDENTICAL to v1 LONG branch
            out.append((int(i), +1, float(hi), float(lo), 0))
            last_fire_ns = ts[i]
    return out
