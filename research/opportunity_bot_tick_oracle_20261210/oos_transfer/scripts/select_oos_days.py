"""Deterministic OOS day selection — run BEFORE examining strategy performance.

Selection rule (documented in advance, no look-ahead to L3 performance):
  1. Universe: the 194-day eligible set from framework_remediation's coverage-based
     eligibility (window 2025-07-01..2026-03-31), identical to the in-sample work.
  2. Exclude the 5 in-sample dates: 2025-07-01, 2025-07-07, 2025-08-15, 2025-09-02,
     2026-01-23.
  3. Rank the remaining 189 days by *available price range* (06:00-20:00 UK local
     bid max minus min, computed from the +5h-corrected cache).
  4. Pick 5 days at symmetric range-rank positions (p95, p75, p50, p25, p05) from
     the sorted list. This mirrors the shape of the original 5-day sample
     (big-opportunity, high, median, low, chop) with no look-ahead to L3's edge.
  5. Resolve ties deterministically by lexicographic date ordering (earlier date wins).

Writes:
  results/oos_days.csv with the selection rule, the 5 chosen dates and per-day metrics.

If you don't trust that selection was blind, every input to this script is
observable before running L3: eligibility CSV + raw tick cache for the window.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "strategy_research" / "scripts"))
sys.path.insert(0, str(ROOT / "framework_remediation" / "scripts"))
sys.path.insert(0, str(ROOT / "five_day_research" / "scripts"))

from common import load_day, uk_window, PIP

RESULTS = HERE.parent / "results"
IN_SAMPLE = {"2025-07-01", "2025-07-07", "2025-08-15", "2025-09-02", "2026-01-23"}
# Use the already-computed eligibility (frozen before this work)
ELIG_CSV = (ROOT / "framework_remediation" / "results"
            / "eligibility_2025_07_01_2026_03_31.csv")
# Also reuse day_metrics computed by five_day_research/pick_days.py so we don't
# recompute and risk any selection sensitivity.
METRICS_CSV = (ROOT / "five_day_research" / "results" / "day_metrics.csv")


def main():
    elig = pd.read_csv(ELIG_CSV)
    eligible = set(elig.loc[elig["any_checkpoint"], "date"].astype(str))
    metrics = pd.read_csv(METRICS_CSV)
    pool = metrics[metrics["date"].isin(eligible) & ~metrics["date"].isin(IN_SAMPLE)].copy()
    pool = pool.sort_values(["range_pip", "date"], ascending=[False, True]).reset_index(drop=True)
    N = len(pool)
    assert N == len(eligible) - len(IN_SAMPLE), \
        f"pool size {N} != eligible {len(eligible)} - in_sample {len(IN_SAMPLE)}"
    # Target rank positions (0 = highest range). p95 => floor(0.05*N), p05 => N - floor(0.05*N) - 1, etc.
    picks_rank = {
        "p95_high": int(round(0.05 * (N - 1))),
        "p75":      int(round(0.25 * (N - 1))),
        "p50":      int(round(0.50 * (N - 1))),
        "p25":      int(round(0.75 * (N - 1))),
        "p05_chop": int(round(0.95 * (N - 1))),
    }
    chosen = []
    for label, r in picks_rank.items():
        row = pool.iloc[r]
        chosen.append({"category": label, **row.to_dict()})
    df = pd.DataFrame(chosen)
    out = RESULTS / "oos_days.csv"
    df.to_csv(out, index=False)
    print(f"Pool size: {N} (eligible {len(eligible)} minus {len(IN_SAMPLE)} in-sample)")
    print("Selection rule: range-rank p95 / p75 / p50 / p25 / p05 of pool.")
    print(df[["category", "date", "weekday", "ticks", "range_pip", "net_pip",
               "max_dd_pip", "max_surge_pip"]].to_string(index=False))
    print(f"\nWrote {out}")


if __name__ == "__main__":
    main()
