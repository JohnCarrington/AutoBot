"""Extended feature set (v2) — the original 37 features PLUS trend-state and
higher-timeframe context features.

New features (19), all causal (use only ticks <= idx):

  Session-anchored (from 07:00 UTC session start):
    v2_sess_net_pip              current_bid - session_open_bid, in pips
    v2_sess_range_pip            (sess_hi - sess_lo) / PIP  running session range
    v2_sess_pe                   abs(sess_net) / sess_path    0..1 efficiency
    v2_sess_pe_sign              sign(sess_net) * sess_pe
    v2_sess_bars_since_hi        bars since running session high
    v2_sess_bars_since_lo        bars since running session low
    v2_sess_dist_from_mid_pip    price - midpoint of sess range

  Rolling 15-minute window:
    v2_roll15_net_pip, v2_roll15_range_pip, v2_roll15_pe_sign

  Rolling 60-minute window (h1):
    v2_roll60_net_pip, v2_roll60_range_pip, v2_roll60_pe_sign

  Rolling 240-minute window (h4):
    v2_roll240_net_pip, v2_roll240_range_pip, v2_roll240_pe_sign

  Multi-timeframe agreement:
    v2_sess_h1_same_dir     +1 / 0 / -1 = sign of sess_net * sign of roll60_net
    v2_h1_h4_same_dir       sign of roll60_net * sign of roll240_net
    v2_trend_persistence_60 fraction of 60-min ticks whose bid delta has the
                              same sign as the roll60 net direction
"""
from __future__ import annotations
import numpy as np
from numba import njit

PIP = 1e-4
NS = 1_000_000_000
V2_FEATURE_NAMES = [
    "v2_sess_net_pip", "v2_sess_range_pip", "v2_sess_pe", "v2_sess_pe_sign",
    "v2_sess_bars_since_hi", "v2_sess_bars_since_lo", "v2_sess_dist_from_mid_pip",
    "v2_roll15_net_pip", "v2_roll15_range_pip", "v2_roll15_pe_sign",
    "v2_roll60_net_pip", "v2_roll60_range_pip", "v2_roll60_pe_sign",
    "v2_roll240_net_pip", "v2_roll240_range_pip", "v2_roll240_pe_sign",
    "v2_sess_h1_same_dir", "v2_h1_h4_same_dir", "v2_trend_persistence_60",
]
N_V2 = len(V2_FEATURE_NAMES)


@njit(cache=True)
def _session_start_idx(ts: np.ndarray, session_start_h: int) -> int:
    """Find the first tick index >= session_start_h UTC of the day's first tick."""
    day_ns = 24 * 3_600 * 1_000_000_000
    hour_ns = 3_600 * 1_000_000_000
    sess_start_ns = (ts[0] // day_ns) * day_ns + session_start_h * hour_ns
    lo, hi = 0, len(ts)
    while lo < hi:
        mid = (lo + hi) // 2
        if ts[mid] < sess_start_ns: lo = mid + 1
        else: hi = mid
    return lo


@njit(cache=True)
def _rolling_net_range_pe(bid: np.ndarray, ts: np.ndarray, idx: int, window_ns: int):
    """Causal rolling stats for the window ending at idx. Returns
    (net_pip, range_pip, pe_sign) where pe_sign = sign(net)*abs(net)/path."""
    cutoff = ts[idx] - window_ns
    # linear scan back (window is short)
    k = idx
    lo = bid[idx]; hi = bid[idx]
    path = 0.0
    while k > 0 and ts[k - 1] >= cutoff:
        if bid[k - 1] < lo: lo = bid[k - 1]
        if bid[k - 1] > hi: hi = bid[k - 1]
        path += abs(bid[k] - bid[k - 1])
        k -= 1
    net = bid[idx] - bid[k]
    net_pip = net / PIP
    rng_pip = (hi - lo) / PIP
    pe = 0.0
    if path > 0.0:
        pe = abs(net) / path
    sgn = 1.0 if net > 0 else (-1.0 if net < 0 else 0.0)
    return net_pip, rng_pip, sgn * pe


@njit(cache=True)
def _session_stats(bid: np.ndarray, ts: np.ndarray, idx: int, sess_start: int):
    """Causal session-anchored stats from sess_start to idx."""
    if idx <= sess_start:
        return 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
    sess_open = bid[sess_start]
    lo = bid[sess_start]; hi = bid[sess_start]
    lo_idx = sess_start; hi_idx = sess_start
    path = 0.0
    for k in range(sess_start + 1, idx + 1):
        if bid[k] < lo: lo = bid[k]; lo_idx = k
        if bid[k] > hi: hi = bid[k]; hi_idx = k
        path += abs(bid[k] - bid[k - 1])
    net = bid[idx] - sess_open
    net_pip = net / PIP
    rng_pip = (hi - lo) / PIP
    pe = 0.0
    if path > 0.0:
        pe = abs(net) / path
    sgn = 1.0 if net > 0 else (-1.0 if net < 0 else 0.0)
    pe_sign = sgn * pe
    mid = 0.5 * (hi + lo)
    dist_mid_pip = (bid[idx] - mid) / PIP
    bars_since_hi = float(idx - hi_idx)
    bars_since_lo = float(idx - lo_idx)
    return (net_pip, rng_pip, pe, pe_sign, bars_since_hi, bars_since_lo, dist_mid_pip)


@njit(cache=True)
def _trend_persistence_60(bid: np.ndarray, ts: np.ndarray, idx: int, window_ns: int):
    """Fraction of ticks in the last window whose bid-delta sign matches the
    window's net-direction sign."""
    cutoff = ts[idx] - window_ns
    k = idx
    while k > 0 and ts[k - 1] >= cutoff:
        k -= 1
    net = bid[idx] - bid[k]
    if net == 0.0 or idx - k < 2:
        return 0.0
    net_sgn = 1.0 if net > 0 else -1.0
    same = 0; tot = 0
    for j in range(k + 1, idx + 1):
        d = bid[j] - bid[j - 1]
        if d == 0.0: continue
        s = 1.0 if d > 0 else -1.0
        tot += 1
        if s == net_sgn: same += 1
    if tot == 0: return 0.0
    return float(same) / float(tot)


@njit(cache=True)
def extract_v2_features_at(bid: np.ndarray, ts: np.ndarray, idx: int,
                             session_start_h: int) -> np.ndarray:
    """Compute the 19 v2 features at tick idx."""
    out = np.zeros(N_V2, dtype=np.float64)
    sess_start = _session_start_idx(ts, session_start_h)
    s_net, s_rng, s_pe, s_pes, s_bsh, s_bsl, s_dm = _session_stats(bid, ts, idx, sess_start)
    out[0] = s_net; out[1] = s_rng; out[2] = s_pe; out[3] = s_pes
    out[4] = s_bsh; out[5] = s_bsl; out[6] = s_dm
    w15 = np.int64(15 * 60 * NS); w60 = np.int64(60 * 60 * NS); w240 = np.int64(240 * 60 * NS)
    r15_n, r15_r, r15_pes = _rolling_net_range_pe(bid, ts, idx, w15)
    r60_n, r60_r, r60_pes = _rolling_net_range_pe(bid, ts, idx, w60)
    r240_n, r240_r, r240_pes = _rolling_net_range_pe(bid, ts, idx, w240)
    out[7] = r15_n; out[8] = r15_r; out[9] = r15_pes
    out[10] = r60_n; out[11] = r60_r; out[12] = r60_pes
    out[13] = r240_n; out[14] = r240_r; out[15] = r240_pes
    # MTF agreement
    sess_sgn = 1.0 if s_net > 0 else (-1.0 if s_net < 0 else 0.0)
    r60_sgn = 1.0 if r60_n > 0 else (-1.0 if r60_n < 0 else 0.0)
    r240_sgn = 1.0 if r240_n > 0 else (-1.0 if r240_n < 0 else 0.0)
    out[16] = sess_sgn * r60_sgn
    out[17] = r60_sgn * r240_sgn
    out[18] = _trend_persistence_60(bid, ts, idx, w60)
    return out
