"""Event-based strategy modules.

Each strategy fires ONCE per distinct recognition event.  A continuing
condition does NOT regenerate the same signal.  No cooldown is used as a
duplicate suppressor — the edge trigger is the deduplication.

Removed (unauthorised in audit part 24):
  - cooldowns
  - strategy-specific hour windows
  - strategy-specific warmup periods
  - min_room_pip filter (SEF)

Preserved (genuine strategy recognition):
  - M     : 30-pip move within last 60 minutes
  - SEF   : retreat K pips from a NEW session extreme within last W minutes
  - CB    : price breaks a compressed T-minute window by B pips (window
            viewed with a G-minute break-gap to keep compression check
            separate from breakout tick)
  - LSR   : retreat K pips from the rolling T-minute window extreme that
            was touched within the last W minutes (window range ≤ R)
  - data-quality: window-span must be at least 0.8 × T (otherwise the
            compression state is not meaningfully measured)

Each function returns `[(sig_idx, side, meta...)]`.
"""
from __future__ import annotations
import numpy as np
from numba import njit

PIP = 1e-4
NS = 1_000_000_000


# ===================== M (tf_momentum, event-based) ===================== #
def tf_momentum_event(ts, bid, ask, s_ns, e_ns, R_pip: float, K_min: int):
    """Fire when a new R-pip-in-K-minutes directional move is FIRST detected.
    The same ongoing condition does not re-fire until it has lapsed and
    re-emerged."""
    m = (ts >= s_ns) & (ts <= e_ns)
    idx = np.where(m)[0]
    signals = []
    k_ns = K_min * 60 * NS
    prev_long = False
    prev_short = False
    for i in idx:
        lo_idx = int(np.searchsorted(ts, ts[i] - k_ns, side="left"))
        if lo_idx >= i: continue
        lb = bid[lo_idx:i]
        cur_long = (bid[i] - lb.min()) / PIP >= R_pip
        cur_short = (lb.max() - bid[i]) / PIP >= R_pip
        if cur_long and not prev_long:
            signals.append((int(i), +1))
        if cur_short and not prev_short:
            signals.append((int(i), -1))
        prev_long = cur_long
        prev_short = cur_short
    return signals


# ===================== SEF (session-extreme fakeout, event-based) ===================== #
@njit(cache=True)
def sef_event_signals(bid: np.ndarray, ts: np.ndarray,
                      retreat_pip: float = 8.0,
                      watch_min: float = 10.0):
    """Fire once per session hi/lo retreat event.  Session-wide extremes are
    tracked from the FIRST tick of the day's data.  When price makes a new
    hi (or lo), a NEW retreat event becomes available on that extreme —
    we fire once per such event."""
    out = []
    n = len(ts)
    if n < 2: return out
    hi = bid[0]; lo = bid[0]
    hi_idx = 0; lo_idx = 0
    fired_from_hi_idx = -1
    fired_from_lo_idx = -1
    watch_ns = int(watch_min * 60 * NS)
    K_px = retreat_pip * PIP

    for i in range(1, n):
        b = bid[i]
        if b > hi:
            hi = b; hi_idx = i
        elif b < lo:
            lo = b; lo_idx = i

        # SHORT: fire once per hi, if price has retreated K pips, within watch_min of the hi
        if hi_idx != fired_from_hi_idx and (hi - b) >= K_px and \
           (ts[i] - ts[hi_idx]) <= watch_ns:
            out.append((int(i), -1, float(hi), float(b)))
            fired_from_hi_idx = hi_idx
        # LONG: fire once per lo
        if lo_idx != fired_from_lo_idx and (b - lo) >= K_px and \
           (ts[i] - ts[lo_idx]) <= watch_ns:
            out.append((int(i), +1, float(lo), float(b)))
            fired_from_lo_idx = lo_idx
    return out


# ===================== CB (compression-breakout, event-based) ===================== #
@njit(cache=True)
def cb_event_signals(bid: np.ndarray, ts: np.ndarray,
                     compress_min: float = 10.0,
                     compress_rng_pip: float = 8.0,
                     break_pip: float = 3.0,
                     break_gap_min: float = 3.0):
    """Fire on the rising edge of a breakout: bid > comp_hi+B (LONG) or
    bid < comp_lo-B (SHORT).  Once a direction has fired, we re-arm only
    after price returns to within the compression range (i.e., no longer
    beyond the break level).

    Compression window = [ts[i]-GAP-T, ts[i]-GAP].  Data-quality filter
    requires window span >= 0.8*T (genuine recognition — a short window
    does not establish compression).
    """
    out = []
    n = len(ts)
    if n < 2: return out
    T_ns = int(compress_min * 60 * NS)
    GAP_ns = int(break_gap_min * 60 * NS)
    R_px = compress_rng_pip * PIP
    B_px = break_pip * PIP
    span_min_ns = int(0.8 * T_ns)

    armed_long = True   # ready to fire LONG
    armed_short = True  # ready to fire SHORT

    for i in range(1, n):
        end_ns = ts[i] - GAP_ns
        start_ns = end_ns - T_ns
        # Need enough data to look back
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
        if rng > R_px:
            # Not compressed — rearm both directions
            armed_long = True
            armed_short = True
            continue

        b = bid[i]
        # Rising-edge detection: price just broke above hi+B
        if armed_long and (b - hi) >= B_px:
            out.append((int(i), +1, float(hi), float(lo)))
            armed_long = False
        elif armed_short and (lo - b) >= B_px:
            out.append((int(i), -1, float(hi), float(lo)))
            armed_short = False
        # Rearm only when price fully returns INTO the compression range
        # (below the ceiling for LONG, above the floor for SHORT).  This
        # treats re-breakouts as distinct events but ignores noise at the
        # breakout boundary.
        if not armed_long and b <= hi:
            armed_long = True
        if not armed_short and b >= lo:
            armed_short = True
    return out


# ===================== LSR (local-swing reversal, event-based) ===================== #
@njit(cache=True)
def lsr_event_signals(bid: np.ndarray, ts: np.ndarray,
                      compress_min: float = 30.0,
                      compress_rng_pip: float = 15.0,
                      retreat_pip: float = 4.0,
                      watch_min: float = 15.0,
                      touch_tol_pip: float = 0.5):
    """Fire on the rising edge of a retreat from a rolling-window extreme.
    One fire per (direction, touched-extreme) pair; re-arms when a NEW
    rolling-window extreme is set.

    Genuine recognition only — no cooldown, no hour window.
    Data-quality: window must span >= 0.8*T."""
    out = []
    n = len(ts)
    if n < 2: return out
    T_ns = int(compress_min * 60 * NS)
    span_min_ns = int(0.8 * T_ns)
    watch_ns = int(watch_min * 60 * NS)
    R_px = compress_rng_pip * PIP
    K_px = retreat_pip * PIP

    # Track last fired extreme-timestamp per direction (ns-tag of the window
    # extreme).  When extreme moves (ts of hi changes), rearm.
    fired_hi_ns = -1  # hi-extreme ts we've already fired from (SHORT)
    fired_lo_ns = -1  # lo-extreme ts we've already fired from (LONG)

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

        b = bid[i]
        # SHORT: fire once per hi extreme, if retreat >= K within watch_min
        if ts[hi_j] != fired_hi_ns and (hi - b) >= K_px and \
           (ts[i] - ts[hi_j]) <= watch_ns:
            out.append((int(i), -1, float(hi), float(lo)))
            fired_hi_ns = ts[hi_j]
        if ts[lo_j] != fired_lo_ns and (b - lo) >= K_px and \
           (ts[i] - ts[lo_j]) <= watch_ns:
            out.append((int(i), +1, float(hi), float(lo)))
            fired_lo_ns = ts[lo_j]
    return out
