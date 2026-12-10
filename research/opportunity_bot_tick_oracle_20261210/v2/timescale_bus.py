"""
TimescaleBus — per-tick multi-scale observation primitives.

Responsibility: given a tick stream (ts, bid, ask) ingest it in order and,
for each tick i, publish the set of windowed statistics every downstream
component needs. No decisions are made here.

Windows used (seconds back from each tick, except session):
  60, 300, 900         — short horizons
  session_so_far       — from session start (07:00 UTC) of the same day
  D1_prev_day          — the previous UTC day's full range (not a window)

Statistics per window:
  bid_lo, bid_hi       — min/max bid in window
  mid_mean             — mean midpoint
  tick_count           — number of ticks in window
  tick_density_per_s   — tick_count / window_seconds
  spread_median, spread_p75, spread_p95

Plus per-tick micro features for the newer components:
  micros_same_dir_run  — number of consecutive same-direction bid changes
                          (positive = up run length; negative = down run)
  mid_velocity_30s     — (mid[i] - mid[i-30s]) / 30s, in pips/s
  ret_abs_30s          — |mid[i] - mid[i-30s]| in pips

The implementation is pure numba so it can be called millions of times
without Python-loop overhead.

No look-ahead; every output at tick i uses only ticks ≤ i.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from numba import njit
from pathlib import Path

PIP = 1e-4
CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")

# Stat column indices — stable order for downstream components
COL_BID_LO_60    = 0
COL_BID_HI_60    = 1
COL_TICKS_60     = 2
COL_BID_LO_300   = 3
COL_BID_HI_300   = 4
COL_TICKS_300    = 5
COL_BID_LO_900   = 6
COL_BID_HI_900   = 7
COL_TICKS_900    = 8
COL_SESSION_LO   = 9
COL_SESSION_HI   = 10
COL_SESSION_TICKS = 11
COL_SPREAD_30s_MED = 12
COL_SPREAD_30s_P75 = 13
COL_SPREAD_30s_P95 = 14
COL_MICROS_SAME_DIR_RUN = 15
COL_MID_VEL_30s   = 16
COL_RET_ABS_30s   = 17
COL_D1_HI         = 18
COL_D1_LO         = 19
COL_D1_CLOSE      = 20

N_COLS = 21


@njit(cache=True)
def _window_minmax_count(bid: np.ndarray, ts: np.ndarray, i: int, window_ns: np.int64):
    """Scan backward from i-1 while ts >= ts[i] - window_ns, find min/max/count of bid."""
    cutoff = ts[i] - window_ns
    lo = bid[i]; hi = bid[i]; cnt = 0
    k = i - 1
    while k >= 0 and ts[k] >= cutoff:
        if bid[k] < lo: lo = bid[k]
        if bid[k] > hi: hi = bid[k]
        cnt += 1
        k -= 1
    return lo, hi, cnt


@njit(cache=True)
def _spread_quantiles_30s(bid: np.ndarray, ask: np.ndarray, ts: np.ndarray,
                           i: int) -> tuple[float, float, float]:
    """Spread p50 / p75 / p95 over last 30 s. Selection sort over the small
       sample (<= a few hundred ticks) — cheap in numba."""
    cutoff = ts[i] - np.int64(30 * 1_000_000_000)
    # Count first
    k = i - 1; n = 0
    while k >= 0 and ts[k] >= cutoff:
        n += 1
        k -= 1
    if n < 3:
        s = (ask[i] - bid[i]) / PIP
        return s, s, s
    buf = np.empty(n, dtype=np.float64)
    k = i - 1; j = 0
    while k >= 0 and ts[k] >= cutoff:
        buf[j] = (ask[k] - bid[k]) / PIP
        j += 1
        k -= 1
    # Simple sort for small n
    buf.sort()
    p50 = buf[n // 2]
    p75 = buf[(3 * n) // 4]
    p95 = buf[int(0.95 * n)]
    return p50, p75, p95


@njit(cache=True)
def _session_so_far(bid: np.ndarray, ts: np.ndarray, i: int,
                     session_start_h: int) -> tuple[float, float, int]:
    """Running min/max of bid since 07:00 UTC of the same day."""
    day_ns  = np.int64(24 * 3_600 * 1_000_000_000)
    hour_ns = np.int64(3_600 * 1_000_000_000)
    sess_ns = (ts[i] // day_ns) * day_ns + session_start_h * hour_ns
    if ts[i] < sess_ns:
        # Before session start; use the running since day start
        day_start_ns = (ts[i] // day_ns) * day_ns
        sess_ns = day_start_ns
    # Binary search for first index at ts >= sess_ns
    lo_idx = 0
    hi_idx = i
    while lo_idx < hi_idx:
        mid = (lo_idx + hi_idx) >> 1
        if ts[mid] < sess_ns: lo_idx = mid + 1
        else: hi_idx = mid
    if lo_idx > i:
        return bid[i], bid[i], 1
    lo = bid[lo_idx]; hi = bid[lo_idx]
    for k in range(lo_idx + 1, i + 1):
        if bid[k] < lo: lo = bid[k]
        if bid[k] > hi: hi = bid[k]
    return lo, hi, i - lo_idx + 1


@njit(cache=True)
def _micros_run(bid: np.ndarray, i: int, lookback: int = 20) -> int:
    """Signed length of the current same-direction run of bid deltas.
       Positive = up run length (up to lookback). Negative = down."""
    if i < 2:
        return 0
    last_sign = 0
    run = 0
    for k in range(i, i - lookback, -1):
        if k - 1 < 0: break
        d = bid[k] - bid[k - 1]
        if d > 0: s = 1
        elif d < 0: s = -1
        else: s = 0
        if last_sign == 0:
            if s != 0:
                last_sign = s; run = 1
            else:
                break  # tick with no change => no run from here
        else:
            if s == last_sign:
                run += 1
            else:
                break
    return last_sign * run


@njit(cache=True)
def _mid_change_over_ns(bid: np.ndarray, ask: np.ndarray, ts: np.ndarray,
                         i: int, window_ns: np.int64) -> tuple[float, float]:
    """Return (signed_change_pip, abs_change_pip) for mid over last window_ns."""
    cutoff = ts[i] - window_ns
    # Find earliest tick k with ts[k] >= cutoff via linear scan
    k = i - 1
    while k > 0 and ts[k - 1] >= cutoff:
        k -= 1
    mid_now = (bid[i] + ask[i]) * 0.5
    mid_then = (bid[k] + ask[k]) * 0.5
    d = (mid_now - mid_then) / PIP
    return d, abs(d)


@njit(cache=True)
def build_bus(bid: np.ndarray, ask: np.ndarray, ts: np.ndarray,
              session_start_h: int,
              prev_d1_hi: float, prev_d1_lo: float, prev_d1_close: float) -> np.ndarray:
    """Main per-tick feature extractor. Returns array (n_ticks, N_COLS)."""
    n = bid.shape[0]
    out = np.zeros((n, N_COLS), dtype=np.float64)
    w60 = np.int64(60 * 1_000_000_000)
    w300 = np.int64(300 * 1_000_000_000)
    w900 = np.int64(900 * 1_000_000_000)
    w30 = np.int64(30 * 1_000_000_000)
    for i in range(n):
        lo60, hi60, c60   = _window_minmax_count(bid, ts, i, w60)
        lo300, hi300, c300 = _window_minmax_count(bid, ts, i, w300)
        lo900, hi900, c900 = _window_minmax_count(bid, ts, i, w900)
        sess_lo, sess_hi, sess_c = _session_so_far(bid, ts, i, session_start_h)
        spr_med, spr_p75, spr_p95 = _spread_quantiles_30s(bid, ask, ts, i)
        run = _micros_run(bid, i, 20)
        vel_signed, vel_abs = _mid_change_over_ns(bid, ask, ts, i, w30)
        out[i, COL_BID_LO_60] = lo60
        out[i, COL_BID_HI_60] = hi60
        out[i, COL_TICKS_60]  = c60
        out[i, COL_BID_LO_300] = lo300
        out[i, COL_BID_HI_300] = hi300
        out[i, COL_TICKS_300]  = c300
        out[i, COL_BID_LO_900] = lo900
        out[i, COL_BID_HI_900] = hi900
        out[i, COL_TICKS_900]  = c900
        out[i, COL_SESSION_LO] = sess_lo
        out[i, COL_SESSION_HI] = sess_hi
        out[i, COL_SESSION_TICKS] = sess_c
        out[i, COL_SPREAD_30s_MED] = spr_med
        out[i, COL_SPREAD_30s_P75] = spr_p75
        out[i, COL_SPREAD_30s_P95] = spr_p95
        out[i, COL_MICROS_SAME_DIR_RUN] = run
        out[i, COL_MID_VEL_30s] = vel_signed / 30.0  # pips per second
        out[i, COL_RET_ABS_30s] = vel_abs
        out[i, COL_D1_HI]    = prev_d1_hi
        out[i, COL_D1_LO]    = prev_d1_lo
        out[i, COL_D1_CLOSE] = prev_d1_close
    return out


# ---------------------------------------------------------------------
# Convenience loader for a date
# ---------------------------------------------------------------------

def load_day(date: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    yr = date[:4]
    t = pq.read_table(CACHE_DIR / yr / f"{date}.parquet",
                      columns=["ts_utc", "bid", "ask"])
    ts = t["ts_utc"].to_numpy().astype("datetime64[ns]").astype(np.int64)
    bid = t["bid"].to_numpy().astype(np.float64)
    ask = t["ask"].to_numpy().astype(np.float64)
    return ts, bid, ask


def prev_day_hlc(date: str) -> tuple[float, float, float]:
    """Previous UTC day's (hi, lo, close) using the parquet cache. Zero if none."""
    d = pd.to_datetime(date)
    prev = (d - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    yr = prev[:4]
    p = CACHE_DIR / yr / f"{prev}.parquet"
    if not p.exists():
        return 0.0, 0.0, 0.0
    t = pq.read_table(p, columns=["bid", "ask"])
    bid = t["bid"].to_numpy().astype(np.float64)
    if bid.shape[0] == 0: return 0.0, 0.0, 0.0
    return float(bid.max()), float(bid.min()), float(bid[-1])


def run_day(date: str, session_start_h: int = 7) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Load + build. Returns (bus_matrix, ts, bid, ask)."""
    ts, bid, ask = load_day(date)
    hi, lo, close = prev_day_hlc(date)
    m = build_bus(bid, ask, ts, session_start_h, hi, lo, close)
    return m, ts, bid, ask


# ---------------------------------------------------------------------
# Unit test: completeness
# ---------------------------------------------------------------------

def test_completeness(date: str = "2024-06-20") -> None:
    """At every tick, every column must be finite (no NaN, no Inf, no uninit)."""
    m, ts, bid, ask = run_day(date)
    assert np.all(np.isfinite(m)), "non-finite values in bus matrix"
    # Session min/max monotone (min non-increasing, max non-decreasing until reset)
    # within a session
    # Just check ranges are reasonable
    assert m[:, COL_BID_LO_60].min() > 0, "bid_lo_60 appears to be uninit (<=0)"
    assert m[:, COL_BID_HI_60].max() < 10, "bid_hi_60 unreasonably large"
    assert (m[:, COL_TICKS_60] >= 0).all()
    assert (m[:, COL_TICKS_300] >= 0).all()
    print(f"[TimescaleBus] completeness OK on {date}, {len(ts)} ticks, {m.shape[1]} cols")


if __name__ == "__main__":
    import sys
    date = sys.argv[1] if len(sys.argv) > 1 else "2024-06-20"
    test_completeness(date)
