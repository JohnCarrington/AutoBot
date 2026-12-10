"""Run the Session Impulse Trend (SIT) strategy on DEV/VAL/TEST."""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from sim_v2 import run_sit_range

RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")

SPLITS = {
    "DEV_2024":  ("2024-01-01", "2024-12-31"),
    "VAL_2025":  ("2025-01-01", "2025-12-31"),
    "TEST_2026": ("2026-01-01", "2026-03-31"),
}

CONFIGS = [
    dict(label="sit_lon_obs60_trig15_tp100",
         open_hour=8,  observe_minutes=60, trigger_pips=15, tail_pips=6,
         sl_buffer_pips=3, tp_pips=100, trail_step_pips=15),
    dict(label="sit_lon_obs60_trig20_tp80",
         open_hour=8,  observe_minutes=60, trigger_pips=20, tail_pips=6,
         sl_buffer_pips=3, tp_pips=80, trail_step_pips=12),
    dict(label="sit_ny_obs60_trig15_tp100",
         open_hour=13, observe_minutes=60, trigger_pips=15, tail_pips=6,
         sl_buffer_pips=3, tp_pips=100, trail_step_pips=15),
    dict(label="sit_lon_obs30_trig10_tp60_tight",
         open_hour=8,  observe_minutes=30, trigger_pips=10, tail_pips=4,
         sl_buffer_pips=2, tp_pips=60, trail_step_pips=10),
]


def summarize(df: pd.DataFrame, label: str, split: str) -> dict:
    pips = df["pnl_pip"].values
    trades = df["trades"].values
    n = len(df)
    if n == 0:
        return {"label": label, "split": split, "days": 0, "mean_pips": 0, "median_pips": 0,
                "std_pips": 0, "total_pips": 0, "winning_days": 0, "losing_days": 0,
                "mean_trades": 0, "days_ge_100p": 0, "frac_ge_100p": 0, "params": "sit"}
    return {
        "label": label, "split": split, "days": n,
        "mean_pips": float(np.mean(pips)),
        "median_pips": float(np.median(pips)),
        "std_pips": float(np.std(pips)),
        "total_pips": float(np.sum(pips)),
        "winning_days": int((pips > 0).sum()),
        "losing_days": int((pips < 0).sum()),
        "mean_trades": float(np.mean(trades)),
        "days_ge_100p": int((pips >= 100).sum()),
        "frac_ge_100p": float((pips >= 100).mean()),
        "params": "sit",
    }


def main() -> int:
    RESULTS.mkdir(parents=True, exist_ok=True)
    rows = []
    for cfg in CONFIGS:
        label = cfg.pop("label")
        for split, (start, end) in SPLITS.items():
            tag = f"{label}_{split}"
            print(f"\n==== {tag} ====", flush=True)
            per_day, trades = run_sit_range(start, end, cfg)
            per_day.to_csv(RESULTS / f"per_day_{tag}.csv", index=False)
            trades.to_csv(RESULTS / f"trades_{tag}.csv", index=False)
            s = summarize(per_day, label, split)
            rows.append(s)
            print(f"  → mean_pips={s['mean_pips']:.2f}  days={s['days']}  "
                  f"wd={s['winning_days']}  ld={s['losing_days']}  "
                  f"total={s['total_pips']:.1f}  trades/day={s['mean_trades']:.2f}  "
                  f"ge100:{s['days_ge_100p']}", flush=True)
    pd.DataFrame(rows).to_csv(RESULTS / "sit_summary.csv", index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
