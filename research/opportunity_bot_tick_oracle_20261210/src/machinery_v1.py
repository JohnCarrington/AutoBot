"""
Machinery V1: a strategy whose entry logic is derived from the empirical
tick-context patterns of 517 reverse-engineered 100-pip-reaching days.

This file stays a template until leg_context.parquet lands and we can fit
the actual trigger thresholds. The class architecture is finalised so that
plugging in concrete parameters from the data is a one-line change.

Entry trigger (D-pip breakout from a rolling-N-tick reference):
  - Maintain a rolling anchor over the last `anchor_ticks` ticks on bid.
  - Long signal when bid > anchor_min + D * PIP for `confirm_ticks` consecutive.
  - Short signal when bid < anchor_max - D * PIP for `confirm_ticks` consecutive.
  - Optional gate: must be inside an active session (hour in `session_hours`).

Exit management:
  - Initial SL at entry -/+ sl_pips.
  - Target: entry +/- tp_pips.
  - Trail stop once `trail_arm_pips` of favourable progress: trail
    `trail_step_pips` behind running favourable extreme.
  - EOD flatten.

One position at a time per day. Max `max_trades_per_day`.

Parameters are chosen from the recognition-curve + MAE analysis in
leg_context.py's output:
  D (pips) — set at the elbow of (remain_pips vs false-positive rate)
  SL      — set > p75 of MAE for detected legs
  TP      — set at p25 of remain pips (conservative)
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from numba import njit

sys.path.insert(0, str(Path(__file__).parent))
from sim import iter_cache, load_day_arrays, summarize

PIP = 1e-4
CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")


@njit(cache=True)
def run_machinery_v1(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                     anchor_ticks: int, confirm_ticks: int, D_pips: float,
                     sl_pips: float, tp_pips: float,
                     trail_arm_pips: float, trail_step_pips: float,
                     session_start_h: int, session_end_h: int,
                     max_trades_per_day: int) -> tuple[np.ndarray, int]:
    """
    Returns trades array (cols: entry_ns, exit_ns, side, entry_px, exit_px,
                               pnl_pip, duration_ns, exit_reason)
    exit_reason: 0=tp 1=sl 2=eod 3=max_trades 4=session_end
    """
    n = bid.shape[0]
    rows = np.zeros((max(1, max_trades_per_day * 2), 8), dtype=np.float64)
    k = 0
    # State
    pos = 0  # 0, +1, -1
    entry_px = 0.0
    entry_ns = np.int64(0)
    sl_px = 0.0
    tp_px = 0.0
    peak_fav = 0.0
    trades_today = 0
    day_ns = np.int64(24 * 3_600 * 1_000_000_000)
    hour_ns = np.int64(3_600 * 1_000_000_000)
    cur_day = ts[0] // day_ns
    # Confirmation accumulators
    long_streak = 0
    short_streak = 0
    for i in range(anchor_ticks, n):
        # Day boundary reset
        d = ts[i] // day_ns
        if d != cur_day:
            cur_day = d
            trades_today = 0
            long_streak = 0
            short_streak = 0
            # Close any open at prior-day's last tick (shouldn't happen but defensive)
            if pos != 0:
                if pos == +1:
                    exit_px = bid[i - 1]; pnl = (exit_px - entry_px) / PIP
                else:
                    exit_px = ask[i - 1]; pnl = (entry_px - exit_px) / PIP
                rows[k, 0] = entry_ns; rows[k, 1] = ts[i - 1]
                rows[k, 2] = pos; rows[k, 3] = entry_px; rows[k, 4] = exit_px
                rows[k, 5] = pnl; rows[k, 6] = ts[i - 1] - entry_ns
                rows[k, 7] = 2.0
                k += 1
                pos = 0
        hour = (ts[i] // hour_ns) % 24
        in_session = (hour >= session_start_h) and (hour < session_end_h)
        if pos != 0:
            # Manage position
            if pos == +1:
                # Trail stop
                fav = bid[i] - entry_px
                if fav > peak_fav:
                    peak_fav = fav
                    if fav >= trail_arm_pips * PIP:
                        new_sl = entry_px + peak_fav - trail_step_pips * PIP
                        if new_sl > sl_px: sl_px = new_sl
                # SL / TP
                if bid[i] <= sl_px:
                    exit_px = bid[i]; pnl = (exit_px - entry_px) / PIP
                    rows[k, 0] = entry_ns; rows[k, 1] = ts[i]; rows[k, 2] = pos
                    rows[k, 3] = entry_px; rows[k, 4] = exit_px; rows[k, 5] = pnl
                    rows[k, 6] = ts[i] - entry_ns; rows[k, 7] = 1.0
                    k += 1; pos = 0
                elif bid[i] >= tp_px:
                    exit_px = bid[i]; pnl = (exit_px - entry_px) / PIP
                    rows[k, 0] = entry_ns; rows[k, 1] = ts[i]; rows[k, 2] = pos
                    rows[k, 3] = entry_px; rows[k, 4] = exit_px; rows[k, 5] = pnl
                    rows[k, 6] = ts[i] - entry_ns; rows[k, 7] = 0.0
                    k += 1; pos = 0
                elif not in_session:
                    # Close at session end
                    exit_px = bid[i]; pnl = (exit_px - entry_px) / PIP
                    rows[k, 0] = entry_ns; rows[k, 1] = ts[i]; rows[k, 2] = pos
                    rows[k, 3] = entry_px; rows[k, 4] = exit_px; rows[k, 5] = pnl
                    rows[k, 6] = ts[i] - entry_ns; rows[k, 7] = 4.0
                    k += 1; pos = 0
            else:  # short
                fav = entry_px - ask[i]
                if fav > peak_fav:
                    peak_fav = fav
                    if fav >= trail_arm_pips * PIP:
                        new_sl = entry_px - peak_fav + trail_step_pips * PIP
                        if new_sl < sl_px: sl_px = new_sl
                if ask[i] >= sl_px:
                    exit_px = ask[i]; pnl = (entry_px - exit_px) / PIP
                    rows[k, 0] = entry_ns; rows[k, 1] = ts[i]; rows[k, 2] = pos
                    rows[k, 3] = entry_px; rows[k, 4] = exit_px; rows[k, 5] = pnl
                    rows[k, 6] = ts[i] - entry_ns; rows[k, 7] = 1.0
                    k += 1; pos = 0
                elif ask[i] <= tp_px:
                    exit_px = ask[i]; pnl = (entry_px - exit_px) / PIP
                    rows[k, 0] = entry_ns; rows[k, 1] = ts[i]; rows[k, 2] = pos
                    rows[k, 3] = entry_px; rows[k, 4] = exit_px; rows[k, 5] = pnl
                    rows[k, 6] = ts[i] - entry_ns; rows[k, 7] = 0.0
                    k += 1; pos = 0
                elif not in_session:
                    exit_px = ask[i]; pnl = (entry_px - exit_px) / PIP
                    rows[k, 0] = entry_ns; rows[k, 1] = ts[i]; rows[k, 2] = pos
                    rows[k, 3] = entry_px; rows[k, 4] = exit_px; rows[k, 5] = pnl
                    rows[k, 6] = ts[i] - entry_ns; rows[k, 7] = 4.0
                    k += 1; pos = 0
        if pos == 0 and in_session and trades_today < max_trades_per_day:
            # Compute rolling anchor
            lo = 1e18; hi = -1e18
            for j in range(i - anchor_ticks, i):
                if bid[j] < lo: lo = bid[j]
                if bid[j] > hi: hi = bid[j]
            d_abs = D_pips * PIP
            if bid[i] > lo + d_abs:
                long_streak += 1
                short_streak = 0
            elif bid[i] < hi - d_abs:
                short_streak += 1
                long_streak = 0
            else:
                long_streak = 0
                short_streak = 0
            if long_streak >= confirm_ticks:
                pos = +1
                entry_px = ask[i]
                entry_ns = ts[i]
                sl_px = entry_px - sl_pips * PIP
                tp_px = entry_px + tp_pips * PIP
                peak_fav = 0.0
                trades_today += 1
                long_streak = 0
                short_streak = 0
            elif short_streak >= confirm_ticks:
                pos = -1
                entry_px = bid[i]
                entry_ns = ts[i]
                sl_px = entry_px + sl_pips * PIP
                tp_px = entry_px - tp_pips * PIP
                peak_fav = 0.0
                trades_today += 1
                long_streak = 0
                short_streak = 0
    # Close at end
    if pos != 0:
        if pos == +1:
            exit_px = bid[-1]; pnl = (exit_px - entry_px) / PIP
        else:
            exit_px = ask[-1]; pnl = (entry_px - exit_px) / PIP
        rows[k, 0] = entry_ns; rows[k, 1] = ts[-1]; rows[k, 2] = pos
        rows[k, 3] = entry_px; rows[k, 4] = exit_px; rows[k, 5] = pnl
        rows[k, 6] = ts[-1] - entry_ns; rows[k, 7] = 2.0
        k += 1
    return rows[:k].copy(), k


def run_range(start: str, end: str, params: dict) -> pd.DataFrame:
    """Run machinery_v1 over a date range; return per-day summary."""
    files = sorted(CACHE_DIR.rglob("*.parquet"))
    files = [f for f in files if start <= f.stem <= end]
    day_rows = []
    all_trades = []
    for p in files:
        ts, bid, ask = load_day_arrays(p)
        if bid.shape[0] < 500:
            continue
        trades, n = run_machinery_v1(
            ts, bid, ask,
            int(params["anchor_ticks"]), int(params["confirm_ticks"]),
            float(params["D_pips"]),
            float(params["sl_pips"]), float(params["tp_pips"]),
            float(params["trail_arm_pips"]), float(params["trail_step_pips"]),
            int(params["session_start_h"]), int(params["session_end_h"]),
            int(params["max_trades_per_day"]),
        )
        pnl = float(trades[:, 5].sum()) if n else 0.0
        day_rows.append({"date": p.stem, "trades": n, "pnl_pip": pnl,
                         "wins": int((trades[:, 5] > 0).sum()) if n else 0,
                         "losses": int((trades[:, 5] < 0).sum()) if n else 0})
        if n:
            for r in trades:
                all_trades.append({
                    "date": p.stem,
                    "entry_ns": int(r[0]), "exit_ns": int(r[1]),
                    "side": int(r[2]),
                    "entry_px": float(r[3]), "exit_px": float(r[4]),
                    "pnl_pip": float(r[5]),
                    "duration_s": int(r[6]) / 1e9,
                    "exit_reason": int(r[7]),
                })
    return pd.DataFrame(day_rows), pd.DataFrame(all_trades)


if __name__ == "__main__":
    # Smoke test
    params = dict(anchor_ticks=500, confirm_ticks=2, D_pips=5,
                  sl_pips=8, tp_pips=40,
                  trail_arm_pips=15, trail_step_pips=10,
                  session_start_h=7, session_end_h=20,
                  max_trades_per_day=3)
    pd_df, trades = run_range("2024-01-01", "2024-01-31", params)
    print(pd_df.describe())
    print(f"total pips: {pd_df['pnl_pip'].sum():.1f}, trades: {trades.shape[0]}")
