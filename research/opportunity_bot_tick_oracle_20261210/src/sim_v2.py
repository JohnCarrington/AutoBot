"""
Strategy "Session Impulse Trend" (SIT) + extended simulator.

Core hypothesis — derived from the characterisation (London vol is the
#1 opportunity predictor, 42.8% of days have >= 5p London-open impulse):

  Wait for the London open.  Observe the first `observe_minutes` minutes.
  If bid has moved > `trigger_pips` AND finished within `tail_pips` of
  the extreme in that direction, enter in that direction at the next tick.
  Place SL at the opposite extreme of the observation window + `sl_buffer`.
  Trail stop every `trail_step_pips` of favourable progress.  Target
  distant (`tp_pips`) so profit riders dominate.

The structure is: ONE directional bet per day, keyed to the London impulse.
It is NOT a continuation or reversal rule — it is "take the day's first
clean impulse and let it run".
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from numba import njit

PIP = 1e-4
CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")


@njit(cache=True)
def run_sit_day(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                open_hour: int, observe_minutes: int,
                trigger_pips: float, tail_pips: float,
                sl_buffer_pips: float, tp_pips: float,
                trail_step_pips: float) -> tuple[float, int, int, int]:
    """
    Returns (day_pnl_pips, side, exit_reason, held_ns).
      exit_reason: -1 = no trade, 0 = tp, 1 = sl, 2 = eod
    """
    n = ts.shape[0]
    if n < 100:
        return 0.0, 0, -1, 0
    day0_ns = (ts[0] // (24*3_600*1_000_000_000)) * (24*3_600*1_000_000_000)
    open_ns = day0_ns + open_hour * 3_600 * 1_000_000_000
    obs_end_ns = open_ns + observe_minutes * 60 * 1_000_000_000
    # Find observe window
    i0 = np.searchsorted(ts, open_ns, side="left")
    i1 = np.searchsorted(ts, obs_end_ns, side="left")
    if i1 - i0 < 20:
        return 0.0, 0, -1, 0
    obs_hi = -1e18
    obs_lo =  1e18
    obs_hi_i = i0
    obs_lo_i = i0
    for i in range(i0, i1):
        if bid[i] > obs_hi:
            obs_hi = bid[i]; obs_hi_i = i
        if bid[i] < obs_lo:
            obs_lo = bid[i]; obs_lo_i = i
    range_pips = (obs_hi - obs_lo) / PIP
    if range_pips < trigger_pips:
        return 0.0, 0, -1, 0
    last_obs_bid = bid[i1-1]
    # Entry logic
    dist_from_hi = (obs_hi - last_obs_bid) / PIP
    dist_from_lo = (last_obs_bid - obs_lo) / PIP
    side = 0
    sl_px = 0.0
    if dist_from_hi <= tail_pips and dist_from_hi < dist_from_lo:
        side = +1
        sl_px = obs_lo - sl_buffer_pips * PIP
    elif dist_from_lo <= tail_pips and dist_from_lo < dist_from_hi:
        side = -1
        sl_px = obs_hi + sl_buffer_pips * PIP
    if side == 0:
        return 0.0, 0, -1, 0
    # Enter at next tick
    entry_i = i1
    if entry_i >= n:
        return 0.0, 0, -1, 0
    if side == +1:
        entry_px = ask[entry_i]
        tp_px = entry_px + tp_pips * PIP
    else:
        entry_px = bid[entry_i]
        tp_px = entry_px - tp_pips * PIP
    entry_ns = ts[entry_i]
    trail = trail_step_pips * PIP
    peak_fav = 0.0
    for i in range(entry_i + 1, n):
        b = bid[i]; a = ask[i]
        if side == +1:
            # Trail
            fav = (b - entry_px)
            if fav > peak_fav:
                peak_fav = fav
                # Move stop up
                new_sl = entry_px + peak_fav - trail
                if new_sl > sl_px:
                    sl_px = new_sl
            if b <= sl_px:
                return (b - entry_px) / PIP, side, 1, ts[i] - entry_ns
            if b >= tp_px:
                return (b - entry_px) / PIP, side, 0, ts[i] - entry_ns
        else:
            fav = (entry_px - a)
            if fav > peak_fav:
                peak_fav = fav
                new_sl = entry_px - peak_fav + trail
                if new_sl < sl_px:
                    sl_px = new_sl
            if a >= sl_px:
                return (entry_px - a) / PIP, side, 1, ts[i] - entry_ns
            if a <= tp_px:
                return (entry_px - a) / PIP, side, 0, ts[i] - entry_ns
    # EOD
    if side == +1:
        return (bid[-1] - entry_px) / PIP, side, 2, ts[-1] - entry_ns
    else:
        return (entry_px - ask[-1]) / PIP, side, 2, ts[-1] - entry_ns


def run_sit_range(start: str, end: str, params: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    files = sorted(CACHE_DIR.rglob("*.parquet"))
    files = [f for f in files if start <= f.stem <= end]
    rows_day = []
    rows_tr = []
    for p in files:
        t = pq.read_table(p, columns=["ts_utc", "bid", "ask"])
        ts = t["ts_utc"].to_numpy().astype("datetime64[ns]").astype(np.int64)
        bid = t["bid"].to_numpy().astype(np.float64)
        ask = t["ask"].to_numpy().astype(np.float64)
        pnl, side, reason, held = run_sit_day(
            ts, bid, ask,
            int(params["open_hour"]), int(params["observe_minutes"]),
            float(params["trigger_pips"]), float(params["tail_pips"]),
            float(params["sl_buffer_pips"]), float(params["tp_pips"]),
            float(params["trail_step_pips"]),
        )
        traded = 1 if reason != -1 else 0
        rows_day.append({"date": p.stem, "trades": traded, "pnl_pip": pnl,
                         "wins": 1 if pnl > 0 else 0, "losses": 1 if pnl < 0 else 0})
        if traded:
            rows_tr.append({"date": p.stem, "side": side, "pnl_pip": pnl,
                            "exit_reason": reason, "duration_s": held / 1e9})
    return pd.DataFrame(rows_day), pd.DataFrame(rows_tr)


if __name__ == "__main__":
    # Smoke test
    params = dict(open_hour=8, observe_minutes=60, trigger_pips=10, tail_pips=6,
                  sl_buffer_pips=3, tp_pips=100, trail_step_pips=15)
    pd_df, trades = run_sit_range("2024-01-01", "2024-01-31", params)
    print(pd_df.describe())
    print(f"total: {pd_df['pnl_pip'].sum():.1f}, trades: {pd_df['trades'].sum()}")
