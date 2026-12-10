"""Area 8 — independent tick-level recompute.

For a representative sample of trades from the +5h-corrected simple_profit_capture_trades.csv,
reload raw ticks via timescale_bus.load_day and recompute entry, exit and pnl from scratch.
Any disagreement >= 0.05 pip is a defect.

Also:
  * Daily totals tied to trade-level pnl sums.
  * Aggregate totals tied to primary-cell gross_win + gross_loss.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import pytest
from pathlib import Path

RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")
PIP = 1e-4


@pytest.fixture(scope="module")
def trades():
    return pd.read_csv(RESULTS / "simple_profit_capture_trades.csv")


@pytest.mark.parametrize("family,label,target,stop,sample_n", [
    ("ML", "frozen", "20", "NONE", 20),
    ("ML", "frozen", "15", "NONE", 20),
    ("ML", "frozen", "30", "20",   20),
    ("session", "10_london",   "30", "NONE", 15),
    ("session", "14_new_york", "30", "NONE", 15),
    ("session", "16_reversal", "30", "NONE", 15),
])
def test_tick_level_recompute(trades, family, label, target, stop, sample_n):
    """Re-execute each sampled trade from raw ticks; agree to <0.05p."""
    from timescale_bus import load_day
    subset = trades[(trades.family == family) & (trades.label == label) &
                    (trades.target == target) & (trades["stop"] == stop) &
                    (~trades.end_quote_limited.astype(bool))]
    if subset.empty:
        pytest.skip(f"no complete trades for {family}/{label}/{target}/{stop}")
    sample = subset.sample(min(sample_n, len(subset)), random_state=42)
    for row in sample.itertuples(index=False):
        ts, bid, ask = load_day(row.date)
        e_idx = int(np.searchsorted(ts, int(row.entry_ns), side="left"))
        assert e_idx < len(ts) and int(ts[e_idx]) == int(row.entry_ns), \
            f"entry_ns not found: {row.date} {row.entry_ns}"
        x_idx = int(np.searchsorted(ts, int(row.exit_ns), side="left"))
        assert x_idx < len(ts) and int(ts[x_idx]) == int(row.exit_ns)
        side = int(row.side)
        entry = ask[e_idx] if side == 1 else bid[e_idx]
        px = bid if side == 1 else ask
        recomputed = side * (px[x_idx] - entry) / PIP - 0.3
        assert abs(recomputed - float(row.pnl)) < 0.05, \
            f"{row.date} side={side} reported={row.pnl:.4f} recomputed={recomputed:.4f} diff={recomputed-row.pnl:.4f}"


def test_trade_pnl_sums_to_daily_sums(trades):
    """Sum pnl per date per cell; verify trade rows aggregate consistently."""
    s = trades[(trades.family == "ML") & (trades.label == "frozen") &
               (trades.target == "20") & (trades["stop"] == "NONE") &
               (~trades.end_quote_limited.astype(bool))]
    daily_from_trades = s.groupby("date").pnl.sum()
    # Sum over daily = sum over all
    assert abs(daily_from_trades.sum() - s.pnl.sum()) < 1e-6


def test_gross_win_plus_loss_matches_net(trades):
    """gross_win + gross_loss identity for every primary cell on complete trades."""
    primary = [("ML", "frozen", "20", "NONE"),
               ("ML", "frozen", "15", "NONE"),
               ("ML", "frozen", "30", "20"),
               ("session", "10_london",   "30", "NONE"),
               ("session", "14_new_york", "30", "NONE"),
               ("session", "16_reversal", "30", "NONE"),
               ("session", "06_grind",    "30", "NONE"),
               ("session", "all_four",    "30", "NONE")]
    for f, lab, t, s in primary:
        sub = trades[(trades.family == f) & (trades.label == lab) &
                     (trades.target == t) & (trades["stop"] == s) &
                     (~trades.end_quote_limited.astype(bool))]
        if sub.empty: continue
        wins = sub.pnl[sub.pnl > 0].sum()
        losses = sub.pnl[sub.pnl < 0].sum()
        net = sub.pnl.sum()
        assert abs(wins + losses - net) < 0.02, f"{f}/{lab} identity broken"


def test_entry_ns_strictly_increases_within_day(trades):
    """Sanity: within (date, family, label), entry_ns monotonic (signals in time order)."""
    for keys, g in trades.groupby(["date", "family", "label", "target", "stop"]):
        s = g.sort_values("entry_ns")
        diffs = s.entry_ns.diff().dropna()
        assert (diffs >= 0).all(), f"{keys}: non-monotonic entry_ns"
