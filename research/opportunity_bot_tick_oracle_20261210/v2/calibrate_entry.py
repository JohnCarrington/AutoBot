"""Fine threshold scan + rank-based top-N calibration for the unified entry model.

Given the heavy class imbalance (0.25 % positive), fixed thresholds like 0.3 don't
fire. We scan a wider range and also evaluate a RANK-BASED decision: at the end of
each UTC day, keep the top-K candidate scores. Measure p/day under each scheme.
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd
import lightgbm as lgb
from sklearn.metrics import roc_auc_score, precision_score, recall_score

RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")


def main():
    df = pd.read_parquet(RESULTS / "candidates_unified.parquet")
    model = lgb.Booster(model_file=str(RESULTS / "entry_unified_model.txt"))
    feat_cols = [c for c in df.columns if c not in ("event_id", "date", "tick_idx", "dp_ns",
                                                      "candidate_type", "side_hint", "label_entry")]
    test = df[df["date"] >= "2026-01-01"].copy()
    val  = df[(df["date"] >= "2025-07-01") & (df["date"] < "2026-01-01")].copy()
    for name, data in (("VAL", val), ("TEST", test)):
        print(f"\n=== {name}: {len(data)} candidates, {data['label_entry'].sum()} positives ===")
        pred = model.predict(data[feat_cols].values)
        data = data.copy(); data["score"] = pred
        # Threshold scan
        print(f"  Threshold scan:")
        for tau in (0.001, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.3):
            p = (pred >= tau).astype(int)
            if p.sum() == 0:
                print(f"    tau={tau}: 0 fires"); continue
            prec = (data.loc[p == 1, "label_entry"] == 1).mean()
            rec = ((data["label_entry"] == 1) & (p == 1)).sum() / max(1, (data["label_entry"] == 1).sum())
            print(f"    tau={tau}: fires {p.sum()} ({p.mean():.3%}), "
                  f"precision {prec:.1%}, recall {rec:.1%}")
        # Top-K per day
        n_days = data["date"].nunique()
        print(f"  Top-K per day ({n_days} days):")
        data["rank_within_day"] = data.groupby("date")["score"].rank(ascending=False, method="first")
        for k in (1, 2, 3, 5, 10):
            sub = data[data["rank_within_day"] <= k]
            fires = len(sub); tp = int(sub["label_entry"].sum())
            fp = fires - tp
            prec = tp / max(1, fires)
            rec = tp / max(1, (data["label_entry"] == 1).sum())
            print(f"    K={k}: fires {fires} ({fires/n_days:.2f}/day), TP {tp}, "
                  f"FP {fp}, precision {prec:.1%}, recall {rec:.1%}")
        # Score distribution of positives vs negatives
        pos_scores = data[data["label_entry"] == 1]["score"]
        neg_scores = data[data["label_entry"] == 0]["score"]
        print(f"  Score dist: pos median {pos_scores.median():.4f}, p75 {pos_scores.quantile(0.75):.4f}; "
              f"neg median {neg_scores.median():.4f}, p95 {neg_scores.quantile(0.95):.4f}")


if __name__ == "__main__":
    main()
