"""
Examine the 1300 selected legs to find patterns that distinguish real
100-pip-contributing legs from the base rate of D-pip tick moves.

Produces:
  results/leg_pattern_analysis.txt

Specifically asks:
  Q1 — When do real legs happen? (hour-of-day histogram)
  Q2 — What does the 60-s window BEFORE a real leg look like?
       (consolidation? trend? spread?)
  Q3 — First 30 s of a real leg: average move, speed, spread?
  Q4 — Which features separate real legs from random D-pip firings?
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")


def main() -> int:
    df = pq.read_table(RESULTS / "leg_context.parquet").to_pandas()
    lines = []
    def p(s): lines.append(s); print(s, flush=True)

    p("=" * 70)
    p(f"LEG PATTERN ANALYSIS — {len(df)} legs across {df['date'].nunique()} days")
    p("=" * 70)

    p("\n--- Q1 Hour-of-day distribution (leg start, UTC) ---")
    hour_counts = df["leg_start_hour_utc"].value_counts().sort_index()
    for h, c in hour_counts.items():
        bar = "#" * int(60 * c / hour_counts.max())
        p(f"  {h:02d}:00  {c:4d}  {bar}")

    p("\n--- Q2 Pre-leg 60-s window ---")
    p(f"  pre_bid_range_pip:      mean={df['pre_bid_range_pip'].mean():.2f}  median={df['pre_bid_range_pip'].median():.2f}  p75={df['pre_bid_range_pip'].quantile(.75):.2f}")
    p(f"  pre_net_move_pip:       mean={df['pre_net_move_pip'].mean():+.2f}  median={df['pre_net_move_pip'].median():+.2f}  std={df['pre_net_move_pip'].std():.2f}")
    p(f"  pre_spread_pip:         mean={df['pre_spread_pip'].mean():.2f}")
    p(f"  pre_ticks:              mean={df['pre_ticks'].mean():.1f}")
    # Breakdown by continuation vs reversal
    df["pre_dir_match"] = np.sign(df["pre_net_move_pip"]) == df["side"]
    cont = df[df["pre_dir_match"]]
    rev  = df[~df["pre_dir_match"]]
    p(f"  continuation (pre same direction): {len(cont)} ({100*len(cont)/len(df):.0f}%)")
    p(f"  reversal     (pre opposite dir):   {len(rev)} ({100*len(rev)/len(df):.0f}%)")

    p("\n--- Q3 First 30-s of leg ---")
    p(f"  entry_bid_range_pip:  mean={df['entry_bid_range_pip'].mean():.2f}  p75={df['entry_bid_range_pip'].quantile(.75):.2f}")
    p(f"  entry_net_move_pip:   mean={df['entry_net_move_pip'].mean():+.2f}  p75={df['entry_net_move_pip'].abs().quantile(.75):.2f}")
    p(f"  entry_spread_pip:     mean={df['entry_spread_pip'].mean():.2f}")
    p(f"  entry_ticks:          mean={df['entry_ticks'].mean():.1f}")

    p("\n--- Q4 Leg start features vs leg magnitude (Spearman) ---")
    feats = ["pre_bid_range_pip", "pre_net_move_pip", "pre_spread_pip", "pre_ticks",
             "entry_bid_range_pip", "entry_net_move_pip", "entry_spread_pip", "entry_ticks",
             "leg_start_hour_utc"]
    df["abs_pre_net"] = df["pre_net_move_pip"].abs()
    df["signed_pre_vs_dir"] = df["pre_net_move_pip"] * df["side"]
    feats_ext = feats + ["abs_pre_net", "signed_pre_vs_dir"]
    corrs = df[feats_ext + ["leg_pnl_pip"]].corr(method="spearman")["leg_pnl_pip"].drop("leg_pnl_pip").sort_values(ascending=False)
    for k, v in corrs.items():
        p(f"  {k:>30s}  {v:+.3f}")

    # Separation analysis: compare pre_ticks distribution for real legs vs random hour-block
    p("\n--- Pre-leg density (ticks in last 60s) by leg size bucket ---")
    df["leg_bucket"] = pd.cut(df["leg_pnl_pip"], bins=[0, 20, 40, 80, 150, 500],
                              labels=["<20", "20-40", "40-80", "80-150", "150+"])
    g = df.groupby("leg_bucket", observed=True)[["pre_ticks", "entry_ticks",
                                                  "pre_bid_range_pip",
                                                  "entry_bid_range_pip"]].agg(["mean", "count"])
    p(g.to_string())

    # Recognition-vs-leg-size breakdown
    p("\n--- Recognition yield by leg-size bucket (D=5p) ---")
    for bk in ["<20", "20-40", "40-80", "80-150", "150+"]:
        sub = df[df["leg_bucket"] == bk]
        if len(sub):
            det = sub[sub["D5_detected"]]
            p(f"  {bk:>8}: n={len(sub):4d}  detected@D5:{len(det)/len(sub):.0%}  "
              f"remain_mean={det['D5_remain_pip'].mean():.1f}  "
              f"MAE_p95={det['D5_mae_pip'].quantile(.95):.1f}")

    (RESULTS / "leg_pattern_analysis.txt").write_text("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
