"""
Corrected persistence analysis.

Corrections vs persistence.py:
  1. "Neither" (horizon hit without SL/TP) now closes at the executable
     market price at the horizon boundary — long exits at bid, short exits
     at ask — so the realised pnl is signed, not zero.
  2. Execution delay: entry fills at ask/bid of (start_idx + delay_ticks)
     rather than start_idx. Price moves against us during the delay count
     as adverse slippage on entry.
  3. Slippage sensitivity sweep: on top of the natural bid/ask spread, a
     fixed per-round-trip pip cost is subtracted from every realised pnl.
     We report EV under slippage ∈ {0, 0.3, 0.5, 1.0} pips per RT.
  4. Short-direction win case previously set pnl=X, but exit-at-ask takes
     an extra spread. Corrected: pnl = X − (ask_at_exit − bid_at_exit).

Grid: (X_target, Y_stop) with X_target ∈ {5, 8, 10, 15, 20, 30, 40, 60}
                              Y_stop  ∈ {3, 5, 8, 10, 15, 20, 30, 50, 80}
      Plus a separate Y-only sweep up to 80 pips so we can see where wider
      stops stop helping.

Outputs:
  results/persistence_corrected_slip0.csv
  results/persistence_corrected_slip03.csv
  results/persistence_corrected_slip05.csv
  results/persistence_corrected_slip10.csv
  results/persistence_corrected_conditional_D5_slip03.csv
  results/persistence_corrected_conditional_D10_slip03.csv
  results/persistence_corrected_conditional_D15_slip03.csv
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from numba import njit

CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")

PIP = 1e-4
HORIZON_NS = np.int64(4 * 3600 * 1_000_000_000)
SAMPLE_EVERY = 180   # ~1-per-90s typical; reduce from 60 for runtime
DELAY_TICKS = 2    # ~0.5 s execution delay at typical 4 ticks/s
X_GRID = (5, 8, 10, 15, 20, 30, 40, 60)
Y_GRID = (3, 5, 8, 10, 15, 20, 30, 50, 80)
D_CONDITIONALS = (5, 10, 15)


@njit(cache=True)
def trade_outcome_pips(bid: np.ndarray, ask: np.ndarray, ts: np.ndarray,
                       signal_idx: int, direction: int,
                       target_pips: float, stop_pips: float,
                       horizon_ns: np.int64,
                       delay_ticks: int) -> tuple[float, int]:
    """
    Realistic single-trade outcome in pips.
    - Signal at signal_idx, entry fills delay_ticks later at opposite side of book.
    - SL / TP evaluated tick-by-tick; neither case closes at market at horizon.
    - Returns (pnl_pip, exit_reason)  exit_reason: 0 tp, 1 sl, 2 horizon.
    """
    n = bid.shape[0]
    entry_tick = signal_idx + delay_ticks
    if entry_tick + 1 >= n:
        return 0.0, 2
    if direction == +1:
        entry_px = ask[entry_tick]
    else:
        entry_px = bid[entry_tick]
    end_ns = ts[entry_tick] + horizon_ns
    tp_level = (entry_px + target_pips * PIP) if direction == +1 else (entry_px - target_pips * PIP)
    sl_level = (entry_px - stop_pips * PIP)   if direction == +1 else (entry_px + stop_pips * PIP)
    for t in range(entry_tick + 1, n):
        if ts[t] > end_ns:
            # Horizon close at market
            if direction == +1:
                return (bid[t - 1] - entry_px) / PIP, 2
            else:
                return (entry_px - ask[t - 1]) / PIP, 2
        if direction == +1:
            if bid[t] <= sl_level:
                return (bid[t] - entry_px) / PIP, 1
            if bid[t] >= tp_level:
                return (bid[t] - entry_px) / PIP, 0
        else:
            if ask[t] >= sl_level:
                return (entry_px - ask[t]) / PIP, 1
            if ask[t] <= tp_level:
                return (entry_px - ask[t]) / PIP, 0
    # Fell off end of data
    if direction == +1:
        return (bid[-1] - entry_px) / PIP, 2
    return (entry_px - ask[-1]) / PIP, 2


@njit(cache=True)
def process_day_unconditional(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                              target_pips_arr: np.ndarray, stop_pips_arr: np.ndarray,
                              sample_every: int, horizon_ns: np.int64,
                              delay_ticks: int):
    n = bid.shape[0]
    nX = target_pips_arr.shape[0]
    nY = stop_pips_arr.shape[0]
    # Sum realised pnl + counts per (dir, X, Y)
    # 0 = up, 1 = down
    pnl_sum = np.zeros((2, nX, nY), dtype=np.float64)
    n_tp = np.zeros((2, nX, nY), dtype=np.int64)
    n_sl = np.zeros((2, nX, nY), dtype=np.int64)
    n_hz = np.zeros((2, nX, nY), dtype=np.int64)
    total = 0
    for s in range(0, n, sample_every):
        if s + 1 >= n: break
        total += 1
        for xi in range(nX):
            for yi in range(nY):
                X = target_pips_arr[xi]; Y = stop_pips_arr[yi]
                for di, dir_ in enumerate((+1, -1)):
                    pnl, reason = trade_outcome_pips(bid, ask, ts, s, dir_,
                                                    X, Y, horizon_ns, delay_ticks)
                    pnl_sum[di, xi, yi] += pnl
                    if reason == 0: n_tp[di, xi, yi] += 1
                    elif reason == 1: n_sl[di, xi, yi] += 1
                    else: n_hz[di, xi, yi] += 1
    return pnl_sum, n_tp, n_sl, n_hz, total


@njit(cache=True)
def process_day_conditional(ts, bid, ask, D_pips, D_window_s,
                            target_pips_arr, stop_pips_arr,
                            horizon_ns, delay_ticks):
    n = bid.shape[0]
    nX = target_pips_arr.shape[0]
    nY = stop_pips_arr.shape[0]
    pnl_sum = np.zeros((2, nX, nY), dtype=np.float64)
    n_tp = np.zeros((2, nX, nY), dtype=np.int64)
    n_sl = np.zeros((2, nX, nY), dtype=np.int64)
    n_hz = np.zeros((2, nX, nY), dtype=np.int64)
    fires_up = 0; fires_dn = 0
    D_thresh = D_pips * PIP
    win_ns = D_window_s * 1_000_000_000
    lo_idx = 0
    cooldown = 0
    for i in range(1, n):
        while lo_idx < i and (ts[i] - ts[lo_idx]) > win_ns:
            lo_idx += 1
        if i - lo_idx < 5: continue
        lo = bid[lo_idx]; hi = bid[lo_idx]
        for k in range(lo_idx + 1, i + 1):
            if bid[k] < lo: lo = bid[k]
            if bid[k] > hi: hi = bid[k]
        if cooldown > 0:
            cooldown -= 1
            continue
        if bid[i] - lo >= D_thresh:
            fires_up += 1
            for xi in range(nX):
                for yi in range(nY):
                    X = target_pips_arr[xi]; Y = stop_pips_arr[yi]
                    pnl, reason = trade_outcome_pips(bid, ask, ts, i, +1,
                                                    X, Y, horizon_ns, delay_ticks)
                    pnl_sum[0, xi, yi] += pnl
                    if reason == 0: n_tp[0, xi, yi] += 1
                    elif reason == 1: n_sl[0, xi, yi] += 1
                    else: n_hz[0, xi, yi] += 1
            cooldown = 500
        elif hi - bid[i] >= D_thresh:
            fires_dn += 1
            for xi in range(nX):
                for yi in range(nY):
                    X = target_pips_arr[xi]; Y = stop_pips_arr[yi]
                    pnl, reason = trade_outcome_pips(bid, ask, ts, i, -1,
                                                    X, Y, horizon_ns, delay_ticks)
                    pnl_sum[1, xi, yi] += pnl
                    if reason == 0: n_tp[1, xi, yi] += 1
                    elif reason == 1: n_sl[1, xi, yi] += 1
                    else: n_hz[1, xi, yi] += 1
            cooldown = 500
    return pnl_sum, n_tp, n_sl, n_hz, fires_up, fires_dn


def build_rows(pnl_sum, n_tp, n_sl, n_hz, slippage_pips: float, label: str) -> list[dict]:
    rows = []
    nX, nY = pnl_sum.shape[1], pnl_sum.shape[2]
    for di, dir_label in enumerate(("up", "down")):
        for xi in range(nX):
            for yi in range(nY):
                n = int(n_tp[di, xi, yi] + n_sl[di, xi, yi] + n_hz[di, xi, yi])
                if n == 0: continue
                # Apply slippage per fire
                total_pnl = float(pnl_sum[di, xi, yi] - slippage_pips * n)
                ev = total_pnl / n
                rows.append({
                    "label": label,
                    "slippage_pips_per_rt": slippage_pips,
                    "direction": dir_label,
                    "X_target_pips": X_GRID[xi],
                    "Y_stop_pips":   Y_GRID[yi],
                    "n": n, "n_tp": int(n_tp[di, xi, yi]),
                    "n_sl": int(n_sl[di, xi, yi]), "n_hz": int(n_hz[di, xi, yi]),
                    "p_tp": round(n_tp[di, xi, yi] / n, 4),
                    "p_sl": round(n_sl[di, xi, yi] / n, 4),
                    "p_hz": round(n_hz[di, xi, yi] / n, 4),
                    "ev_pips_per_fire": round(ev, 3),
                    "total_pnl_pips": round(total_pnl, 1),
                })
    return rows


def main() -> int:
    sess = pd.read_csv(RESULTS / "session_classes.csv")
    complete_dates = set(sess[sess["session_class"] == "COMPLETE"]["date"].tolist())
    files = sorted(CACHE_DIR.rglob("*.parquet"))
    files = [f for f in files if f.stem in complete_dates]
    print(f"{len(files)} COMPLETE sessions", flush=True)
    tgt = np.array(X_GRID, dtype=np.float64)
    stp = np.array(Y_GRID, dtype=np.float64)
    # Warmup
    _ = trade_outcome_pips(np.array([1.0, 1.0001, 1.0002]),
                           np.array([1.0001, 1.0002, 1.0003]),
                           np.array([0, 1_000_000_000, 2_000_000_000], dtype=np.int64),
                           0, +1, 1.0, 1.0, np.int64(1_000_000_000), 1)
    _ = process_day_unconditional(np.array([0, 1_000_000_000], dtype=np.int64),
                                  np.array([1.0, 1.0001]), np.array([1.0001, 1.0002]),
                                  tgt, stp, 1, np.int64(1_000_000_000), 0)
    _ = process_day_conditional(np.array([0, 1_000_000_000], dtype=np.int64),
                                np.array([1.0, 1.0001]), np.array([1.0001, 1.0002]),
                                5.0, 60, tgt, stp, np.int64(1_000_000_000), 0)

    nX = len(X_GRID); nY = len(Y_GRID)
    acc_pnl = np.zeros((2, nX, nY), dtype=np.float64)
    acc_tp  = np.zeros((2, nX, nY), dtype=np.int64)
    acc_sl  = np.zeros((2, nX, nY), dtype=np.int64)
    acc_hz  = np.zeros((2, nX, nY), dtype=np.int64)
    acc_samples = 0

    cond_acc = {}
    for D in D_CONDITIONALS:
        cond_acc[D] = dict(p=np.zeros((2, nX, nY), dtype=np.float64),
                           tp=np.zeros((2, nX, nY), dtype=np.int64),
                           sl=np.zeros((2, nX, nY), dtype=np.int64),
                           hz=np.zeros((2, nX, nY), dtype=np.int64),
                           fu=0, fd=0)

    for i, p in enumerate(files):
        t = pq.read_table(p, columns=["ts_utc", "bid", "ask"])
        ts = t["ts_utc"].to_numpy().astype("datetime64[ns]").astype(np.int64)
        bid = t["bid"].to_numpy().astype(np.float64)
        ask = t["ask"].to_numpy().astype(np.float64)
        if bid.shape[0] < 1000: continue
        pnl, tp_, sl_, hz_, s = process_day_unconditional(
            ts, bid, ask, tgt, stp, SAMPLE_EVERY, HORIZON_NS, DELAY_TICKS)
        acc_pnl += pnl; acc_tp += tp_; acc_sl += sl_; acc_hz += hz_
        acc_samples += s
        for D in D_CONDITIONALS:
            pnl, tp_, sl_, hz_, fu, fd = process_day_conditional(
                ts, bid, ask, float(D), 60, tgt, stp, HORIZON_NS, DELAY_TICKS)
            a = cond_acc[D]
            a["p"] += pnl; a["tp"] += tp_; a["sl"] += sl_; a["hz"] += hz_
            a["fu"] += fu; a["fd"] += fd
        if (i + 1) % 50 == 0 or i == len(files) - 1:
            print(f"  [{i+1}/{len(files)}] {p.stem}", flush=True)

    for slip in (0.0, 0.3, 0.5, 1.0):
        rows = build_rows(acc_pnl, acc_tp, acc_sl, acc_hz, slip, f"unconditional_slip{slip}")
        tag = f"{int(slip*10):02d}"
        pd.DataFrame(rows).to_csv(RESULTS / f"persistence_corrected_slip{tag}.csv", index=False)

    for D in D_CONDITIONALS:
        a = cond_acc[D]
        rows = build_rows(a["p"], a["tp"], a["sl"], a["hz"], 0.3, f"cond_D{D}_slip0.3")
        pd.DataFrame(rows).to_csv(RESULTS / f"persistence_corrected_conditional_D{D}_slip03.csv",
                                  index=False)

    # Quick summary at slip=0.3 (standard IG round-trip)
    print("\n=== top 10 unconditional @ slip=0.3 ===")
    df = pd.read_csv(RESULTS / "persistence_corrected_slip03.csv")
    print(df.sort_values("ev_pips_per_fire", ascending=False).head(10).to_string(index=False))

    print("\n=== top 10 unconditional @ slip=0.0 ===")
    df = pd.read_csv(RESULTS / "persistence_corrected_slip00.csv")
    print(df.sort_values("ev_pips_per_fire", ascending=False).head(10).to_string(index=False))

    for D in D_CONDITIONALS:
        print(f"\n=== top 10 conditional D={D} @ slip=0.3 ===")
        df = pd.read_csv(RESULTS / f"persistence_corrected_conditional_D{D}_slip03.csv")
        print(df.sort_values("ev_pips_per_fire", ascending=False).head(10).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
