"""
Per-day tick-level features. Joined with oracle output for characterisation
of days where >= 100p is achievable vs not.

Features (per true-UTC calendar day):
  ticks                  — raw tick count
  range_pip              — bid high - bid low (daily envelope)
  bid_lo, bid_hi         — day's extremes
  asian_vol_pip          — sum |mid tick diff| over 00:00-08:00 UTC
  london_vol_pip         — same, 08:00-16:00 UTC
  ny_vol_pip             — same, 13:00-21:00 UTC
  overnight_vol_pip      — same, 21:00-24:00 UTC + 00-06:00 next day
  spread_pip_p25/50/75/95 — intraday spread distribution
  leg_count_5p           — number of 5-pip-amplitude monotone legs on bid
  leg_count_10p          — number of 10-pip-amplitude legs
  leg_count_20p          — number of 20-pip-amplitude legs
  largest_leg_pip        — amplitude of longest leg (any direction)
  largest_leg_dir        — +1 up / -1 down
  trendiness             — largest_leg_pip / sum(all 10p-leg amplitudes)
  reversals_10p          — number of direction flips at 10-pip resolution
  biggest_5m_impulse_pip — largest 5-minute close-open change
  london_open_impulse    — bid move 08:00-08:15 UTC (signed)
  ny_open_impulse        — bid move 13:00-13:15 UTC (signed)
  weekday                — 0=Mon..6=Sun
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from numba import njit

CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
OUT_PATH  = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results/day_features.csv")

PIP = 1e-4


@njit(cache=True)
def legs_by_threshold(bid: np.ndarray, thresh_abs: float):
    """Zigzag-decompose bid into monotone legs of amplitude >= thresh_abs.
    Returns leg amplitudes and signed directions (+1 up, -1 down), plus overall largest."""
    n = bid.shape[0]
    if n < 2:
        return np.zeros(0, dtype=np.float64), np.zeros(0, dtype=np.int32), 0.0, 0
    # Walk: track current pivot, max/min since pivot.
    pivot_idx = 0
    pivot_px = bid[0]
    hi_px = bid[0]
    hi_idx = 0
    lo_px = bid[0]
    lo_idx = 0
    direction = 0  # unknown
    amps = np.zeros(n, dtype=np.float64)
    dirs = np.zeros(n, dtype=np.int32)
    k = 0
    largest = 0.0
    largest_dir = 0
    for i in range(1, n):
        b = bid[i]
        if b > hi_px:
            hi_px = b; hi_idx = i
        if b < lo_px:
            lo_px = b; lo_idx = i
        if direction == 0:
            # bootstrap: whichever excursion from pivot exceeds thresh first
            if (hi_px - pivot_px) >= thresh_abs:
                direction = +1
                pivot_px = hi_px; pivot_idx = hi_idx
                hi_px = b; hi_idx = i
                lo_px = b; lo_idx = i
            elif (pivot_px - lo_px) >= thresh_abs:
                direction = -1
                pivot_px = lo_px; pivot_idx = lo_idx
                hi_px = b; hi_idx = i
                lo_px = b; lo_idx = i
        elif direction == +1:
            # Up leg from pivot_px to hi_px. Reversal when drawdown from hi exceeds thresh.
            if (hi_px - lo_px) >= thresh_abs and lo_idx > hi_idx:
                amp = hi_px - pivot_px
                amps[k] = amp
                dirs[k] = +1
                k += 1
                if amp > largest:
                    largest = amp
                    largest_dir = +1
                direction = -1
                pivot_px = hi_px; pivot_idx = hi_idx
                hi_px = b; hi_idx = i
                lo_px = b; lo_idx = i
        else:
            # direction == -1, down leg from pivot_px to lo_px; reversal when rebound from lo >= thresh
            if (hi_px - lo_px) >= thresh_abs and hi_idx > lo_idx:
                amp = pivot_px - lo_px
                amps[k] = amp
                dirs[k] = -1
                k += 1
                if amp > largest:
                    largest = amp
                    largest_dir = -1
                direction = +1
                pivot_px = lo_px; pivot_idx = lo_idx
                hi_px = b; hi_idx = i
                lo_px = b; lo_idx = i
    # Final open leg
    if direction == +1:
        amp = hi_px - pivot_px
        amps[k] = amp; dirs[k] = +1; k += 1
        if amp > largest:
            largest = amp; largest_dir = +1
    elif direction == -1:
        amp = pivot_px - lo_px
        amps[k] = amp; dirs[k] = -1; k += 1
        if amp > largest:
            largest = amp; largest_dir = -1
    return amps[:k].copy(), dirs[:k].copy(), largest, largest_dir


def session_vol(ts_hour: np.ndarray, mid: np.ndarray, lo: int, hi: int) -> float:
    """Sum |mid_i - mid_{i-1}| for ticks whose UTC hour is in [lo, hi)."""
    if ts_hour.shape[0] < 2:
        return 0.0
    mask = (ts_hour >= lo) & (ts_hour < hi)
    # Use consecutive ticks within mask only
    if mask.sum() < 2:
        return 0.0
    m = mid[mask]
    return float(np.abs(np.diff(m)).sum() / PIP)


def session_move(ts: np.ndarray, bid: np.ndarray, start_h: int, end_h: int) -> float:
    """Signed bid movement from the first tick at or after start_h to the first at end_h."""
    date = pd.to_datetime(ts[0], unit="ns").normalize()
    start_ns = int((date + pd.Timedelta(hours=start_h)).value)
    end_ns   = int((date + pd.Timedelta(hours=end_h)).value)
    i0 = np.searchsorted(ts, start_ns, side="left")
    i1 = np.searchsorted(ts, end_ns, side="left") - 1
    if i0 >= len(bid) or i1 < i0:
        return 0.0
    return float((bid[i1] - bid[i0]) / PIP)


def process_day(path: Path) -> dict | None:
    date = path.stem
    t = pq.read_table(path, columns=["ts_utc", "bid", "ask", "mid"])
    ts = t["ts_utc"].to_numpy().astype("datetime64[ns]").astype(np.int64)
    bid = t["bid"].to_numpy().astype(np.float64)
    ask = t["ask"].to_numpy().astype(np.float64)
    mid = t["mid"].to_numpy().astype(np.float64)
    if bid.shape[0] < 2:
        return None
    hour = ((ts // (3_600 * 1_000_000_000)) % 24).astype(np.int64)
    spread = (ask - bid) / PIP

    amps_5, dirs_5, _, _ = legs_by_threshold(bid, 5 * PIP)
    amps_10, dirs_10, big10, big10_dir = legs_by_threshold(bid, 10 * PIP)
    amps_20, dirs_20, big20, big20_dir = legs_by_threshold(bid, 20 * PIP)

    # 5-min impulse — resample to 5-min closes on mid
    series = pd.Series(mid, index=pd.to_datetime(ts, unit="ns"))
    m5_open  = series.resample("5min").first().dropna()
    m5_close = series.resample("5min").last().dropna()
    if len(m5_open) >= 2:
        diffs = (m5_close.values - m5_open.values) / PIP
        biggest_5m = float(np.max(np.abs(diffs)))
    else:
        biggest_5m = 0.0

    wd = pd.Timestamp(ts[0], unit="ns").weekday()

    return {
        "date": date,
        "ticks": int(bid.shape[0]),
        "range_pip": float((bid.max() - bid.min()) / PIP),
        "bid_lo": float(bid.min()),
        "bid_hi": float(bid.max()),
        "asian_vol_pip":     session_vol(hour, mid, 0, 8),
        "london_vol_pip":    session_vol(hour, mid, 8, 16),
        "ny_vol_pip":        session_vol(hour, mid, 13, 21),
        "overnight_vol_pip": session_vol(hour, mid, 21, 24),
        "spread_pip_p25": float(np.percentile(spread, 25)),
        "spread_pip_p50": float(np.percentile(spread, 50)),
        "spread_pip_p75": float(np.percentile(spread, 75)),
        "spread_pip_p95": float(np.percentile(spread, 95)),
        "leg_count_5p":  int(len(amps_5)),
        "leg_count_10p": int(len(amps_10)),
        "leg_count_20p": int(len(amps_20)),
        "largest_leg_pip": float(big10 / PIP) if big10 > 0 else 0.0,
        "largest_leg_dir": int(big10_dir),
        "trendiness_10p":  float((big10 / PIP) / max(1e-9, (amps_10.sum() / PIP))) if len(amps_10) else 0.0,
        "reversals_10p":   int(max(0, len(amps_10) - 1)),
        "biggest_5m_impulse_pip": biggest_5m,
        "london_open_impulse_15min": session_move(ts, bid, 8, 8) if False else 0.0,  # placeholder; use 15m window
        "london_open_pips_15m": session_move_15m(ts, bid, 8),
        "ny_open_pips_15m": session_move_15m(ts, bid, 13),
        "weekday": int(wd),
    }


def session_move_15m(ts: np.ndarray, bid: np.ndarray, hour: int) -> float:
    """Signed bid move over the 15-minute window starting at UTC hour."""
    date = pd.Timestamp(ts[0], unit="ns").normalize()
    start_ns = int((date + pd.Timedelta(hours=hour)).value)
    end_ns   = int((date + pd.Timedelta(hours=hour, minutes=15)).value)
    i0 = np.searchsorted(ts, start_ns, side="left")
    i1 = np.searchsorted(ts, end_ns, side="left") - 1
    if i0 >= len(bid) or i1 < i0:
        return 0.0
    return float((bid[i1] - bid[i0]) / PIP)


def main(limit: int | None = None) -> int:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    files = sorted(CACHE_DIR.rglob("*.parquet"))
    if limit:
        files = files[:limit]
    print(f"{len(files)} parquet files", flush=True)
    # Warmup
    _ = legs_by_threshold(np.array([1.0, 1.001, 1.0005, 1.002]), 1e-4)
    rows = []
    for i, p in enumerate(files):
        row = process_day(p)
        if row is None:
            continue
        rows.append(row)
        if (i + 1) % 25 == 0 or i == len(files) - 1:
            print(f"  [{i+1}/{len(files)}] {p.name} range={row['range_pip']:.0f} legs10={row['leg_count_10p']} big={row['largest_leg_pip']:.0f}", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(OUT_PATH, index=False)
    print(f"\nwrote {OUT_PATH} ({len(df)} rows)")
    return 0


if __name__ == "__main__":
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    sys.exit(main(limit))
