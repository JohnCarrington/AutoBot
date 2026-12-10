"""Select 5 representative GBP/USD days from the eligible 194-day universe.

Criteria for "representative":
  - High available-range day (>=90th percentile): the "big opportunity".
  - Median available-range day (around 50th percentile): the "typical" session.
  - Low available-range day (<=20th percentile): the "chop" session.
  - News/surprise day: look for the biggest intraday reversal (max |close - min_during_day|).
  - Friday / week-close day: a previously-excluded Friday now eligible after the
    TZ correction, to verify the remediation on the previously-broken slice.

Available range = (max(bid) - min(bid))/PIP across the full ML-tradeable window
(07:00 UTC to the 20:00 UK local deadline).

Produces results/picked_days.csv with per-day metrics and selection rationale.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
REM = ROOT / "framework_remediation"
sys.path.insert(0, str(REM / "scripts"))

from eligibility import compute_eligibility  # noqa: E402

CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
RESULTS = HERE.parent / "results"
PIP = 1e-4


def _load_day(date: str) -> pd.DataFrame:
    year = date[:4]
    t = pq.read_table(CACHE_DIR / year / f"{date}.parquet",
                      columns=["ts_utc", "bid", "ask"])
    return t.to_pandas()


def _day_metrics(date: str, df: pd.DataFrame) -> dict:
    """Range + session-grouped stats over the typical trading window."""
    # Analyse 06:00 to 20:00 UK local (which spans UTC per DST).
    utc_window_start = pd.Timestamp(f"{date} 06:00", tz="Europe/London").tz_convert("UTC").tz_localize(None)
    utc_window_end   = pd.Timestamp(f"{date} 20:00", tz="Europe/London").tz_convert("UTC").tz_localize(None)
    m = (df.ts_utc >= utc_window_start) & (df.ts_utc <= utc_window_end)
    w = df[m]
    if w.empty:
        return {"date": date, "ticks": len(df), "range_pip": 0}
    bid_min = float(w.bid.min()); bid_max = float(w.bid.max())
    rng = (bid_max - bid_min) / PIP
    # directional net: last - first
    net = (float(w.bid.iloc[-1]) - float(w.bid.iloc[0])) / PIP
    # Max reversal: max_reversal = max(peak - trough_after_peak, trough - peak_after_trough)
    cummax = w.bid.cummax()
    cummin = w.bid.cummin()
    dd = (cummax - w.bid).max() / PIP           # worst drawdown from running high
    ddu = (w.bid - cummin).max() / PIP          # biggest surge from running low
    # Weekday
    wd = pd.Timestamp(date).day_name()
    return dict(date=date, weekday=wd, ticks=int(len(df)),
                range_pip=round(rng, 1), net_pip=round(net, 1),
                max_dd_pip=round(dd, 1), max_surge_pip=round(ddu, 1))


def main():
    elig = compute_eligibility("2025-07-01", "2026-03-31")
    tradeable = elig.loc[elig.any_checkpoint, "date"].astype(str).tolist()
    print(f"Eligible days: {len(tradeable)}")

    rows = []
    for di, d in enumerate(tradeable):
        try:
            df = _load_day(d)
        except Exception:
            continue
        rows.append(_day_metrics(d, df))
        if (di + 1) % 50 == 0:
            print(f"  [{di+1}/{len(tradeable)}] {d}", flush=True)
    m = pd.DataFrame(rows)
    m.to_csv(RESULTS / "day_metrics.csv", index=False)
    print(f"\nRange percentiles (pip): p10={m.range_pip.quantile(0.1):.1f} "
          f"p50={m.range_pip.quantile(0.5):.1f}  p90={m.range_pip.quantile(0.9):.1f}  "
          f"max={m.range_pip.max():.1f}")

    # Selection criteria
    # 1. High range (>=p90 but <= p99): "big opportunity"
    p90 = m.range_pip.quantile(0.9); p99 = m.range_pip.quantile(0.99)
    high_cands = m[(m.range_pip >= p90) & (m.range_pip <= p99)].sort_values("range_pip", ascending=False)

    # 2. Typical (within 10% of p50)
    p50 = m.range_pip.quantile(0.5)
    typ_cands = m[(m.range_pip >= p50 * 0.9) & (m.range_pip <= p50 * 1.1)]

    # 3. Chop (lowest-range non-fragment)
    p20 = m.range_pip.quantile(0.2)
    chop_cands = m[m.range_pip <= p20].sort_values("range_pip")

    # 4. News/reversal: biggest max_dd or max_surge relative to range
    m_rel = m.copy()
    m_rel["rel_rev"] = m_rel[["max_dd_pip", "max_surge_pip"]].max(axis=1) / m_rel.range_pip.clip(lower=1)
    m_rel["drct"] = m_rel.net_pip.abs() / m_rel.range_pip.clip(lower=1)
    news_cands = m_rel[(m_rel.range_pip >= p50) & (m_rel.rel_rev >= 0.7) &
                       (m_rel.drct <= 0.3)].sort_values("rel_rev", ascending=False)

    # 5. Previously-excluded Friday now eligible after TZ correction
    promoted_fri = ["2026-01-02", "2026-01-09", "2026-01-23", "2026-01-30",
                    "2026-02-06", "2026-02-13", "2026-02-20", "2026-02-27", "2026-03-06"]
    fri_cands = m[m.date.isin(promoted_fri)].sort_values("range_pip", ascending=False)

    picks: list[dict] = []
    def pick(cat, cands, limit_date=None, exclude_dates: set | None = None):
        exclude_dates = exclude_dates or set()
        for row in cands.itertuples(index=False):
            if row.date in exclude_dates: continue
            if limit_date and not limit_date(row.date): continue
            picks.append({"category": cat, **row._asdict()})
            return row.date

    chosen = set()
    chosen.add(pick("high_range_big_opportunity", high_cands, exclude_dates=chosen))
    chosen.add(pick("typical_median_range",       typ_cands,  exclude_dates=chosen))
    chosen.add(pick("low_range_chop",             chop_cands, exclude_dates=chosen))
    chosen.add(pick("reversal_news_day",          news_cands, exclude_dates=chosen))
    chosen.add(pick("promoted_friday_post_tz",    fri_cands,  exclude_dates=chosen))
    picked_df = pd.DataFrame(picks)
    picked_df.to_csv(RESULTS / "picked_days.csv", index=False)

    print("\nSelected 5 days:")
    print(picked_df[["category", "date", "weekday", "ticks", "range_pip",
                     "net_pip", "max_dd_pip", "max_surge_pip"]].to_string(index=False))


if __name__ == "__main__":
    main()
