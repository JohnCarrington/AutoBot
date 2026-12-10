"""Remediated summariser (areas 1, 5, 7).

Differences from v2/simple_profit_capture.py:summarize():

  (a) end_quote_limited=True trades are NOT silently excluded. They are included in
      totals and additionally reported under incomplete_trades / incomplete_net.
  (b) one_position mode does NOT reset occupancy at each UTC date boundary.
      A trade opened on day N and closed on day N+1 blocks new fills until its exit.
  (c) The denominator for per-day averages is the eligible-day count for that FAMILY:
        - ML:       ML_tradeable days with ML activity possible (not just days
                    that happened to produce signals; silent days ARE counted).
        - session:  per-checkpoint eligible-day count.
      Days outside the family's eligible set never enter the denominator.
  (d) Per-cell breakdown shows:
        trades_total, trades_incomplete (end_quote_limited), trades_complete.
        gross_win, gross_loss (both include complete + incomplete).
        incomplete_net (pips attributed to end_quote_limited trades).
  (e) days_ge_100 and win_rate reflect the WHOLE evaluated universe, not the
      subset that happened to fire.

No strategy parameter changes. No optimisation.

Public API:
  remediated_summary(trades_df, eligibility_df, configs) -> pd.DataFrame
"""
from __future__ import annotations
from typing import Iterable
import pandas as pd
import numpy as np

SESSION_LABELS = ("06_grind", "10_london", "14_new_york", "16_reversal")


def _eligible_dates(elig: pd.DataFrame, family: str, label: str) -> list[str]:
    if family == "ML":
        return elig.loc[elig["ML_tradeable"], "date"].astype(str).tolist()
    if family == "session":
        if label == "all_four":
            return elig.loc[elig["any_session"], "date"].astype(str).tolist()
        if label in SESSION_LABELS:
            return elig.loc[elig[label], "date"].astype(str).tolist()
    raise ValueError(f"Unknown family/label: {family}/{label}")


def _per_family_slice(trades: pd.DataFrame, family: str, label: str,
                      target: str, stop: str) -> pd.DataFrame:
    return trades[(trades.family == family) & (trades.label == label) &
                  (trades.target == target) & (trades["stop"] == stop)].copy()


def _one_position_filter(slice_: pd.DataFrame) -> pd.DataFrame:
    """Global (no per-date reset). Admit each trade only if its entry_ns >= prior exit_ns."""
    chosen = []
    until = -1
    for row in slice_.sort_values("signal_ns").itertuples(index=False):
        if row.signal_ns < until:
            continue
        chosen.append(row); until = row.exit_ns
    return pd.DataFrame(chosen, columns=slice_.columns)


def _annual_bucket(d: str) -> str: return d[:4]
def _monthly_bucket(d: str) -> str: return d[:7]


def _agg(df: pd.DataFrame, denom_dates: list[str], bucket_fn=None) -> pd.DataFrame:
    """Aggregate a (filtered) slice. If bucket_fn is None, produce one row for the
    whole universe; otherwise one row per bucket.
    denom_dates is the eligible-day set for the family/label.
    """
    date_set = set(denom_dates)
    if df.empty and bucket_fn is None:
        return pd.DataFrame([{
            "days_in_denom": len(denom_dates), "trades": 0, "trades_incomplete": 0,
            "trades_complete": 0, "wins": 0, "losses": 0,
            "gross_win": 0.0, "gross_loss": 0.0, "net": 0.0, "incomplete_net": 0.0, "verified_net": 0.0, "outcome_complete": True,
            "net_per_day": 0.0 if denom_dates else None, "median_day_pnl": 0.0,
            "win_rate": None, "profit_factor": None, "days_ge_100": 0,
            "worst_day": 0.0, "best_day": 0.0,
        }])
    # Only count trades whose date is in the eligible set.
    df = df[df.date.isin(date_set)]
    if bucket_fn is None:
        buckets: Iterable[tuple[str, pd.DataFrame, list[str]]] = [("all", df, denom_dates)]
    else:
        df = df.copy()
        df["bucket"] = df.date.map(bucket_fn)
        bucket_names = sorted({bucket_fn(d) for d in denom_dates})
        buckets = []
        for bn in bucket_names:
            bg = df[df.bucket == bn]
            bd = [d for d in denom_dates if bucket_fn(d) == bn]
            buckets.append((bn, bg, bd))

    rows: list[dict] = []
    for bname, bg, bd in buckets:
        # daily sums over the eligible-day set only, fill missing with 0 (OK: days that are
        # eligible but silent contribute 0 — those are genuine 0-pip outcomes; days not
        # eligible are not in `bd` at all).
        daily = bg.groupby("date").pnl.sum().reindex(bd, fill_value=0.0)
        wins = bg.pnl[bg.pnl > 0]
        losses = bg.pnl[bg.pnl < 0]
        incomplete = bg[bg.end_quote_limited]
        complete = bg[~bg.end_quote_limited]
        n_denom = len(bd)
        rows.append({
            "bucket": bname,
            "days_in_denom": n_denom,
            "trades": len(bg),
            "trades_complete": len(complete),
            "trades_incomplete": len(incomplete),
            "wins": len(wins), "losses": len(losses),
            "gross_win":    round(float(wins.sum()),    2),
            "gross_loss":   round(float(losses.sum()),  2),
            "net":          round(float(bg.pnl.sum()),  2),
            "incomplete_net": round(float(incomplete.pnl.sum()), 2),
            "verified_net": round(float(complete.pnl.sum()), 2),
            "outcome_complete": len(incomplete) == 0,
            "net_per_day":  round(float(bg.pnl.sum()) / n_denom, 3) if n_denom and incomplete.empty else None,
            "median_day_pnl": round(float(daily.median()), 3) if len(daily) else 0,
            "win_rate":     round(len(wins) / len(bg), 4) if len(bg) else None,
            "profit_factor": round(float(wins.sum() / -losses.sum()), 3) if len(losses) else None,
            "days_ge_100":  int((daily >= 100).sum()),
            "worst_day":    round(float(daily.min()), 2) if len(daily) else 0,
            "best_day":     round(float(daily.max()), 2) if len(daily) else 0,
        })
    return pd.DataFrame(rows)


def remediated_summary(trades: pd.DataFrame, elig: pd.DataFrame,
                       configs: list[tuple[str, str, str, str]],
                       modes=("independent", "one_position"),
                       buckets=("all", "annual", "monthly")) -> pd.DataFrame:
    """One row per (config, mode, bucket). `bucket='all'` is the universe total."""
    # Ensure types
    trades = trades.copy()
    trades["signal_ns"] = trades["signal_ns"].astype(np.int64)
    trades["entry_ns"] = trades["entry_ns"].astype(np.int64)
    trades["exit_ns"] = trades["exit_ns"].astype(np.int64)
    trades["end_quote_limited"] = trades["end_quote_limited"].astype(bool)
    out_rows: list[dict] = []
    for family, label, target, stop in configs:
        denom_dates = _eligible_dates(elig, family, label)
        base = _per_family_slice(trades, family, label, target, stop)
        base = base[base.date.isin(denom_dates)]
        for mode in modes:
            m = _one_position_filter(base) if mode == "one_position" else base
            for bucket in buckets:
                if bucket == "all":    bf = None
                elif bucket == "annual":  bf = _annual_bucket
                elif bucket == "monthly": bf = _monthly_bucket
                else: raise ValueError(bucket)
                agg = _agg(m, denom_dates, bf)
                for row in agg.itertuples(index=False):
                    out_rows.append({"family": family, "label": label, "target": target, "stop": stop,
                                     "mode": mode, "bucket_scheme": bucket, **row._asdict()})
    return pd.DataFrame(out_rows)
