"""Local-swing reversal (LSR) v2 — directional-ambiguity fix.

The ONLY change from `local_swing_reversal.py`:
  Fire SHORT only if the window hi was touched MORE RECENTLY than the window lo
  (`ts[hi_idx] > ts[lo_idx]`).  Fire LONG only if the window lo was touched
  more recently than the hi.  In the original, both branches were checked in
  sequence with an unconditional `continue` after SHORT, which gave SHORT
  preference whenever both retreat conditions were met simultaneously and
  silently discarded the directional information about which extreme price
  was actually reversing from.

All other parameters and trade management are UNCHANGED:
  compress_min = 30, compress_rng_pip = 15, retreat_pip = 4, watch_min = 15,
  touch_tol_pip = 0.5, cooldown_s = 1800, hours_start = 7, hours_end = 18.

Interpretation: a genuine reversal at a local extreme requires price to
be CURRENTLY REVERSING away from THAT extreme.  If the hi was touched
20 min ago and the lo was touched 2 min ago, price is currently moving
UP away from the lo (not DOWN from the hi) — that is a LONG setup, not
a SHORT setup, regardless of which retreat distance happens to be met.
"""
from __future__ import annotations
import numpy as np
from numba import njit

from compression_breakout import _hour_of_day

PIP = 1e-4
NS = 1_000_000_000


@njit(cache=True)
def local_swing_reversal_v2_signals(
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
    """Same as local_swing_reversal_signals but with directional-ambiguity
    fix.  Signals: (fire_idx, side, local_hi, local_lo).
    side = +1 LONG (reversal off recently-touched local low)
    side = -1 SHORT (reversal off recently-touched local high)
    """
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
        # Fix: pick direction based on which extreme is MORE RECENT
        hi_more_recent = ts[hi_idx] > ts[lo_idx]
        # SHORT: hi is the more-recent extreme AND retreat>=K AND hi recent
        if hi_more_recent and ts[i] - ts[hi_idx] <= watch_ns and hi - b >= K_px:
            out.append((int(i), -1, float(hi), float(lo)))
            last_fire_ns = ts[i]
            continue
        # LONG: lo is the more-recent extreme AND retreat>=K AND lo recent
        if (not hi_more_recent) and ts[i] - ts[lo_idx] <= watch_ns and b - lo >= K_px:
            out.append((int(i), +1, float(hi), float(lo)))
            last_fire_ns = ts[i]
    return out
