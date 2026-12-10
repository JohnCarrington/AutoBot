"""
Correct hindsight oracle.

The earlier tick-level DP is correct for UNLIMITED-switches / NO constraints
(oracle_strict, oracle_single, oracle_signal_only — all three reproduce
brute-force references on random fuzz). It is INCORRECT when a min-hold or
min-move constraint is active: the single-state reduction (max of long_pnl
across entries) drops entry-index information that those constraints need.

This module implements a provably-correct interval-scheduling algorithm
(reference-A style) in numba, run on 5-minute bar aggregates. Per bar we
store (bid_lo, bid_hi, ask_lo, ask_hi, bid_open, bid_close, ask_open, ask_close)
so we can evaluate both an upper-bound ("best-in-bar fills") and a lower-
bound ("open-to-close fills") oracle.

Complexity: O(B^2) per day with B=288 bars → ~83 k ops/day → <0.1 s/day.

Writes:
  results/oracle_correct_per_day.csv

Validation:
  tests/test_oracle_correct.py compares against the Python reference-A on
  tick-level random sequences (N <= 15).
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from numba import njit

CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
OUT_PATH  = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results/oracle_correct_per_day.csv")

PIP = 1e-4
BAR_SECONDS = 300  # 5-minute bars


@njit(cache=True)
def interval_scheduling_max(entry_i: np.ndarray, exit_i: np.ndarray,
                            pnl: np.ndarray) -> tuple[float, int]:
    """
    Classical weighted interval scheduling.
    Inputs sorted by exit_i ascending. Non-overlap: exit_i[a] < entry_i[b].

    Returns (max_pnl, trade_count).
    """
    n = entry_i.shape[0]
    if n == 0:
        return 0.0, 0
    # best_up_to[k] = max PnL using any subset of intervals [0..k]
    best = np.zeros(n, dtype=np.float64)
    cnt  = np.zeros(n, dtype=np.int64)
    # For each k, find p[k] = largest j < k with exit_i[j] < entry_i[k]
    # Inputs are sorted by exit_i ascending so binary search works.
    for k in range(n):
        s_k = entry_i[k]
        # Binary search: largest j in [0..k-1] with exit_i[j] < s_k
        lo, hi = 0, k - 1
        j = -1
        while lo <= hi:
            mid = (lo + hi) >> 1
            if exit_i[mid] < s_k:
                j = mid
                lo = mid + 1
            else:
                hi = mid - 1
        inc_val = pnl[k]
        inc_cnt = 1
        if j >= 0:
            inc_val += best[j]
            inc_cnt += cnt[j]
        skip_val = best[k - 1] if k > 0 else 0.0
        skip_cnt = cnt[k - 1]  if k > 0 else 0
        if inc_val > skip_val or (inc_val == skip_val and inc_cnt > skip_cnt):
            best[k] = inc_val
            cnt[k]  = inc_cnt
        else:
            best[k] = skip_val
            cnt[k]  = skip_cnt
    return best[-1], int(cnt[-1])


@njit(cache=True)
def bar_oracle_pnl(bar_start_ns: np.ndarray, bar_end_ns: np.ndarray,
                   bid_lo: np.ndarray, bid_hi: np.ndarray,
                   ask_lo: np.ndarray, ask_hi: np.ndarray,
                   bid_open: np.ndarray, bid_close: np.ndarray,
                   ask_open: np.ndarray, ask_close: np.ndarray,
                   min_hold_ns: np.int64, min_move: float,
                   use_extremes: bool) -> tuple[float, int]:
    """
    Enumerate candidate trades between bars i and j (i < j), choosing the
    best-pnl side. Apply min_hold (end-of-bar-j minus start-of-bar-i time
    separation) and min_move filters. Then solve max-weight interval
    scheduling.

    use_extremes=True: longs buy at bar-i ask_lo, sell at bar-j bid_hi.
                       shorts sell at bar-i bid_hi, buy at bar-j ask_lo.
                       (UPPER BOUND — assumes perfect intra-bar timing.)
    use_extremes=False: use bar open/close. longs buy ask_open[i], sell bid_close[j].
                        (LOWER BOUND.)
    """
    n = bar_start_ns.shape[0]
    # Preallocate
    cap = n * (n - 1) // 2 * 2  # 2 sides
    cap = max(cap, 1)
    ent = np.zeros(cap, dtype=np.int64)
    ext = np.zeros(cap, dtype=np.int64)
    pnl = np.zeros(cap, dtype=np.float64)
    k = 0
    for i in range(n - 1):
        for j in range(i + 1, n):
            # Hold measured from bar i start to bar j end (most generous)
            if (bar_end_ns[j] - bar_start_ns[i]) < min_hold_ns:
                continue
            if use_extremes:
                p_long  = bid_hi[j] - ask_lo[i]
                p_short = bid_hi[i] - ask_lo[j]
            else:
                p_long  = bid_close[j] - ask_open[i]
                p_short = bid_open[i] - ask_close[j]
            if p_long >= min_move:
                ent[k] = i; ext[k] = j; pnl[k] = p_long
                k += 1
            if p_short >= min_move:
                ent[k] = i; ext[k] = j; pnl[k] = p_short
                k += 1
    if k == 0:
        return 0.0, 0
    # Sort by exit index
    idx = np.argsort(ext[:k], kind="mergesort")
    ent_s = ent[:k][idx]
    ext_s = ext[:k][idx]
    pnl_s = pnl[:k][idx]
    return interval_scheduling_max(ent_s, ext_s, pnl_s)


def load_bars(path: Path):
    """Aggregate ticks to 5-min bars. Returns dict of numpy arrays."""
    t = pq.read_table(path, columns=["ts_utc", "bid", "ask"])
    ts = t["ts_utc"].to_numpy().astype("datetime64[ns]").astype(np.int64)
    bid = t["bid"].to_numpy().astype(np.float64)
    ask = t["ask"].to_numpy().astype(np.float64)
    if ts.shape[0] < 2:
        return None
    # Bin to 5-min bars (300 seconds)
    bar_idx = ts // (BAR_SECONDS * 1_000_000_000)
    # Find boundaries
    _, first_idx = np.unique(bar_idx, return_index=True)
    first_idx = np.sort(first_idx)
    # Build per-bar arrays
    n = len(first_idx)
    bar_start_ns = np.zeros(n, dtype=np.int64)
    bar_end_ns   = np.zeros(n, dtype=np.int64)
    bid_lo = np.zeros(n); bid_hi = np.zeros(n)
    ask_lo = np.zeros(n); ask_hi = np.zeros(n)
    bid_open = np.zeros(n); bid_close = np.zeros(n)
    ask_open = np.zeros(n); ask_close = np.zeros(n)
    for b in range(n):
        s = first_idx[b]
        e = first_idx[b + 1] if b + 1 < n else len(ts)
        bar_start_ns[b] = ts[s]
        bar_end_ns[b]   = ts[e - 1]
        bid_lo[b] = bid[s:e].min(); bid_hi[b] = bid[s:e].max()
        ask_lo[b] = ask[s:e].min(); ask_hi[b] = ask[s:e].max()
        bid_open[b]  = bid[s];   bid_close[b]  = bid[e - 1]
        ask_open[b]  = ask[s];   ask_close[b]  = ask[e - 1]
    return dict(n=n, bar_start_ns=bar_start_ns, bar_end_ns=bar_end_ns,
                bid_lo=bid_lo, bid_hi=bid_hi, ask_lo=ask_lo, ask_hi=ask_hi,
                bid_open=bid_open, bid_close=bid_close,
                ask_open=ask_open, ask_close=ask_close)


def process_day(path: Path) -> dict | None:
    b = load_bars(path)
    if b is None or b["n"] < 2:
        return None
    args = (b["bar_start_ns"], b["bar_end_ns"],
            b["bid_lo"], b["bid_hi"], b["ask_lo"], b["ask_hi"],
            b["bid_open"], b["bid_close"], b["ask_open"], b["ask_close"])
    # UPPER bound (extremes within bar)
    px_u_mm0_h0,  n_u_mm0_h0  = bar_oracle_pnl(*args, np.int64(0),           0.0,         True)
    px_u_mm1_h0,  n_u_mm1_h0  = bar_oracle_pnl(*args, np.int64(0),           1.0 * PIP,   True)
    px_u_mm1_h300,n_u_mm1_h300= bar_oracle_pnl(*args, np.int64(300_000_000_000), 1.0 * PIP, True)
    px_u_mm3_h300,n_u_mm3_h300= bar_oracle_pnl(*args, np.int64(300_000_000_000), 3.0 * PIP, True)
    # LOWER bound (open/close only)
    px_l_mm1_h300,n_l_mm1_h300= bar_oracle_pnl(*args, np.int64(300_000_000_000), 1.0 * PIP, False)
    px_l_mm3_h300,n_l_mm3_h300= bar_oracle_pnl(*args, np.int64(300_000_000_000), 3.0 * PIP, False)
    return {
        "date": path.stem,
        "bars": b["n"],
        "upper_strict": px_u_mm0_h0 / PIP, "upper_strict_trades": n_u_mm0_h0,
        "upper_mm1p":   px_u_mm1_h0 / PIP, "upper_mm1p_trades": n_u_mm1_h0,
        "upper_mm1p_h300s": px_u_mm1_h300 / PIP, "upper_mm1p_h300s_trades": n_u_mm1_h300,
        "upper_mm3p_h300s": px_u_mm3_h300 / PIP, "upper_mm3p_h300s_trades": n_u_mm3_h300,
        "lower_mm1p_h300s": px_l_mm1_h300 / PIP, "lower_mm1p_h300s_trades": n_l_mm1_h300,
        "lower_mm3p_h300s": px_l_mm3_h300 / PIP, "lower_mm3p_h300s_trades": n_l_mm3_h300,
    }


def main(limit: int | None = None) -> int:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    files = sorted(CACHE_DIR.rglob("*.parquet"))
    if limit:
        files = files[:limit]
    # Warmup
    dummy_args = (np.array([0, 1], dtype=np.int64), np.array([0, 1], dtype=np.int64),
                  np.array([1.0, 1.0001]), np.array([1.0, 1.0002]),
                  np.array([1.0001, 1.0002]), np.array([1.0001, 1.0003]),
                  np.array([1.0, 1.0001]), np.array([1.0, 1.0001]),
                  np.array([1.0001, 1.0002]), np.array([1.0001, 1.0002]))
    _ = bar_oracle_pnl(*dummy_args, np.int64(0), 0.0, True)
    print(f"{len(files)} days", flush=True)
    rows = []
    for i, p in enumerate(files):
        r = process_day(p)
        if r is None: continue
        rows.append(r)
        if (i + 1) % 50 == 0 or i == len(files) - 1:
            print(f"  [{i+1}/{len(files)}] {p.name} upper_mm1p_h300s={r['upper_mm1p_h300s']:.1f}/{r['upper_mm1p_h300s_trades']} "
                  f"lower_mm1p_h300s={r['lower_mm1p_h300s']:.1f}/{r['lower_mm1p_h300s_trades']}",
                  flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(OUT_PATH, index=False)
    df["year"] = df["date"].str.slice(0, 4)
    print("\n=== summary (pips/day, correct interval-scheduling oracle) ===")
    cols = [c for c in df.columns if c.startswith("upper_") or c.startswith("lower_")]
    cols = [c for c in cols if not c.endswith("_trades")]
    print(df[cols].describe().round(1).T.to_string())
    print("\n=== by year ===")
    print(df.groupby("year")[cols].mean().round(1).T.to_string())
    return 0


if __name__ == "__main__":
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    sys.exit(main(limit))
