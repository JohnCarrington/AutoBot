"""Event-based strategies v3 — correction of v2's over-aggressive removal.

Per operator (part 27): v2 removed strategy-specific recognition filters
(warmup, hour windows, min_room) because they LOOKED like restrictions.
They are in fact PART of each strategy's empirically-supported design
from parts 17, 18 and 20.

v3 principle:
  - KEEP the structural re-arm from v2 (correct duplicate fix)
  - RESTORE strategy-specific filters established in the profitable
    implementations
  - REMOVE only truly extraneous additions: the global single-unit
    cross-strategy admission (E1 — operator revoked in part 23)

Recognition + design filters per strategy:
  M       (unchanged from original tf_momentum):
            R_pip=30, K_min=60, lock_min=30 (session-open lockout)
            + structural re-arm when cond False for K_min
  SEF     (part 17 profitable config):
            K=8, W=10, warmup=60, hours 7-18, min_room=15
            + structural re-arm (new extreme must be significant)
  CB_pre  (part 18 profitable config):
            T=10, R=8, B=3, G=3, hours 05-07 UTC
            + structural re-arm when price fully retraces compression
  LSR     (part 20 profitable config):
            T=30, R=15, K=4, W=15, touch_tol=0.5, hours 7-18
            + structural re-arm when rolling extreme moves R

Removed (extraneous only):
  - Global single-unit admission (E1)
  - Wall-clock cooldowns beyond the structural re-arm
"""
from __future__ import annotations
import numpy as np
from numba import njit

PIP = 1e-4
NS = 1_000_000_000


@njit(cache=True)
def _hour_of_day_utc(ns: np.int64) -> int:
    day_ns = 24 * 3_600 * NS
    return int((ns % day_ns) // (3_600 * NS))


# ===================== M (tf_momentum, v3) ===================== #
def tf_momentum_event_v3(ts, bid, ask, s_ns, e_ns,
                           R_pip: float = 30.0, K_min: int = 60,
                           lock_min: int = 30):
    """Original M + structural re-arm.  Keeps session-open lockout
    (lock_min=30) per M's design: the strategy does not fire during the
    first 30 minutes of the session."""
    s_lock = s_ns + lock_min * 60 * NS
    m = (ts >= s_lock) & (ts <= e_ns)
    idx = np.where(m)[0]
    signals = []
    k_ns = K_min * 60 * NS
    debounce_ns = k_ns

    state_long_armed = True
    state_short_armed = True
    long_false_since = -1
    short_false_since = -1

    for i in idx:
        lo_idx = int(np.searchsorted(ts, ts[i] - k_ns, side="left"))
        if lo_idx >= i: continue
        lb = bid[lo_idx:i]
        cur_long = (bid[i] - lb.min()) / PIP >= R_pip
        cur_short = (lb.max() - bid[i]) / PIP >= R_pip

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
                if long_false_since < 0: long_false_since = int(ts[i])
                elif ts[i] - long_false_since >= debounce_ns:
                    state_long_armed = True; long_false_since = -1
            else:
                long_false_since = -1
        if not state_short_armed:
            if not cur_short:
                if short_false_since < 0: short_false_since = int(ts[i])
                elif ts[i] - short_false_since >= debounce_ns:
                    state_short_armed = True; short_false_since = -1
            else:
                short_false_since = -1
    return signals


# ===================== SEF (session-extreme fakeout, v3) ===================== #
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
def sef_event_v3_signals(bid: np.ndarray, ts: np.ndarray,
                           retreat_pip: float = 8.0,
                           watch_min: float = 10.0,
                           warmup_min: float = 60.0,
                           session_start_h: int = 7,
                           session_end_h: int = 18,
                           min_room_pip: float = 15.0):
    """Part-17 SEF configuration + structural per-extreme re-arm."""
    out = []
    n = len(ts)
    if n < 2: return out
    sess_s = _sess_start_idx(ts, session_start_h)
    sess_e = _sess_end_idx(ts, session_end_h)
    if sess_s >= n or sess_s >= sess_e: return out

    warmup_ns = int(warmup_min * 60 * NS)
    watch_ns = int(watch_min * 60 * NS)
    K_px = retreat_pip * PIP
    room_px = min_room_pip * PIP

    hi = bid[sess_s]; lo = bid[sess_s]
    hi_idx = sess_s; lo_idx = sess_s
    last_fired_hi_px = -1e18
    last_fired_lo_px = 1e18
    short_armed = True
    long_armed = True

    for i in range(sess_s + 1, sess_e):
        b = bid[i]
        if b > hi:
            hi = b; hi_idx = i
            if hi > last_fired_hi_px + K_px:
                short_armed = True
        if b < lo:
            lo = b; lo_idx = i
            if lo < last_fired_lo_px - K_px:
                long_armed = True

        # Warmup gate
        if ts[i] - ts[sess_s] < warmup_ns: continue

        # SHORT fire: armed AND recent hi touched within watch AND retreated >= K
        # AND there is >= min_room to the opposite session extreme
        if short_armed and (hi - b) >= K_px and \
           (ts[i] - ts[hi_idx]) <= watch_ns and \
           (b - lo) >= room_px:
            out.append((int(i), -1, float(hi), float(b)))
            short_armed = False
            last_fired_hi_px = hi
        if long_armed and (b - lo) >= K_px and \
           (ts[i] - ts[lo_idx]) <= watch_ns and \
           (hi - b) >= room_px:
            out.append((int(i), +1, float(lo), float(b)))
            long_armed = False
            last_fired_lo_px = lo
    return out


# ===================== CB_pre (compression-breakout, v3) ===================== #
@njit(cache=True)
def cb_event_v3_signals(bid: np.ndarray, ts: np.ndarray,
                          compress_min: float = 10.0,
                          compress_rng_pip: float = 8.0,
                          break_pip: float = 3.0,
                          break_gap_min: float = 3.0,
                          hours_start: int = 5,
                          hours_end: int = 7):
    """Part-18 CB_pre configuration + structural re-arm.  Restricted to
    hours_start:hours_end UTC (empirically pre-London for CB_pre)."""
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
    last_fired_long_lo = -1e18
    last_fired_short_hi = 1e18

    for i in range(1, n):
        h = _hour_of_day_utc(ts[i])
        if h < hours_start or h >= hours_end: continue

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
        if armed_long and (b - hi) >= B_px:
            out.append((int(i), +1, float(hi), float(lo)))
            armed_long = False
            last_fired_long_lo = lo
        if armed_short and (lo - b) >= B_px:
            out.append((int(i), -1, float(hi), float(lo)))
            armed_short = False
            last_fired_short_hi = hi
        if not armed_long and b < last_fired_long_lo:
            armed_long = True
        if not armed_short and b > last_fired_short_hi:
            armed_short = True
    return out


# ===================== LSR (local-swing reversal, v3) ===================== #
@njit(cache=True)
def lsr_event_v3_signals(bid: np.ndarray, ts: np.ndarray,
                           compress_min: float = 30.0,
                           compress_rng_pip: float = 15.0,
                           retreat_pip: float = 4.0,
                           watch_min: float = 15.0,
                           touch_tol_pip: float = 0.5,
                           hours_start: int = 7,
                           hours_end: int = 18):
    """Part-20 LSR configuration + structural re-arm.  Restricted to
    hours_start:hours_end UTC (empirically intraday for LSR)."""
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
    last_fired_short_hi = 1e18
    last_fired_long_lo = -1e18

    for i in range(1, n):
        h = _hour_of_day_utc(ts[i])
        if h < hours_start or h >= hours_end: continue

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

        if not short_armed and hi < last_fired_short_hi - R_px:
            short_armed = True
        if not long_armed and lo > last_fired_long_lo + R_px:
            long_armed = True

        b = bid[i]
        if short_armed and (hi - b) >= K_px and (ts[i] - ts[hi_j]) <= watch_ns:
            out.append((int(i), -1, float(hi), float(lo)))
            short_armed = False
            last_fired_short_hi = hi
        if long_armed and (b - lo) >= K_px and (ts[i] - ts[lo_j]) <= watch_ns:
            out.append((int(i), +1, float(hi), float(lo)))
            long_armed = False
            last_fired_long_lo = lo
    return out
