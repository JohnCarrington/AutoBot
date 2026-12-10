"""
Runs the three candidate strategies on DEV (2024), VAL (2025), TEST
(2026-01-01 .. 2026-03-31) with fixed reasonable parameters.

Writes:
  results/trades_<strategy>_<split>.csv
  results/per_day_<strategy>_<split>.csv
  results/summary.csv  (one row per (strategy, params, split))
"""
from __future__ import annotations
import sys
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from sim import run_strategy, summarize

RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")

SPLITS = {
    "DEV_2024":  ("2024-01-01", "2024-12-31"),
    "VAL_2025":  ("2025-01-01", "2025-12-31"),
    "TEST_2026": ("2026-01-01", "2026-03-31"),
}

CANDIDATES = [
    # (name, params_dict, label_suffix)
    ("donchian",   {"lookback_ticks": 2000, "sl_pips": 10, "tp_pips": 25},   "lb2000_sl10_tp25"),
    ("donchian",   {"lookback_ticks": 5000, "sl_pips": 15, "tp_pips": 45},   "lb5000_sl15_tp45"),
    ("regression", {"window_ticks": 3000, "deviation_pips": 20, "sl_pips": 10, "tp_pips": 15}, "w3000_d20_sl10_tp15"),
    ("regression", {"window_ticks": 5000, "deviation_pips": 30, "sl_pips": 15, "tp_pips": 20}, "w5000_d30_sl15_tp20"),
    ("orfade",     {"open_hour": 8,  "range_minutes": 30, "reentry_buffer_pips": 5,  "sl_pips": 15, "tp_pips": 40}, "london_30m_sl15_tp40"),
    ("orfade",     {"open_hour": 13, "range_minutes": 30, "reentry_buffer_pips": 5,  "sl_pips": 15, "tp_pips": 40}, "ny_30m_sl15_tp40"),
]


def main() -> int:
    RESULTS.mkdir(parents=True, exist_ok=True)
    summary_rows = []
    for name, params, suffix in CANDIDATES:
        for split, (start, end) in SPLITS.items():
            tag = f"{name}_{suffix}_{split}"
            print(f"\n==== {tag} ====", flush=True)
            per_day, trades = run_strategy(name, params, start=start, end=end, verbose_every=50)
            per_day.to_csv(RESULTS / f"per_day_{tag}.csv", index=False)
            trades.to_csv(RESULTS / f"trades_{tag}.csv", index=False)
            s = summarize(name, per_day, split)
            s["params"] = str(params)
            s["label"] = f"{name}_{suffix}"
            summary_rows.append(s)
            print(f"  → mean_pips={s['mean_pips']:.2f}  days={s['days']}  "
                  f"wd={s['winning_days']}  ld={s['losing_days']}  "
                  f"total={s['total_pips']:.1f}  mean_trades={s['mean_trades']:.1f}  "
                  f"ge100:{s['days_ge_100p']}", flush=True)
    sumdf = pd.DataFrame(summary_rows)
    cols = ["label", "split", "days", "mean_pips", "median_pips", "std_pips",
            "total_pips", "winning_days", "losing_days", "mean_trades",
            "days_ge_100p", "frac_ge_100p", "params"]
    sumdf = sumdf[cols]
    sumdf.to_csv(RESULTS / "summary.csv", index=False)
    print("\n" + "=" * 80)
    print("FINAL SUMMARY (mean pips/day by strategy × split)")
    print("=" * 80)
    piv = sumdf.pivot_table(index="label", columns="split", values="mean_pips")
    print(piv.round(2).to_string())
    print("\n(total pips)")
    piv2 = sumdf.pivot_table(index="label", columns="split", values="total_pips")
    print(piv2.round(0).to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
