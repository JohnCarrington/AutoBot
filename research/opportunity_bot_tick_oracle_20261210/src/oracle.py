"""
Hindsight oracle on the TZ-corrected per-day tick cache.

For each true-UTC calendar day we compute several ceilings in pips (1 pip =
0.0001). Pips are NET of the bid/ask spread: buys execute at ask, sells
execute at bid.

  oracle_strict        — unlimited switches, any amplitude (upper bound).
  oracle_min_move_1p   — only legs whose net gain >= 1 pip.
  oracle_min_move_3p   — only legs whose net gain >= 3 pips.
  oracle_min_hold_60s  — legs at least 60 seconds long + >= 1 pip.
  oracle_min_hold_300s — legs at least 300 seconds long + >= 1 pip.
  oracle_single        — single best trade (entry, exit).
  oracle_signal_only   — direction-only (open→close), winner side.
  trades_strict / trades_min_1p / ... — leg counts for each strategy.

Per-day DP is O(N) and JIT'd with numba.
"""
from __future__ import annotations
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from numba import njit

CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
OUT_PATH  = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results/oracle_per_day.csv")

PIP = 1e-4
NEG_INF = -1e18


@njit(cache=True)
def oracle_unlimited_dp(bid: np.ndarray, ask: np.ndarray, min_move: float) -> tuple[float, int]:
    """
    DP: carry (best PnL when flat, best PnL when long, long entry price,
                best PnL when short, short entry price).
    Transitions at each tick:
      exit_from_long  = long_pnl + bid    (if (bid - long_entry) >= min_move)
      exit_from_short = short_pnl - ask   (if (short_entry - ask) >= min_move)
      flat' = max(flat, exit_from_long, exit_from_short)
      open_long  = flat - ask, open_short = flat + bid
      long_pnl, long_entry   = (open_long, ask)   if open_long  > long_pnl
      short_pnl, short_entry = (open_short, bid)  if open_short > short_pnl
    """
    n = bid.shape[0]
    flat = 0.0
    long_pnl  = NEG_INF
    long_entry = 0.0
    short_pnl = NEG_INF
    short_entry = 0.0
    trade_counter = 0  # count exits to flat that improved flat
    for i in range(n):
        b = bid[i]
        a = ask[i]
        efl = NEG_INF
        if long_pnl > NEG_INF:
            if (b - long_entry) >= min_move:
                efl = long_pnl + b
        efs = NEG_INF
        if short_pnl > NEG_INF:
            if (short_entry - a) >= min_move:
                efs = short_pnl - a
        new_flat = flat
        if efl > new_flat:
            new_flat = efl
            trade_counter_candidate = trade_counter + 1
        else:
            trade_counter_candidate = -1
        if efs > new_flat:
            new_flat = efs
            trade_counter_candidate = trade_counter + 1
        # New openings from flat
        ol = flat - a
        os = flat + b
        if ol > long_pnl:
            long_pnl = ol
            long_entry = a
        if os > short_pnl:
            short_pnl = os
            short_entry = b
        if new_flat > flat:
            flat = new_flat
            if trade_counter_candidate >= 0:
                trade_counter = trade_counter_candidate
    return flat, trade_counter


@njit(cache=True)
def oracle_min_hold_dp(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                       min_hold_ns: np.int64, min_move: float) -> tuple[float, int]:
    """DP with min holding time. Each open-position state carries its entry tick-idx."""
    n = ts.shape[0]
    flat = 0.0
    long_pnl  = NEG_INF
    long_entry_idx = -1
    long_entry_px = 0.0
    short_pnl = NEG_INF
    short_entry_idx = -1
    short_entry_px = 0.0
    trade_counter = 0
    for i in range(n):
        b = bid[i]
        a = ask[i]
        efl = NEG_INF
        if long_pnl > NEG_INF and long_entry_idx >= 0:
            if (ts[i] - ts[long_entry_idx]) >= min_hold_ns and (b - long_entry_px) >= min_move:
                efl = long_pnl + b
        efs = NEG_INF
        if short_pnl > NEG_INF and short_entry_idx >= 0:
            if (ts[i] - ts[short_entry_idx]) >= min_hold_ns and (short_entry_px - a) >= min_move:
                efs = short_pnl - a
        new_flat = flat
        if efl > new_flat:
            new_flat = efl
        if efs > new_flat:
            new_flat = efs
        if new_flat > flat:
            flat = new_flat
            trade_counter += 1
        ol = flat - a
        os = flat + b
        if ol > long_pnl:
            long_pnl = ol
            long_entry_idx = i
            long_entry_px = a
        if os > short_pnl:
            short_pnl = os
            short_entry_idx = i
            short_entry_px = b
    return flat, trade_counter


def oracle_single(bid: np.ndarray, ask: np.ndarray) -> float:
    if bid.shape[0] < 2:
        return 0.0
    min_ask_prefix = np.minimum.accumulate(ask)
    best_long = (bid - min_ask_prefix).max()
    max_bid_prefix = np.maximum.accumulate(bid)
    best_short = (max_bid_prefix - ask).max()
    return float(max(best_long, best_short, 0.0))


def oracle_signal_only(bid: np.ndarray, ask: np.ndarray) -> float:
    if bid.shape[0] < 2:
        return 0.0
    long_pnl  = bid[-1] - ask[0]
    short_pnl = bid[0]  - ask[-1]
    return float(max(long_pnl, short_pnl, 0.0))


def load_day(path: Path):
    t = pq.read_table(path, columns=["ts_utc", "bid", "ask"])
    ts = t["ts_utc"].to_numpy().astype("datetime64[ns]").astype(np.int64)
    bid = t["bid"].to_numpy().astype(np.float64)
    ask = t["ask"].to_numpy().astype(np.float64)
    return ts, bid, ask


def process_day(path: Path) -> dict | None:
    date = path.stem
    ts, bid, ask = load_day(path)
    if bid.shape[0] < 2:
        return None
    strict_px, strict_n = oracle_unlimited_dp(bid, ask, 0.0)
    m1_px, m1_n = oracle_unlimited_dp(bid, ask, 1.0 * PIP)
    m3_px, m3_n = oracle_unlimited_dp(bid, ask, 3.0 * PIP)
    h60_px, h60_n   = oracle_min_hold_dp(ts, bid, ask, np.int64(60_000_000_000),  1.0 * PIP)
    h300_px, h300_n = oracle_min_hold_dp(ts, bid, ask, np.int64(300_000_000_000), 1.0 * PIP)
    single_px = oracle_single(bid, ask)
    signal_px = oracle_signal_only(bid, ask)
    return {
        "date": date,
        "ticks": int(bid.shape[0]),
        "spread_pip_mean": float((ask - bid).mean() / PIP),
        "spread_pip_median": float(np.median(ask - bid) / PIP),
        "bid_range_pip": float((bid.max() - bid.min()) / PIP),
        "oracle_strict":          strict_px / PIP,
        "trades_strict":          int(strict_n),
        "oracle_min_move_1p":     m1_px / PIP,
        "trades_min_1p":          int(m1_n),
        "oracle_min_move_3p":     m3_px / PIP,
        "trades_min_3p":          int(m3_n),
        "oracle_min_hold_60s_1p": h60_px / PIP,
        "trades_hold_60s":        int(h60_n),
        "oracle_min_hold_300s_1p": h300_px / PIP,
        "trades_hold_300s":        int(h300_n),
        "oracle_single":          single_px / PIP,
        "oracle_signal_only":     signal_px / PIP,
    }


def main(limit: int | None = None) -> int:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    files = sorted(CACHE_DIR.rglob("*.parquet"))
    if limit:
        files = files[:limit]
    print(f"{len(files)} parquet files", flush=True)
    # Warmup JIT with a small array so compilation time is up-front
    _ = oracle_unlimited_dp(np.array([1.0, 1.0001]), np.array([1.0001, 1.0002]), 0.0)
    _ = oracle_min_hold_dp(np.array([0, 60_000_000_000], dtype=np.int64),
                           np.array([1.0, 1.0001]), np.array([1.0001, 1.0002]),
                           np.int64(60_000_000_000), 1.0 * PIP)
    rows: list[dict] = []
    for i, p in enumerate(files):
        row = process_day(p)
        if row is None:
            continue
        rows.append(row)
        if (i + 1) % 25 == 0 or i == len(files) - 1:
            print(f"  [{i+1}/{len(files)}] {p.name} ticks={row['ticks']:,} "
                  f"strict={row['oracle_strict']:.1f}/{row['trades_strict']} "
                  f"m1p={row['oracle_min_move_1p']:.1f}/{row['trades_min_1p']} "
                  f"h60={row['oracle_min_hold_60s_1p']:.1f}/{row['trades_hold_60s']} "
                  f"single={row['oracle_single']:.1f} "
                  f"signal={row['oracle_signal_only']:.1f}",
                  flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(OUT_PATH, index=False)
    print("\n=== summary (pips/day) ===")
    desc_cols = [c for c in df.columns if c.startswith("oracle_")]
    print(df[desc_cols].describe().round(1).T.to_string())
    print(f"\nwrote {OUT_PATH}")
    # Stratify by year
    df["year"] = df["date"].str.slice(0, 4)
    print("\n=== by year ===")
    print(df.groupby("year")[desc_cols].mean().round(1).T.to_string())
    print("\n=== fraction of days where oracle_min_move_1p >= 100 pips ===")
    for yr, sub in df.groupby("year"):
        frac = (sub["oracle_min_move_1p"] >= 100).mean()
        print(f"  {yr}: {frac:.1%}  (n={len(sub)})")
    return 0


if __name__ == "__main__":
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    sys.exit(main(limit))
