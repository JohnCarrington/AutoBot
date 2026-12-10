"""Daily-table formatter shared by iters H-L.

Produces per-system dict: trades, winning_pips, losing_pips, net, max_drawdown.
max_drawdown is computed on the cumulative-pnl curve of the trades (in order of
entry_ns), as the largest peak-to-trough decline. Explicit overlapping-exposure
tracking: `overlap_sec` = cumulative seconds of overlap between any two trades
within the same day.
"""
from __future__ import annotations
import pandas as pd
from common import Trade


def per_day_stats(trades: list[Trade]) -> dict:
    if not trades:
        return dict(trades=0, winning_pips=0.0, losing_pips=0.0, net=0.0,
                     max_drawdown=0.0, wins=0, losses=0, overlap_sec=0)
    tr = sorted(trades, key=lambda t: t.entry_ns)
    cum = 0.0; peak = 0.0; dd = 0.0
    for t in tr:
        cum += t.pips
        peak = max(peak, cum)
        dd = max(dd, peak - cum)
    wins = [t for t in tr if t.pips > 0]
    losses = [t for t in tr if t.pips < 0]
    # overlap
    overlap_sec = 0
    for i, a in enumerate(tr):
        for b in tr[i + 1:]:
            if b.entry_ns > a.exit_ns: break
            ov = (min(a.exit_ns, b.exit_ns) - b.entry_ns) / 1e9
            if ov > 0: overlap_sec += int(ov)
    return dict(trades=len(tr), wins=len(wins), losses=len(losses),
                 winning_pips=round(sum(t.pips for t in wins), 2),
                 losing_pips=round(sum(t.pips for t in losses), 2),
                 net=round(sum(t.pips for t in tr), 2),
                 max_drawdown=round(dd, 2),
                 overlap_sec=overlap_sec)


def format_system_table(day_rows: list[dict], system_name: str) -> pd.DataFrame:
    """day_rows: list of {date, ...stats}. system_name: label column."""
    df = pd.DataFrame(day_rows)
    df.insert(0, "system", system_name)
    # append TOTAL
    total = {
        "system": system_name, "date": "TOTAL",
        "trades": df["trades"].sum(), "wins": df["wins"].sum(), "losses": df["losses"].sum(),
        "winning_pips": round(df["winning_pips"].sum(), 2),
        "losing_pips": round(df["losing_pips"].sum(), 2),
        "net": round(df["net"].sum(), 2),
        "max_drawdown": round(df["max_drawdown"].max(), 2),
        "overlap_sec": df["overlap_sec"].sum() if "overlap_sec" in df.columns else 0,
    }
    return pd.concat([df, pd.DataFrame([total])], ignore_index=True)
