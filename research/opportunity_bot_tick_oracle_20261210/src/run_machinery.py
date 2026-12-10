"""Run machinery_v1 with multiple parameter sets on DEV/VAL/TEST splits."""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from machinery_v1 import run_range

RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")

SPLITS = {
    "DEV_2024":  ("2024-01-01", "2024-12-31"),
    "VAL_2025":  ("2025-01-01", "2025-12-31"),
    "TEST_2026": ("2026-01-01", "2026-03-31"),
}

CONFIGS = [
    # Parameters chosen from the recognition curve + MAE analysis.
    # - D=5 pips: elbow of (remain 50p / MAE p95 6.8p).
    # - SL=10 pips: > MAE p95 for D=5.
    # - TP=40 pips: well below median remain (46p) so we exit before the full leg.
    # - trail: arm at 15p, step 10p. Lets winners run further if leg extends.
    # - Session 07-20 UTC: London + NY
    # - anchor_ticks=500: typical ~2-10 minutes of recent action
    # - max_trades/day=3: from the K distribution
    dict(label="m1_D5_sl10_tp40",
         anchor_ticks=500, confirm_ticks=2, D_pips=5,
         sl_pips=10, tp_pips=40,
         trail_arm_pips=15, trail_step_pips=10,
         session_start_h=7, session_end_h=20,
         max_trades_per_day=3),
    # Tighter trigger
    dict(label="m1_D3_sl8_tp30",
         anchor_ticks=500, confirm_ticks=2, D_pips=3,
         sl_pips=8, tp_pips=30,
         trail_arm_pips=10, trail_step_pips=8,
         session_start_h=7, session_end_h=20,
         max_trades_per_day=3),
    # Wider anchor, bigger moves
    dict(label="m1_D8_sl12_tp60",
         anchor_ticks=1000, confirm_ticks=2, D_pips=8,
         sl_pips=12, tp_pips=60,
         trail_arm_pips=25, trail_step_pips=15,
         session_start_h=7, session_end_h=20,
         max_trades_per_day=3),
    # London-only
    dict(label="m1_london_D5_sl10_tp40",
         anchor_ticks=500, confirm_ticks=2, D_pips=5,
         sl_pips=10, tp_pips=40,
         trail_arm_pips=15, trail_step_pips=10,
         session_start_h=7, session_end_h=16,
         max_trades_per_day=2),
]


def summarize(df: pd.DataFrame, label: str, split: str) -> dict:
    pips = df["pnl_pip"].values
    trades = df["trades"].values
    n = len(df)
    if n == 0:
        return {"label": label, "split": split, "days": 0, "mean_pips": 0, "total_pips": 0,
                "winning_days": 0, "losing_days": 0, "mean_trades": 0, "days_ge_100p": 0}
    return {
        "label": label, "split": split, "days": n,
        "mean_pips": float(np.mean(pips)),
        "median_pips": float(np.median(pips)),
        "total_pips": float(np.sum(pips)),
        "winning_days": int((pips > 0).sum()),
        "losing_days": int((pips < 0).sum()),
        "mean_trades": float(np.mean(trades)),
        "days_ge_100p": int((pips >= 100).sum()),
        "frac_ge_100p": float((pips >= 100).mean()),
    }


def main() -> int:
    RESULTS.mkdir(parents=True, exist_ok=True)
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
            print(f"  → mean={s['mean_pips']:.2f}p/day  total={s['total_pips']:.1f}  "
                  f"wd={s['winning_days']} ld={s['losing_days']}  trades/day={s['mean_trades']:.2f}  "
                  f"ge100:{s['days_ge_100p']}", flush=True)
    sumdf = pd.DataFrame(rows)
    sumdf.to_csv(RESULTS / "machinery_summary.csv", index=False)
    piv = sumdf.pivot_table(index="label", columns="split", values="mean_pips").round(2)
    piv = piv.reindex(columns=["DEV_2024", "VAL_2025", "TEST_2026"])
    print("\n=== machinery summary (mean pips/day) ===")
    print(piv.to_string())
    piv2 = sumdf.pivot_table(index="label", columns="split", values="total_pips").round(0)
    piv2 = piv2.reindex(columns=["DEV_2024", "VAL_2025", "TEST_2026"])
    print("\n=== (total pips) ===")
    print(piv2.to_string())
    piv3 = sumdf.pivot_table(index="label", columns="split", values="days_ge_100p").round(0)
    piv3 = piv3.reindex(columns=["DEV_2024", "VAL_2025", "TEST_2026"])
    print("\n=== days >=100 ===")
    print(piv3.to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
