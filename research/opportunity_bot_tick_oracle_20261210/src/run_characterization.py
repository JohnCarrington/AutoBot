"""
Join oracle + day_features. Report:
  (a) what tick-level/session features are correlated with high-opportunity days
  (b) what the ceiling looks like stratified by day type

Writes:
  results/characterization.txt  (human-readable summary)
  results/day_table.csv         (joined per-day table)
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd

RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")

def main() -> int:
    o = pd.read_csv(RESULTS / "oracle_per_day.csv")
    f = pd.read_csv(RESULTS / "day_features.csv")
    df = o.merge(f, on="date", suffixes=("", "_f"), how="inner")
    assert len(df) == len(o)
    df["year"] = df["date"].str.slice(0, 4)

    # Target: "did the day exceed 100 net pips in the 300s-hold 1p-min oracle"
    df["ge100_strict"] = (df["oracle_strict"] >= 100).astype(int)
    df["ge100_min1p"] = (df["oracle_min_move_1p"] >= 100).astype(int)
    df["ge100_min_hold_300s"] = (df["oracle_min_hold_300s_1p"] >= 100).astype(int)
    df["ge100_single"] = (df["oracle_single"] >= 100).astype(int)
    df["ge100_signal_only"] = (df["oracle_signal_only"] >= 100).astype(int)

    lines = []
    def p(s): lines.append(s); print(s, flush=True)

    p("=" * 70)
    p("CHARACTERIZATION OF 100-PIP DAYS ON TICK-LEVEL ORACLE")
    p("=" * 70)
    p(f"\nDays: {len(df)}  "
      f"(2024: {(df['year']=='2024').sum()}, "
      f"2025: {(df['year']=='2025').sum()}, "
      f"2026: {(df['year']=='2026').sum()})")

    p("\n--- Fraction of days with net PnL >= 100p by oracle variant ---")
    for yr, sub in df.groupby("year"):
        p(f"  {yr}: "
          f"strict={sub['ge100_strict'].mean():.1%} "
          f"min1p={sub['ge100_min1p'].mean():.1%} "
          f"hold300s={sub['ge100_min_hold_300s'].mean():.1%} "
          f"single={sub['ge100_single'].mean():.1%} "
          f"signal={sub['ge100_signal_only'].mean():.1%}")

    p("\n--- Spearman correlation of features vs oracle_min_hold_300s_1p ---")
    numeric = df.select_dtypes(include=[np.number])
    # Drop target cols
    drop = {"oracle_strict","oracle_min_move_1p","oracle_min_move_3p",
            "oracle_min_hold_60s_1p","oracle_min_hold_300s_1p","oracle_single",
            "oracle_signal_only","trades_strict","trades_min_1p","trades_min_3p",
            "trades_hold_60s","trades_hold_300s","ge100_strict","ge100_min1p",
            "ge100_min_hold_300s","ge100_single","ge100_signal_only"}
    feats = [c for c in numeric.columns if c not in drop]
    corrs = numeric[feats + ["oracle_min_hold_300s_1p"]].corr(method="spearman")["oracle_min_hold_300s_1p"].drop("oracle_min_hold_300s_1p").sort_values(ascending=False)
    for k, v in corrs.head(10).items():
        p(f"  {k:>35s}  {v:+.3f}")
    p("  ...bottom 5:")
    for k, v in corrs.tail(5).items():
        p(f"  {k:>35s}  {v:+.3f}")

    p("\n--- Stratified oracle means by largest-leg amplitude bucket ---")
    df["big_bucket"] = pd.cut(df["largest_leg_pip"], bins=[0, 30, 60, 100, 150, 200, 500],
                              labels=["<30", "30-60", "60-100", "100-150", "150-200", "200+"])
    g = df.groupby("big_bucket", observed=True)[["oracle_single", "oracle_min_hold_300s_1p", "oracle_min_move_1p"]].agg(["mean", "count"])
    p(g.to_string())

    p("\n--- Stratified oracle means by leg_count_10p bucket ---")
    df["legs_bucket"] = pd.cut(df["leg_count_10p"], bins=[-1, 2, 5, 10, 20, 50, 1000],
                               labels=["0-2", "3-5", "6-10", "11-20", "21-50", "51+"])
    g = df.groupby("legs_bucket", observed=True)[["oracle_single", "oracle_min_hold_300s_1p"]].agg(["mean", "count"])
    p(g.to_string())

    p("\n--- Fraction of days with >= 100 pips, by largest-leg size ---")
    for bk in ["<30", "30-60", "60-100", "100-150", "150-200", "200+"]:
        sub = df[df["big_bucket"] == bk]
        if len(sub):
            p(f"  {bk:>10s}: n={len(sub):3d}  single>=100:{sub['ge100_single'].mean():.1%}  "
              f"hold300s>=100:{sub['ge100_min_hold_300s'].mean():.1%}")

    p("\n--- Opening-impulse (London 08:00-08:15 UTC) ---")
    p(f"  mean |pips| : {df['london_open_pips_15m'].abs().mean():.1f}")
    p(f"  p95 |pips|  : {df['london_open_pips_15m'].abs().quantile(0.95):.1f}")
    p(f"  pct >=5p    : {(df['london_open_pips_15m'].abs() >= 5).mean():.1%}")

    p("\n--- NY-open impulse (13:00-13:15 UTC) ---")
    p(f"  mean |pips| : {df['ny_open_pips_15m'].abs().mean():.1f}")
    p(f"  p95 |pips|  : {df['ny_open_pips_15m'].abs().quantile(0.95):.1f}")
    p(f"  pct >=5p    : {(df['ny_open_pips_15m'].abs() >= 5).mean():.1%}")

    (RESULTS / "characterization.txt").write_text("\n".join(lines))
    df.to_csv(RESULTS / "day_table.csv", index=False)
    print(f"\nwrote {RESULTS / 'characterization.txt'} + day_table.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
