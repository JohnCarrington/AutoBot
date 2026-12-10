"""
Per VALIDATION_PLAN.md §4.4 — train a supervised classifier on the already-
extracted hand-engineered features and compare AUC to the hand-engineered
rules.

Hand-engineered baselines (from RECOGNITION_VALIDATION.md):
  v1 unweighted (f1..f4): AUC 0.53
  v2 weighted  (g1..g4):  AUC 0.57
  best single feature (v2 g1 prior drop): AUC 0.57

Classifier:
  LightGBM binary classifier, 5-fold stratified cross-val AUC.
  Train on union of v1 + v2 features for maximum signal.

Acceptance:
  * If CV AUC ≥ 0.70: classifier is retained per plan §4.4.
  * If CV AUC < 0.70: this is per-operator-directive evidence that
    per-tick instantaneous recognition is a dead end and we must
    investigate SEQUENTIAL recognition (sequence of events).

Writes:
  results/classifier_baseline.txt
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedKFold
from sklearn.metrics import roc_auc_score
import lightgbm as lgb

RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")


def main() -> int:
    f1 = pd.read_csv(RESULTS / "exhaustion_features.csv").rename(
        columns={"f1": "f1", "f2": "f2", "f3": "f3", "f4": "f4"})
    f2 = pd.read_csv(RESULTS / "exhaustion_v2_features.csv")
    # f1 and f2 are on the SAME positives/negatives in the same order (both iterate
    # the same leg list + the same random-seed negative sample), but to be safe we
    # take f2 which is the stronger signal and ignore f1.
    # Union: combine f1 and f2 features side by side if same length.
    if len(f1) == len(f2):
        df = pd.concat([f1[["f1","f2","f3","f4"]].add_prefix("v1_"),
                         f2[["g1","g2","g3","g4","y_true"]].rename(
                             columns={"g1":"v2_g1","g2":"v2_g2","g3":"v2_g3","g4":"v2_g4"})],
                        axis=1)
    else:
        df = f2[["g1","g2","g3","g4","y_true"]].rename(
            columns={"g1":"v2_g1","g2":"v2_g2","g3":"v2_g3","g4":"v2_g4"})

    # Drop label + any leaked combined scores
    for leak in ("y_score", "v1_y_score", "v2_y_score"):
        if leak in df.columns: df = df.drop(columns=[leak])
    X = df.drop(columns=["y_true"]).values
    y = df["y_true"].values.astype(int)
    print(f"Training set: {X.shape[0]} rows, {X.shape[1]} features, "
          f"{y.sum()} positives ({y.mean():.1%})")
    # 5-fold stratified CV
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    aucs = []
    fold_imps = []
    for fold, (tr, te) in enumerate(skf.split(X, y)):
        dtr = lgb.Dataset(X[tr], y[tr])
        dva = lgb.Dataset(X[te], y[te], reference=dtr)
        params = {
            "objective": "binary",
            "metric": "auc",
            "learning_rate": 0.05,
            "num_leaves": 31,
            "max_depth": 6,
            "min_data_in_leaf": 20,
            "feature_fraction": 0.9,
            "bagging_fraction": 0.9,
            "bagging_freq": 5,
            "verbose": -1,
            "seed": 42,
        }
        model = lgb.train(params, dtr, num_boost_round=500, valid_sets=[dva],
                          callbacks=[lgb.early_stopping(30, verbose=False)])
        pred = model.predict(X[te])
        auc = roc_auc_score(y[te], pred)
        aucs.append(auc)
        imp = model.feature_importance(importance_type="gain")
        fold_imps.append(imp)
        print(f"  fold {fold+1}: AUC {auc:.4f}  trees {model.num_trees()}")
    mean_auc = float(np.mean(aucs))
    std_auc = float(np.std(aucs))
    print(f"\n[classifier] mean CV AUC = {mean_auc:.4f} ± {std_auc:.4f}")
    print(f"Hand-engineered v2 reference AUC: 0.5737")
    print(f"Lift: {mean_auc - 0.5737:+.4f}")
    # Feature importance
    cols = df.drop(columns=["y_true"]).columns.tolist()
    imp = np.mean(fold_imps, axis=0)
    imp_df = pd.DataFrame({"feature": cols, "gain": imp}).sort_values("gain", ascending=False)
    print(f"\nFeature importance (gain, mean over 5 folds):")
    print(imp_df.to_string(index=False))

    verdict = "PASS" if mean_auc >= 0.70 else "FAIL"
    lines = [
        "CLASSIFIER BASELINE (LightGBM, 5-fold stratified CV)",
        f"  Rows: {X.shape[0]}, features: {X.shape[1]}, positives: {y.sum()} ({y.mean():.1%})",
        f"  CV AUC: {mean_auc:.4f} ± {std_auc:.4f}",
        f"  Target: >= 0.70  →  {verdict}",
        f"  Hand-engineered v2 baseline: 0.5737",
        f"  Lift over v2: {mean_auc - 0.5737:+.4f}",
        "",
        "Feature importance:",
        imp_df.to_string(index=False),
    ]
    (RESULTS / "classifier_baseline.txt").write_text("\n".join(lines))
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
