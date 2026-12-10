"""
Machinery V2 — derived from the 95%-reversal finding in leg_pattern_analysis.

Entry trigger:
  Observe the 60-s window ending at tick i. Let:
     pre_range = max(bid[prior 60s]) - min(bid[prior 60s])
     pre_net   = bid[i-1] - bid[window_start]
  A real leg is characterised by:
     1. Sufficient pre-activity:  pre_range >= pre_min_range_pips
     2. Clear pre-direction:      |pre_net| >= pre_min_net_pips
     3. Reversal trigger: price now moves OPPOSITE to pre_net by
        confirm_pips within the next tick(s).
  Specifically: if pre_net > 0 (pre-up), a short signal fires when
  bid[i] drops confirm_pips below the pre-window max.
  Symmetric for long when pre_net < 0.

Session gate: only between session_start_h and session_end_h (UTC).

Exit management: fixed SL/TP + optional trailing, same as machinery_v1.

Max N trades per day; pacing wait between trades.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from numba import njit

sys.path.insert(0, str(Path(__file__).parent))
from sim import iter_cache, load_day_arrays

PIP = 1e-4
CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")


@njit(cache=True)
def run_machinery_v2(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                     pre_window_s: int, pre_min_range_pips: float,
                     pre_min_net_pips: float, confirm_pips: float,
                     sl_pips: float, tp_pips: float,
                     trail_arm_pips: float, trail_step_pips: float,
                     session_start_h: int, session_end_h: int,
                     max_trades_per_day: int, cooldown_s: int) -> tuple[np.ndarray, int]:
    """
    Pre-window reversal entry + trail exit. Returns trade rows with same
    schema as machinery_v1.
    """
    n = bid.shape[0]
    rows = np.zeros((max(1, max_trades_per_day * 2 + 2), 8), dtype=np.float64)
    k = 0
    pos = 0
    entry_px = 0.0
    entry_ns = np.int64(0)
    sl_px = 0.0
    tp_px = 0.0
    peak_fav = 0.0
    trades_today = 0
    last_exit_ns = np.int64(-1_000_000_000_000_000_000)
    day_ns   = np.int64(24 * 3_600 * 1_000_000_000)
    hour_ns  = np.int64(3_600 * 1_000_000_000)
    pre_ns   = np.int64(pre_window_s * 1_000_000_000)
    cd_ns    = np.int64(cooldown_s * 1_000_000_000)
    cur_day = ts[0] // day_ns
    # Running pre-window max/min via two pointers
    win_lo_idx = 0  # earliest idx within pre_ns ago
    # (Compute per-tick; O(N^2) in worst case for lo/hi scan, but short window)
    for i in range(1, n):
        # Day boundary reset
        d = ts[i] // day_ns
        if d != cur_day:
            cur_day = d
            trades_today = 0
            # Close any open
            if pos != 0:
                if pos == +1:
                    exit_px = bid[i - 1]; pnl = (exit_px - entry_px) / PIP
                else:
                    exit_px = ask[i - 1]; pnl = (entry_px - exit_px) / PIP
                rows[k, 0] = entry_ns; rows[k, 1] = ts[i - 1]; rows[k, 2] = pos
                rows[k, 3] = entry_px; rows[k, 4] = exit_px; rows[k, 5] = pnl
                rows[k, 6] = ts[i - 1] - entry_ns; rows[k, 7] = 2.0
                k += 1; pos = 0
                last_exit_ns = ts[i - 1]
        hour = (ts[i] // hour_ns) % 24
        in_session = (hour >= session_start_h) and (hour < session_end_h)
        # Position management
        if pos != 0:
            if pos == +1:
                fav = bid[i] - entry_px
                if fav > peak_fav:
                    peak_fav = fav
                    if fav >= trail_arm_pips * PIP:
                        new_sl = entry_px + peak_fav - trail_step_pips * PIP
                        if new_sl > sl_px: sl_px = new_sl
                if bid[i] <= sl_px:
                    exit_px = bid[i]; pnl = (exit_px - entry_px) / PIP; reason = 1.0
                elif bid[i] >= tp_px:
                    exit_px = bid[i]; pnl = (exit_px - entry_px) / PIP; reason = 0.0
                elif not in_session:
                    exit_px = bid[i]; pnl = (exit_px - entry_px) / PIP; reason = 4.0
                else:
                    continue  # keep holding; skip rest of iteration
            else:
                fav = entry_px - ask[i]
                if fav > peak_fav:
                    peak_fav = fav
                    if fav >= trail_arm_pips * PIP:
                        new_sl = entry_px - peak_fav + trail_step_pips * PIP
                        if new_sl < sl_px: sl_px = new_sl
                if ask[i] >= sl_px:
                    exit_px = ask[i]; pnl = (entry_px - exit_px) / PIP; reason = 1.0
                elif ask[i] <= tp_px:
                    exit_px = ask[i]; pnl = (entry_px - exit_px) / PIP; reason = 0.0
                elif not in_session:
                    exit_px = ask[i]; pnl = (entry_px - exit_px) / PIP; reason = 4.0
                else:
                    continue
            rows[k, 0] = entry_ns; rows[k, 1] = ts[i]; rows[k, 2] = pos
            rows[k, 3] = entry_px; rows[k, 4] = exit_px; rows[k, 5] = pnl
            rows[k, 6] = ts[i] - entry_ns; rows[k, 7] = reason
            k += 1; pos = 0
            last_exit_ns = ts[i]
            continue
        # Entry logic (only if flat, in session, trades left, past cooldown)
        if not in_session: continue
        if trades_today >= max_trades_per_day: continue
        if (ts[i] - last_exit_ns) < cd_ns: continue
        # Advance pre-window pointer
        while win_lo_idx < i and (ts[i] - ts[win_lo_idx]) > pre_ns:
            win_lo_idx += 1
        if i - win_lo_idx < 5: continue  # need some ticks
        # Scan pre-window
        lo = 1e18; hi = -1e18
        for j in range(win_lo_idx, i):
            if bid[j] < lo: lo = bid[j]
            if bid[j] > hi: hi = bid[j]
        pre_range = (hi - lo) / PIP
        if pre_range < pre_min_range_pips: continue
        pre_net = (bid[i - 1] - bid[win_lo_idx]) / PIP
        if abs(pre_net) < pre_min_net_pips: continue
        # Reversal trigger
        confirm_abs = confirm_pips * PIP
        if pre_net > 0:
            # pre-window moved UP → look for SHORT (reversal down)
            if bid[i] <= hi - confirm_abs:
                pos = -1
                entry_px = bid[i]
                entry_ns = ts[i]
                sl_px = entry_px + sl_pips * PIP
                tp_px = entry_px - tp_pips * PIP
                peak_fav = 0.0
                trades_today += 1
        else:
            # pre-window moved DOWN → look for LONG (reversal up)
            if bid[i] >= lo + confirm_abs:
                pos = +1
                entry_px = ask[i]
                entry_ns = ts[i]
                sl_px = entry_px - sl_pips * PIP
                tp_px = entry_px + tp_pips * PIP
                peak_fav = 0.0
                trades_today += 1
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


def run_range(start: str, end: str, params: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    files = sorted(CACHE_DIR.rglob("*.parquet"))
    files = [f for f in files if start <= f.stem <= end]
    day_rows = []
    all_trades = []
    for p in files:
        ts, bid, ask = load_day_arrays(p)
        if bid.shape[0] < 500:
            continue
        trades, n = run_machinery_v2(
            ts, bid, ask,
            int(params["pre_window_s"]),
            float(params["pre_min_range_pips"]),
            float(params["pre_min_net_pips"]),
            float(params["confirm_pips"]),
            float(params["sl_pips"]), float(params["tp_pips"]),
            float(params["trail_arm_pips"]), float(params["trail_step_pips"]),
            int(params["session_start_h"]), int(params["session_end_h"]),
            int(params["max_trades_per_day"]),
            int(params["cooldown_s"]),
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
