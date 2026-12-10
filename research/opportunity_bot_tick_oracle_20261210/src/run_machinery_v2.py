"""Run machinery V2 (reversal-trigger) across DEV/VAL/TEST."""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from machinery_v2 import run_range

RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")

SPLITS = {
    "DEV_2024":  ("2024-01-01", "2024-12-31"),
    "VAL_2025":  ("2025-01-01", "2025-12-31"),
    "TEST_2026": ("2026-01-01", "2026-03-31"),
}

CONFIGS = [
    # Based on leg_pattern_analysis:
    #   pre_bid_range mean 3.3p, p75 3.7p for real legs
    #   |pre_net| mean ~4.6p for real legs (std 4.6)
    #   confirm_pips = 3-5p from the recognition curve
    #   MAE p95 for mid-sized legs: 5.8-8p → SL 10p is adequate
    dict(label="v2_pre3_net3_conf3_sl10_tp30",
         pre_window_s=60, pre_min_range_pips=3.0, pre_min_net_pips=3.0,
         confirm_pips=3.0, sl_pips=10, tp_pips=30,
         trail_arm_pips=15, trail_step_pips=10,
         session_start_h=0, session_end_h=24,
         max_trades_per_day=3, cooldown_s=600),
    dict(label="v2_pre4_net4_conf4_sl10_tp40",
         pre_window_s=60, pre_min_range_pips=4.0, pre_min_net_pips=4.0,
         confirm_pips=4.0, sl_pips=10, tp_pips=40,
         trail_arm_pips=15, trail_step_pips=10,
         session_start_h=0, session_end_h=24,
         max_trades_per_day=3, cooldown_s=600),
    dict(label="v2_pre5_net5_conf5_sl12_tp50",
         pre_window_s=60, pre_min_range_pips=5.0, pre_min_net_pips=5.0,
         confirm_pips=5.0, sl_pips=12, tp_pips=50,
         trail_arm_pips=20, trail_step_pips=12,
         session_start_h=0, session_end_h=24,
         max_trades_per_day=3, cooldown_s=600),
    # Longer pre-window, more consolidated prior
    dict(label="v2_pre120_net5_conf5_sl10_tp40",
         pre_window_s=120, pre_min_range_pips=5.0, pre_min_net_pips=5.0,
         confirm_pips=5.0, sl_pips=10, tp_pips=40,
         trail_arm_pips=15, trail_step_pips=10,
         session_start_h=0, session_end_h=24,
         max_trades_per_day=3, cooldown_s=600),
    # London/NY only
    dict(label="v2_london_pre4_net4_conf4_sl10_tp40",
         pre_window_s=60, pre_min_range_pips=4.0, pre_min_net_pips=4.0,
         confirm_pips=4.0, sl_pips=10, tp_pips=40,
         trail_arm_pips=15, trail_step_pips=10,
         session_start_h=7, session_end_h=20,
         max_trades_per_day=3, cooldown_s=600),
]


def summarize(df, label, split):
    pips = df["pnl_pip"].values
    n = len(df)
    if n == 0:
        return {"label": label, "split": split, "days": 0, "mean_pips": 0, "total_pips": 0,
                "winning_days": 0, "losing_days": 0, "mean_trades": 0, "days_ge_100p": 0, "frac_ge_100p": 0}
    return {
        "label": label, "split": split, "days": n,
        "mean_pips": float(np.mean(pips)),
        "median_pips": float(np.median(pips)),
        "total_pips": float(np.sum(pips)),
        "winning_days": int((pips > 0).sum()),
        "losing_days": int((pips < 0).sum()),
        "mean_trades": float(df["trades"].mean()),
        "days_ge_100p": int((pips >= 100).sum()),
        "frac_ge_100p": float((pips >= 100).mean()),
    }


def main() -> int:
    rows = []
    for cfg in CONFIGS:
        label = cfg.pop("label")
        for split, (start, end) in SPLITS.items():
            tag = f"{label}_{split}"
            print(f"\n==== {tag} ====", flush=True)
            per_day, trades = run_range(start, end, cfg)
            per_day.to_csv(RESULTS / f"per_day_{tag}.csv", index=False)
            trades.to_csv(RESULTS / f"trades_{tag}.csv", index=False)
            s = summarize(per_day, label, split)
            rows.append(s)
            print(f"  → mean={s['mean_pips']:.2f}p/day total={s['total_pips']:.1f} "
                  f"wd={s['winning_days']} ld={s['losing_days']} trades/day={s['mean_trades']:.2f} "
                  f"ge100:{s['days_ge_100p']}", flush=True)
    sumdf = pd.DataFrame(rows)
    sumdf.to_csv(RESULTS / "machinery_v2_summary.csv", index=False)
    piv = sumdf.pivot_table(index="label", columns="split", values="mean_pips").round(2)
    piv = piv.reindex(columns=["DEV_2024", "VAL_2025", "TEST_2026"])
    print("\n=== machinery v2 summary (mean pips/day) ===")
    print(piv.to_string())
    piv2 = sumdf.pivot_table(index="label", columns="split", values="total_pips").round(0)
    piv2 = piv2.reindex(columns=["DEV_2024", "VAL_2025", "TEST_2026"])
    print("\n=== (total pips) ===")
    print(piv2.to_string())
    piv3 = sumdf.pivot_table(index="label", columns="split", values="days_ge_100p").round(0)
    piv3 = piv3.reindex(columns=["DEV_2024", "VAL_2025", "TEST_2026"])
    print("\n=== days >= 100 pips ===")
    print(piv3.to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
