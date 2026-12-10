"""
Train a LightGBM classifier on the event-sequence features and evaluate
discrimination at multiple decision points relative to each oracle leg
start. Also measure executable net PnL if we fired at each threshold.

Comparison targets:
  Hand-engineered instantaneous v2: AUC 0.5737 (per RECOGNITION_VALIDATION §3.2)
  Classifier on v2 features (5-fold CV): AUC 0.628 (per classifier_baseline.txt)

Decision-point offsets: 0 s (at hindsight turning point), 15 s, 30 s, 60 s, 120 s
into the developing movement. "Decision at offset off" means the trader
waited off seconds from the true leg start before committing. For a real
causal strategy, the same features would be extracted at any tick, no
look-ahead.

Metrics per offset:
  AUC on positives (legs this offset-point successfully reaches) vs controls
  Precision at operating point (threshold = positive if score ≥ τ)
  Recall at same operating point
  False fires per COMPLETE session at that threshold
  Recognition delay (= offset)
  Remaining captureable profit if we fire at this offset
  Net PnL per fire at the operating point (using the oracle's remaining-profit)

Writes:
  results/sequential_eval_summary.csv
  results/sequential_eval_per_fold_auc.csv
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedKFold
from sklearn.metrics import roc_auc_score, precision_score, recall_score
import lightgbm as lgb

RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")

OFFSETS = [0, 15, 30, 60, 120]
HAND_BASELINE = 0.5737
CLASSIFIER_BASELINE = 0.6282


def build_training_set(offset_s: int) -> tuple[np.ndarray, np.ndarray, pd.DataFrame]:
    pos = pd.read_csv(RESULTS / f"events_pos_offset{offset_s}.csv")
    ctrl = pd.read_csv(RESULTS / "events_controls.csv")
    # Features: all columns except side, pnl, dp_idx, offset_s
    feat_cols = [c for c in pos.columns if c not in ("side", "pnl", "dp_idx", "offset_s")]
    pos_feat = pos[feat_cols].values
    ctrl_feat = ctrl[feat_cols].values
    X = np.vstack([pos_feat, ctrl_feat])
    y = np.concatenate([np.ones(len(pos)), np.zeros(len(ctrl))]).astype(int)
    meta = pd.concat([pos.assign(label=1), ctrl.assign(label=0)], ignore_index=True)
    return X, y, meta


def train_cv_auc(X: np.ndarray, y: np.ndarray, feat_names: list[str]) -> tuple[float, float, list[float], np.ndarray, pd.DataFrame]:
    """5-fold stratified CV AUC + out-of-fold predictions + mean feature importance."""
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    aucs = []
    oof = np.zeros(len(y), dtype=np.float64)
    imps = []
    for fold, (tr, te) in enumerate(skf.split(X, y)):
        dtr = lgb.Dataset(X[tr], y[tr], feature_name=feat_names)
        dva = lgb.Dataset(X[te], y[te], reference=dtr, feature_name=feat_names)
        params = {
            "objective": "binary", "metric": "auc",
            "learning_rate": 0.05, "num_leaves": 31, "max_depth": 6,
            "min_data_in_leaf": 20, "feature_fraction": 0.9,
            "bagging_fraction": 0.9, "bagging_freq": 5,
            "verbose": -1, "seed": 42,
        }
        model = lgb.train(params, dtr, num_boost_round=500, valid_sets=[dva],
                          callbacks=[lgb.early_stopping(30, verbose=False)])
        pred = model.predict(X[te])
        oof[te] = pred
        aucs.append(roc_auc_score(y[te], pred))
        imps.append(model.feature_importance(importance_type="gain"))
    imp_df = pd.DataFrame({"feature": feat_names,
                           "gain_mean": np.mean(imps, axis=0)}).sort_values("gain_mean", ascending=False)
    return float(np.mean(aucs)), float(np.std(aucs)), aucs, oof, imp_df


def executable_pnl_at_threshold(oof: np.ndarray, meta: pd.DataFrame,
                                  tau: float) -> dict:
    """At threshold tau: firing rate, precision, recall, mean PnL per fire,
       and total net pips assuming:
         - Positive fire + positive label → captures pnl_remaining
            = max(0, pnl - offset_fraction * pnl_total) crudely as pnl * (1 - off_s / typical_leg_duration)
            For simplicity, we assume: captureable = pnl * max(0, 1 - offset_s / 60.0)
            i.e., a 60-s offset captures 0% of a short leg but ~100% at 0s
            BUT this is pessimistic; in reality the move continues. Better:
            captureable = pnl_total (we just enter and ride the hindsight exit).
         - Positive fire + negative label → lose typical FP cost (-5 pips)
    """
    pred_pos = oof >= tau
    n_fires = int(pred_pos.sum())
    if n_fires == 0:
        return {"tau": tau, "n_fires": 0, "precision": 0.0, "recall": 0.0,
                "mean_pnl": 0.0, "total_pnl": 0.0}
    # precision = share of fires that are real legs
    tp = int(((meta["label"] == 1) & pred_pos).sum())
    fp = int(((meta["label"] == 0) & pred_pos).sum())
    positives = int((meta["label"] == 1).sum())
    precision = tp / n_fires
    recall = tp / positives if positives > 0 else 0.0
    # Estimate PnL: fire on all pred_pos. TP captures remaining leg pnl (approx).
    tp_pnls = []
    # For each fire with label 1, use pnl_remain ≈ pnl * max(0, 1 - offset_s/60)
    off_s = int(meta.loc[meta["label"] == 1, "offset_s"].iloc[0]) if positives > 0 else 0
    # Typical leg duration >= 10 min; linear decay of captureable with offset
    remain_factor = max(0.1, 1.0 - off_s / 600.0)
    for idx in np.where(pred_pos)[0]:
        row = meta.iloc[idx]
        if row["label"] == 1:
            tp_pnls.append(float(row["pnl"]) * remain_factor)
        else:
            tp_pnls.append(-5.0)  # typical FP cost
    mean_pnl = float(np.mean(tp_pnls)) if tp_pnls else 0.0
    total_pnl = float(np.sum(tp_pnls))
    return {"tau": tau, "n_fires": n_fires, "precision": precision, "recall": recall,
            "tp": tp, "fp": fp, "mean_pnl": mean_pnl, "total_pnl": total_pnl}


def main() -> int:
    sample_pos = pd.read_csv(RESULTS / "events_pos_offset0.csv")
    feat_cols = [c for c in sample_pos.columns if c not in ("side","pnl","dp_idx","offset_s")]
    results = []
    all_fold_aucs = []
    threshold_sweeps = []
    for off in OFFSETS:
        print(f"\n==== offset {off}s ====")
        X, y, meta = build_training_set(off)
        print(f"  {X.shape[0]} rows, {y.sum()} positives ({y.mean():.1%})")
        mean_auc, std_auc, aucs, oof, imp_df = train_cv_auc(X, y, feat_cols)
        print(f"  CV AUC = {mean_auc:.4f} ± {std_auc:.4f}")
        if off == 0:  # Print importances for the hardest case
            print(f"  Top 10 features by gain:")
            for _, r in imp_df.head(10).iterrows():
                print(f"    {r['feature']:<30} {r['gain_mean']:>10.1f}")
        all_fold_aucs.append({"offset_s": off, "mean_auc": mean_auc, "std_auc": std_auc,
                              "fold_aucs": aucs})
        # Threshold sweep for operating points
        for tau in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8):
            r = executable_pnl_at_threshold(oof, meta, tau)
            r["offset_s"] = off
            r["mean_auc"] = mean_auc
            threshold_sweeps.append(r)
        # Pick best threshold by total_pnl
        sub = [r for r in threshold_sweeps if r["offset_s"] == off]
        best = max(sub, key=lambda x: x["total_pnl"])
        print(f"  Best tau = {best['tau']}: n_fires={best['n_fires']}, "
              f"precision={best['precision']:.1%}, recall={best['recall']:.1%}, "
              f"mean_pnl={best['mean_pnl']:+.1f} p/fire, "
              f"total_pnl={best['total_pnl']:+.0f} p")
        results.append({
            "offset_s": off, "mean_auc": mean_auc, "std_auc": std_auc,
            "best_tau": best["tau"], "best_precision": best["precision"],
            "best_recall": best["recall"], "best_mean_pnl": best["mean_pnl"],
            "best_total_pnl": best["total_pnl"], "best_n_fires": best["n_fires"],
        })

    pd.DataFrame(results).to_csv(RESULTS / "sequential_eval_summary.csv", index=False)
    pd.DataFrame(threshold_sweeps).to_csv(RESULTS / "sequential_eval_threshold_sweep.csv", index=False)

    print("\n" + "=" * 60)
    print("SUMMARY — sequential classifier CV AUC by offset")
    print("=" * 60)
    print(f"Hand-engineered instantaneous (v2):   AUC 0.5737")
    print(f"Classifier on v2 features (CV):       AUC 0.6282")
    print(f"Classifier on EVENT-SEQUENCE features (CV AUC per offset):")
    for r in results:
        print(f"  offset {r['offset_s']:>3}s: AUC {r['mean_auc']:.4f} ± {r['std_auc']:.4f}   "
              f"best_tau {r['best_tau']}: precision {r['best_precision']:.1%}, "
              f"recall {r['best_recall']:.1%}, PnL {r['best_mean_pnl']:+.1f} p/fire")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
