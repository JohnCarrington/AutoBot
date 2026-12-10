"""
Tick-level simulator shared by all candidate strategies.

Execution model:
  Longs fill at ASK, exit at BID. Shorts fill at BID, exit at ASK. All PnL
  is NET of the paid spread. No latency, no slippage beyond the spread —
  stops/targets are checked against the live bid/ask stream tick-by-tick.

Strategy interface (pure numba function):
  signal_fn(ts, bid, ask, params) -> array of entries, one per tick, in
    {0: nothing, +1: enter long, -1: enter short}
  Trade manager applies: single-position, FIFO; if new signal while in
  position, ignore (unless strategy opts into reverse-on-signal).

Risk management:
  SL / TP distances in pips. SL = fixed stop; TP = fixed target. Optional
  trail by `trail_pips` applied once a trade is `trail_arm_pips` in profit.

Exit rules:
  - SL hit intrabar via ask (for long: SL triggers when ask <= entry_px - SL;
    for short: SL triggers when bid >= entry_px + SL)
  - TP symmetric
  - end-of-day forced flat at last bid (long) / last ask (short)

All numbers reported in pips. Per-day P&L is aggregated across all trades
that opened AND closed in that day.

Usage:
  from sim import run_strategy, PerDay, Trade
  pd_df, trades_df = run_strategy("donchian", params, start, end)
"""
from __future__ import annotations
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from numba import njit, types
from numba.typed import Dict

CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
PIP = 1e-4


# ----------------------------------------------------------------------
# Strategies — each returns a signal array aligned with the tick stream.
# Signals are evaluated but acted upon only when flat.
# ----------------------------------------------------------------------

@njit(cache=True)
def sig_donchian(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                 lookback_ticks: int, atr_window: int) -> np.ndarray:
    """
    Donchian-style breakout on the tick stream (no bar aggregation needed
    for the signal — "break the high of the last N ticks" is the simplest
    tick-level analogue). To avoid overreacting, require a 2-tick confirm.

    Signal at tick i:
      +1  if bid[i] > max(bid[i-lookback..i-1]) and bid[i-1] > max(bid[i-lookback-1..i-2])
      -1  if symmetric down
    Returns -1/0/+1.
    """
    n = bid.shape[0]
    out = np.zeros(n, dtype=np.int8)
    if n < lookback_ticks + 2:
        return out
    for i in range(lookback_ticks + 1, n):
        hi1 = -1e18
        lo1 =  1e18
        for k in range(i - lookback_ticks, i):
            if bid[k] > hi1: hi1 = bid[k]
            if bid[k] < lo1: lo1 = bid[k]
        hi2 = -1e18
        lo2 =  1e18
        for k in range(i - lookback_ticks - 1, i - 1):
            if bid[k] > hi2: hi2 = bid[k]
            if bid[k] < lo2: lo2 = bid[k]
        if bid[i] > hi1 and bid[i-1] > hi2:
            out[i] = 1
        elif bid[i] < lo1 and bid[i-1] < lo2:
            out[i] = -1
    return out


@njit(cache=True)
def sig_regression_to_mean(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                           window_ticks: int, deviation_pips: float) -> np.ndarray:
    """
    Regression-to-session-mid: at each tick compute the rolling mean of mid
    over the last `window_ticks`. If |bid - mean| > deviation_pips, signal
    REVERSION: price too high → short; price too low → long.
    """
    n = bid.shape[0]
    out = np.zeros(n, dtype=np.int8)
    if n < window_ticks + 2:
        return out
    dev = deviation_pips * PIP
    # Rolling sum of mid over window
    mid = (bid + ask) * 0.5
    rsum = 0.0
    for k in range(window_ticks):
        rsum += mid[k]
    for i in range(window_ticks, n):
        rsum += mid[i-1]
        rsum -= mid[i-window_ticks-1] if i >= window_ticks + 1 else 0.0
        mean = rsum / window_ticks
        d = bid[i] - mean
        if d > dev:
            out[i] = -1  # too high → short
        elif d < -dev:
            out[i] = +1  # too low → long
    return out


@njit(cache=True)
def sig_opening_range_fade(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                           open_hour: int, range_minutes: int,
                           reentry_buffer_pips: float) -> np.ndarray:
    """
    After each day's `open_hour` (UTC), build a 30-min opening range
    [range_lo, range_hi] from ts in [open, open+range_minutes]. After the
    range closes, watch for a FALSE BREAKOUT:
      - price trades above range_hi then falls back below (range_hi - buffer)
        → SHORT signal at that moment
      - price trades below range_lo then rallies back above (range_lo + buffer)
        → LONG signal at that moment
    Each day only the FIRST false breakout fires a signal.
    """
    n = bid.shape[0]
    out = np.zeros(n, dtype=np.int8)
    if n < 10:
        return out
    buf = reentry_buffer_pips * PIP
    # The signal is per day; find day boundaries by UTC date
    day_ns = 24 * 3_600 * 1_000_000_000
    day0 = ts[0] // day_ns * day_ns
    # iterate state machine per day
    i = 0
    while i < n:
        # find day's first tick
        this_day = ts[i] // day_ns * day_ns
        open_ns = this_day + open_hour * 3_600 * 1_000_000_000
        range_end_ns = open_ns + range_minutes * 60 * 1_000_000_000
        next_day_ns = this_day + day_ns
        # scan to open_ns
        while i < n and ts[i] < open_ns:
            i += 1
        range_lo =  1e18
        range_hi = -1e18
        while i < n and ts[i] < range_end_ns:
            if bid[i] > range_hi: range_hi = bid[i]
            if bid[i] < range_lo: range_lo = bid[i]
            i += 1
        # Watch for false breakout
        above_triggered = False
        below_triggered = False
        fired = False
        while i < n and ts[i] < next_day_ns and not fired:
            b = bid[i]
            if not above_triggered and b > range_hi:
                above_triggered = True
            if not below_triggered and b < range_lo:
                below_triggered = True
            if above_triggered and b < (range_hi - buf):
                out[i] = -1
                fired = True
            elif below_triggered and b > (range_lo + buf):
                out[i] = +1
                fired = True
            i += 1
        # Skip to next day if not already there
        while i < n and ts[i] < next_day_ns:
            i += 1
    return out


# ----------------------------------------------------------------------
# Execution core
# ----------------------------------------------------------------------

@njit(cache=True)
def run_trades(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
               signals: np.ndarray, sl_pips: float, tp_pips: float,
               eod_flatten: bool) -> tuple[np.ndarray, int]:
    """
    Walk the tick stream. On a non-zero signal while flat, open position.
    Then on every following tick, check SL/TP against bid/ask.

    Returns:
      trade_rows: array shape (n_trades, 8) with columns
        [entry_ns, exit_ns, side(+1/-1), entry_px, exit_px, pnl_pip, duration_ns, exit_reason(0=tp,1=sl,2=eod)]
      n_trades
    """
    n = bid.shape[0]
    max_trades = n  # upper bound
    rows = np.zeros((max_trades, 8), dtype=np.float64)
    k = 0
    pos = 0  # 0 flat, +1 long, -1 short
    entry_px = 0.0
    entry_ns = 0
    sl_abs = sl_pips * PIP
    tp_abs = tp_pips * PIP
    day_ns = 24 * 3_600 * 1_000_000_000
    for i in range(n):
        # EOD flatten if enabled
        if pos != 0 and eod_flatten:
            # If tick i is on a new day vs entry, close at the last tick of the prior day instead.
            if (ts[i] // day_ns) != (entry_ns // day_ns):
                # Close at this tick (first of new day) — spread-aware
                if pos == +1:
                    exit_px = bid[i]
                    pnl = (exit_px - entry_px) / PIP
                else:
                    exit_px = ask[i]
                    pnl = (entry_px - exit_px) / PIP
                rows[k, 0] = entry_ns
                rows[k, 1] = ts[i]
                rows[k, 2] = pos
                rows[k, 3] = entry_px
                rows[k, 4] = exit_px
                rows[k, 5] = pnl
                rows[k, 6] = ts[i] - entry_ns
                rows[k, 7] = 2.0  # eod
                k += 1
                pos = 0
        if pos == 0:
            s = signals[i]
            if s == +1:
                pos = +1
                entry_px = ask[i]
                entry_ns = ts[i]
            elif s == -1:
                pos = -1
                entry_px = bid[i]
                entry_ns = ts[i]
        else:
            if pos == +1:
                # Check SL (ask drop triggers exit at bid)
                if bid[i] <= entry_px - sl_abs:
                    exit_px = bid[i]
                    pnl = (exit_px - entry_px) / PIP
                    rows[k, 0] = entry_ns; rows[k, 1] = ts[i]
                    rows[k, 2] = +1; rows[k, 3] = entry_px; rows[k, 4] = exit_px
                    rows[k, 5] = pnl; rows[k, 6] = ts[i] - entry_ns
                    rows[k, 7] = 1.0  # sl
                    k += 1
                    pos = 0
                elif bid[i] >= entry_px + tp_abs:
                    exit_px = bid[i]
                    pnl = (exit_px - entry_px) / PIP
                    rows[k, 0] = entry_ns; rows[k, 1] = ts[i]
                    rows[k, 2] = +1; rows[k, 3] = entry_px; rows[k, 4] = exit_px
                    rows[k, 5] = pnl; rows[k, 6] = ts[i] - entry_ns
                    rows[k, 7] = 0.0  # tp
                    k += 1
                    pos = 0
            else:  # pos == -1
                if ask[i] >= entry_px + sl_abs:
                    exit_px = ask[i]
                    pnl = (entry_px - exit_px) / PIP
                    rows[k, 0] = entry_ns; rows[k, 1] = ts[i]
                    rows[k, 2] = -1; rows[k, 3] = entry_px; rows[k, 4] = exit_px
                    rows[k, 5] = pnl; rows[k, 6] = ts[i] - entry_ns
                    rows[k, 7] = 1.0
                    k += 1
                    pos = 0
                elif ask[i] <= entry_px - tp_abs:
                    exit_px = ask[i]
                    pnl = (entry_px - exit_px) / PIP
                    rows[k, 0] = entry_ns; rows[k, 1] = ts[i]
                    rows[k, 2] = -1; rows[k, 3] = entry_px; rows[k, 4] = exit_px
                    rows[k, 5] = pnl; rows[k, 6] = ts[i] - entry_ns
                    rows[k, 7] = 0.0
                    k += 1
                    pos = 0
    # Close any open position at the end
    if pos != 0:
        if pos == +1:
            exit_px = bid[-1]; pnl = (exit_px - entry_px) / PIP
        else:
            exit_px = ask[-1]; pnl = (entry_px - exit_px) / PIP
        rows[k, 0] = entry_ns; rows[k, 1] = ts[-1]
        rows[k, 2] = pos; rows[k, 3] = entry_px; rows[k, 4] = exit_px
        rows[k, 5] = pnl; rows[k, 6] = ts[-1] - entry_ns
        rows[k, 7] = 2.0
        k += 1
    return rows[:k].copy(), k


# ----------------------------------------------------------------------
# Public API — day-by-day runner
# ----------------------------------------------------------------------

def load_day_arrays(path: Path):
    t = pq.read_table(path, columns=["ts_utc", "bid", "ask"])
    ts = t["ts_utc"].to_numpy().astype("datetime64[ns]").astype(np.int64)
    bid = t["bid"].to_numpy().astype(np.float64)
    ask = t["ask"].to_numpy().astype(np.float64)
    return ts, bid, ask


def iter_cache(start_date: str | None = None, end_date: str | None = None):
    for p in sorted(CACHE_DIR.rglob("*.parquet")):
        if start_date and p.stem < start_date:
            continue
        if end_date and p.stem > end_date:
            continue
        yield p


def run_strategy(strategy_name: str, params: dict,
                 start: str | None = None, end: str | None = None,
                 verbose_every: int = 50):
    """Run a named strategy over a date range. Returns (per_day_df, trades_df)."""
    rows = []
    all_trades = []
    paths = list(iter_cache(start, end))
    print(f"[{strategy_name}] running {len(paths)} days with {params}", flush=True)
    for i, p in enumerate(paths):
        ts, bid, ask = load_day_arrays(p)
        if bid.shape[0] < 50:
            continue
        signals = _build_signals(strategy_name, ts, bid, ask, params)
        trades, n = run_trades(ts, bid, ask, signals,
                               float(params.get("sl_pips", 10.0)),
                               float(params.get("tp_pips", 20.0)),
                               True)
        day_pnl = float(trades[:, 5].sum()) if n else 0.0
        rows.append({"date": p.stem, "trades": int(n), "pnl_pip": day_pnl,
                     "wins": int((trades[:, 5] > 0).sum()) if n else 0,
                     "losses": int((trades[:, 5] < 0).sum()) if n else 0})
        if n:
            for r in trades:
                all_trades.append({
                    "date": p.stem,
                    "entry_ns": int(r[0]),
                    "exit_ns": int(r[1]),
                    "side": int(r[2]),
                    "entry_px": float(r[3]),
                    "exit_px": float(r[4]),
                    "pnl_pip": float(r[5]),
                    "duration_s": int(r[6]) / 1e9,
                    "exit_reason": int(r[7]),
                })
        if (i + 1) % verbose_every == 0:
            print(f"  [{i+1}/{len(paths)}] cum_pnl={sum(x['pnl_pip'] for x in rows):.1f}", flush=True)
    return pd.DataFrame(rows), pd.DataFrame(all_trades)


def _build_signals(name: str, ts, bid, ask, params):
    if name == "donchian":
        return sig_donchian(ts, bid, ask,
                            int(params.get("lookback_ticks", 2000)),
                            int(params.get("atr_window", 100)))
    if name == "regression":
        return sig_regression_to_mean(ts, bid, ask,
                                      int(params.get("window_ticks", 3000)),
                                      float(params.get("deviation_pips", 20.0)))
    if name == "orfade":
        return sig_opening_range_fade(ts, bid, ask,
                                      int(params.get("open_hour", 8)),
                                      int(params.get("range_minutes", 30)),
                                      float(params.get("reentry_buffer_pips", 5.0)))
    raise ValueError(name)


def summarize(name: str, per_day: pd.DataFrame, split: str) -> dict:
    """Headline summary row — pips/day + hit rate + distribution."""
    pips = per_day["pnl_pip"].values
    trades = per_day["trades"].values
    n = len(per_day)
    if n == 0:
        return {"strategy": name, "split": split, "days": 0, "mean_pips": 0, "median_pips": 0,
                "winning_days": 0, "losing_days": 0, "total_pips": 0,
                "mean_trades": 0, "days_ge_100p": 0}
    return {
        "strategy": name, "split": split, "days": n,
        "mean_pips": float(np.mean(pips)),
        "median_pips": float(np.median(pips)),
        "std_pips": float(np.std(pips)),
        "winning_days": int((pips > 0).sum()),
        "losing_days": int((pips < 0).sum()),
        "total_pips": float(np.sum(pips)),
        "mean_trades": float(np.mean(trades)),
        "days_ge_100p": int((pips >= 100).sum()),
        "frac_ge_100p": float((pips >= 100).mean()),
    }


if __name__ == "__main__":
    # Quick smoke test on the first 10 days with donchian defaults
    pd_df, trades_df = run_strategy("donchian",
        {"lookback_ticks": 2000, "sl_pips": 10, "tp_pips": 20},
        start="2024-01-01", end="2024-01-20", verbose_every=5)
    print(pd_df.describe())
