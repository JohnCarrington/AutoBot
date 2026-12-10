"""Session-extreme fakeout detector — a non-momentum signal.

Logic: track the running session high and low from 07:00 UTC onwards. When
price prints a NEW session extreme (strictly higher than prior hi, or strictly
lower than prior lo), start a reversal watch. Within W minutes, if price has
retreated at least K pips BACK from that extreme toward the mid, fire in the
reversal direction.

This is the opposite of the tf_R30 momentum rule: M fires WITH the move after
30p in 60min; this fires AGAINST the move after a new extreme fails to extend.

Entry sides:
  - SHORT at session high after retreat
  - LONG at session low after retreat

Parameters (all configurable):
  retreat_pip K       — required pullback from the new extreme (default 10p)
  watch_min W         — window within which the retreat must occur (10 min)
  warmup_min G        — minutes of session required before first fire (60)
  cooldown_s CD       — gap between fires (1800 s = 30 min)
  session_start_h     — UTC hour of session start (7)
  min_room_pip R      — require ≥R pips of theoretical "room" to the opposite
                         session extreme (default 15p)
  session_end_h       — last hour we allow entries (default 18 UTC)
"""
from __future__ import annotations
import numpy as np
from numba import njit

PIP = 1e-4
NS = 1_000_000_000


@njit(cache=True)
def _sess_start_idx(ts: np.ndarray, session_start_h: int) -> int:
    day_ns = 24 * 3_600 * NS
    hour_ns = 3_600 * NS
    sess_start_ns = (ts[0] // day_ns) * day_ns + session_start_h * hour_ns
    lo, hi = 0, len(ts)
    while lo < hi:
        mid = (lo + hi) // 2
        if ts[mid] < sess_start_ns: lo = mid + 1
        else: hi = mid
    return lo


@njit(cache=True)
def _sess_end_idx(ts: np.ndarray, session_end_h: int) -> int:
    day_ns = 24 * 3_600 * NS
    hour_ns = 3_600 * NS
    sess_end_ns = (ts[0] // day_ns) * day_ns + session_end_h * hour_ns
    lo, hi = 0, len(ts)
    while lo < hi:
        mid = (lo + hi) // 2
        if ts[mid] < sess_end_ns: lo = mid + 1
        else: hi = mid
    return lo


@njit(cache=True)
def session_extreme_fakeout_signals(
    bid: np.ndarray, ts: np.ndarray,
    retreat_pip: float = 10.0,
    watch_min: float = 10.0,
    warmup_min: float = 60.0,
    cooldown_s: float = 1800.0,
    session_start_h: int = 7,
    session_end_h: int = 18,
    min_room_pip: float = 15.0,
):
    """Return a list of (fire_idx, side, extreme_px, retreat_px) tuples.

    side = +1 means LONG (reversal off session low)
    side = -1 means SHORT (reversal off session high)
    """
    out = []
    n = len(ts)
    sess_s = _sess_start_idx(ts, session_start_h)
    sess_e = _sess_end_idx(ts, session_end_h)
    if sess_s >= n or sess_s >= sess_e: return out

    # Establish initial extremes from first few ticks
    warmup_ns = int(warmup_min * 60 * NS)
    watch_ns = int(watch_min * 60 * NS)
    cd_ns = int(cooldown_s * NS)
    retreat_px = retreat_pip * PIP
    room_px = min_room_pip * PIP

    hi = bid[sess_s]; lo = bid[sess_s]
    hi_idx = sess_s; lo_idx = sess_s
    last_fire_ns = -10**18

    for i in range(sess_s + 1, sess_e):
        b = bid[i]
        # Update running extremes
        if b > hi: hi = b; hi_idx = i
        if b < lo: lo = b; lo_idx = i

        # Warmup gate
        if ts[i] - ts[sess_s] < warmup_ns: continue
        # Cooldown gate
        if ts[i] - last_fire_ns < cd_ns: continue

        # SHORT signal: hi was set within last watch_min, price retreated >=K
        if (ts[i] - ts[hi_idx] <= watch_ns) and (hi - b >= retreat_px):
            # Room check: opposite extreme (lo) must be at least room_px below b
            if b - lo >= room_px:
                out.append((int(i), -1, float(hi), float(b)))
                last_fire_ns = ts[i]
                continue

        # LONG signal: lo was set within last watch_min, price retreated >=K
        if (ts[i] - ts[lo_idx] <= watch_ns) and (b - lo >= retreat_px):
            if hi - b >= room_px:
                out.append((int(i), +1, float(lo), float(b)))
                last_fire_ns = ts[i]
    return out
