"""Concurrent-exposure execution engine.

Admits EVERY raw signal (no busy_until gate, no admission restriction).
Each admitted signal runs its own management function independently. Multiple
positions may be open at the same time.

Returns executed trades AND per-day concurrency / mark-to-market drawdown
diagnostics.

Not a replacement admission scheme — a straight removal of the single-unit
restriction. No new filters, no new gates, no priorities.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np

PIP = 1e-4


@dataclass
class ExecutedTrade:
    source: str
    trade: object


def run_concurrent_engine(signals: list, ts, bid, ask, deadline_ns: int):
    """Walk signals chronologically; admit each one unconditionally.

    signals: list of (sig_ns, sig_idx, source, side, executor) tuples.
    Returns list of ExecutedTrade.
    """
    out: list[ExecutedTrade] = []
    for (sig_ns, sig_idx, source, side, executor) in sorted(signals, key=lambda s: s[0]):
        tr = executor(ts, bid, ask, sig_idx, side, deadline_ns)
        if tr is None: continue
        out.append(ExecutedTrade(source=source, trade=tr))
    return out


def compute_concurrency_and_mtm(executed: list, ts, bid, ask,
                                  day_start_ns: int, day_end_ns: int,
                                  stride_s: int = 60):
    """Walk the day on a `stride_s`-second grid; at each step compute:
      - concurrent_open: number of trades with entry_ns <= t < exit_ns
      - realized_pnl: sum of closed trades' pips up to t
      - unrealized_pnl: sum over open trades of (price - entry_px) * side (pips)
      - total_equity = realized + unrealized

    Returns:
      max_concurrent    — int
      max_mtm_drawdown  — float (pips of peak-to-trough of total_equity)
      concurrency_timeline — list of (ts_ns, concurrent_count)
      equity_timeline       — list of (ts_ns, total_equity)
    """
    if not executed:
        return 0, 0.0, [], []

    # Prepare arrays for fast lookup
    stride_ns = stride_s * 1_000_000_000
    step_tss = list(range(day_start_ns, day_end_ns + 1, stride_ns))
    # Open position state at each step
    concurrency = []
    equity = []
    max_concurrent = 0
    max_eq = -1e18; max_dd = 0.0

    # Precompute trade summaries
    trades = []
    for ex in executed:
        tr = ex.trade
        # side: look at tr.side string (LONG/SHORT)
        side = 1 if tr.side == "LONG" else -1
        trades.append(dict(entry_ns=int(tr.entry_ns),
                             exit_ns=int(tr.exit_ns),
                             entry_px=float(tr.entry_px),
                             side=side,
                             pips=float(tr.pips)))

    for t_ns in step_tss:
        # Locate current tick index
        i = int(np.searchsorted(ts, t_ns, side="left"))
        if i >= len(ts): i = len(ts) - 1
        px = float(bid[i])
        open_count = 0
        unreal = 0.0; real = 0.0
        for t in trades:
            if t["entry_ns"] <= t_ns < t["exit_ns"]:
                # Open
                open_count += 1
                # Signed PnL in pips using mid-of-bid-ask proxy (bid for simplicity)
                if t["side"] == 1:
                    unreal += (px - t["entry_px"]) / PIP
                else:
                    unreal += (t["entry_px"] - px) / PIP
            elif t["exit_ns"] <= t_ns:
                # Realized
                real += t["pips"]
        max_concurrent = max(max_concurrent, open_count)
        eq = real + unreal
        equity.append((t_ns, eq))
        concurrency.append((t_ns, open_count))
        if eq > max_eq: max_eq = eq
        dd = max_eq - eq
        if dd > max_dd: max_dd = dd
    return max_concurrent, max_dd, concurrency, equity
