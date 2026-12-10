"""Local-swing reversal (LSR) — the re-parameterised intraday detector.

The empirical characterisation (characterise_intraday_legs.py) found that
intraday 20-60p legs are NOT compression breakouts. Every leg had a
negative break_delta_20m (median -12.6p) — meaning the leg START is at
the OPPOSITE extreme of the compressed 20-min window. Legs reverse off the
local extreme, they don't break out of the range.

LSR fires at local 20-min window extremes after a small retreat, when the
window is sufficiently compressed (filters out trending moves). It is NOT
equivalent to SEF: SEF uses the full-session extreme (set from 07:00 UTC
onwards); LSR uses a rolling 20-min window that re-prices every tick, so
LSR can fire multiple times per day at successive local swings.

Logic:
  At each tick i:
    rolling 20-min max M_hi / min M_lo over [i-T .. i-1]
    rng = M_hi - M_lo
    if rng > R_pip: skip (window not compressed, likely trending)
    hi_touched_at: last tick where bid >= M_hi - touch_tol
    lo_touched_at: last tick where bid <= M_lo + touch_tol
    If hi_touched_at is within last watch_min AND bid[i] <= M_hi - retreat_pip:
      fire SHORT (bet price reverses off the touched local high)
    If lo_touched_at is within last watch_min AND bid[i] >= M_lo + retreat_pip:
      fire LONG

Parameters (defaults derived from leg characterisation):
  compress_min T         = 20
  compress_rng_pip R     = 15     (covers ~90% of leg precursors; p90 was 17.4)
  retreat_pip K          = 4
  watch_min W            = 10
  touch_tol_pip          = 0.5
  cooldown_s CD          = 1800   (allow ~3 per day since successive legs exist)
  hours_start / hours_end = 7 / 18
"""
from __future__ import annotations
import numpy as np
from numba import njit

from compression_breakout import _hour_of_day

PIP = 1e-4
NS = 1_000_000_000


@njit(cache=True)
def local_swing_reversal_signals(
    bid: np.ndarray, ts: np.ndarray,
    compress_min: float = 20.0,
    compress_rng_pip: float = 15.0,
    retreat_pip: float = 4.0,
    watch_min: float = 10.0,
    touch_tol_pip: float = 0.5,
    cooldown_s: float = 1800.0,
    hours_start: int = 7,
    hours_end: int = 18,
):
    """Return list of (fire_idx, side, local_hi, local_lo) tuples.

    side = +1 LONG (reversal off local low)
    side = -1 SHORT (reversal off local high)
    """
    out = []
    n = len(ts)
    if n < 2: return out
    T_ns = int(compress_min * 60 * NS)
    cd_ns = int(cooldown_s * NS)
    watch_ns = int(watch_min * 60 * NS)
    R_px = compress_rng_pip * PIP
    K_px = retreat_pip * PIP
    TOL_px = touch_tol_pip * PIP

    last_fire_ns = -10**18

    for i in range(1, n):
        h = _hour_of_day(ts[i])
        if h < hours_start or h >= hours_end: continue
        if ts[i] - last_fire_ns < cd_ns: continue

        # 20-min rolling window [k .. i-1]
        cutoff = ts[i] - T_ns
        k = i - 1
        while k > 0 and ts[k] > cutoff:
            k -= 1
        # Require at least 0.8 * T of history
        if ts[i-1] - ts[k] < int(0.8 * T_ns): continue

        hi = bid[k]; lo = bid[k]
        hi_idx = k; lo_idx = k
        for j in range(k + 1, i):
            if bid[j] > hi: hi = bid[j]; hi_idx = j
            if bid[j] < lo: lo = bid[j]; lo_idx = j
        rng = hi - lo
        if rng > R_px: continue   # not compressed

        b = bid[i]
        # SHORT: window hi was touched within last W_ns AND current bid is >= K below hi
        if ts[i] - ts[hi_idx] <= watch_ns and hi - b >= K_px:
            out.append((int(i), -1, float(hi), float(lo)))
            last_fire_ns = ts[i]
            continue
        # LONG: window lo touched within last W_ns AND current bid is >= K above lo
        if ts[i] - ts[lo_idx] <= watch_ns and b - lo >= K_px:
            out.append((int(i), +1, float(hi), float(lo)))
            last_fire_ns = ts[i]
    return out
