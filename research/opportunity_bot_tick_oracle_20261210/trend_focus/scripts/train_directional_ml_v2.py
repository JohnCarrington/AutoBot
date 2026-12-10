"""Train the directional ML model on the extended (v2) feature dataset.

Mirrors train_directional_ml.py but uses the 56-feature set (37 original +
19 trend-state / HTF) from train_dataset_v2.parquet. All hyperparameters
identical for apples-to-apples comparison.

Writes:
  results/directional_models_v2.pkl
  results/directional_val_metrics_v2.csv
"""
from __future__ import annotations
import sys
import pickle
from pathlib import Path
import numpy as np
import pandas as pd
import lightgbm as lgb
from sklearn.metrics import roc_auc_score, precision_score, recall_score

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "v2"))
from event_sequence import FEATURE_NAMES
from features_v2 import V2_FEATURE_NAMES

RESULTS = HERE.parent / "results"
HORIZONS_PIP = (10, 20, 30, 40, 60)
ALL_FEATURE_NAMES = list(FEATURE_NAMES) + list(V2_FEATURE_NAMES)

LGB_PARAMS = dict(objective="binary", metric="auc",
                   learning_rate=0.05, num_leaves=31, max_depth=6,
                   min_data_in_leaf=20, feature_fraction=0.9,
                   bagging_fraction=0.9, bagging_freq=5,
                   verbose=-1, seed=42)
NUM_ROUNDS = 200


def train_one(X_train, y_train, feature_names) -> lgb.Booster:
    dtr = lgb.Dataset(X_train, y_train, feature_name=feature_names)
    return lgb.train(LGB_PARAMS, dtr, num_boost_round=NUM_ROUNDS)


def main():
    df = pd.read_parquet(RESULTS / "train_dataset_v2.parquet")
    feat_cols = [c for c in df.columns if c in ALL_FEATURE_NAMES]
    missing = [c for c in ALL_FEATURE_NAMES if c not in df.columns]
    assert not missing, f"Missing feature columns: {missing}"
    print(f"Dataset: {len(df)} rows, {len(feat_cols)} features "
          f"(37 v1 + {len(V2_FEATURE_NAMES)} v2)")
    train = df[df["split"] == "train"]
    val = df[df["split"] == "val"]
    print(f"TRAIN: {len(train)} rows ({train.date.nunique()} days)")
    print(f"VAL:   {len(val)} rows ({val.date.nunique()} days)")

    models = {}
    metrics_rows = []
    for X in HORIZONS_PIP:
        col = f"y_{X}p"
        print(f"\n=== Training horizon {X}p (v2) ===")
        y_up_tr = (train[col] == +1).astype(int).values
        y_up_val = (val[col] == +1).astype(int).values
        m_up = train_one(train[feat_cols].values, y_up_tr, feat_cols)
        p_up_val = m_up.predict(val[feat_cols].values)
        auc_up = roc_auc_score(y_up_val, p_up_val)
        print(f"  m_up_{X}p  AUC={auc_up:.4f}  train pos frac={y_up_tr.mean():.3f}  "
              f"val pos frac={y_up_val.mean():.3f}")

        y_dn_tr = (train[col] == -1).astype(int).values
        y_dn_val = (val[col] == -1).astype(int).values
        m_dn = train_one(train[feat_cols].values, y_dn_tr, feat_cols)
        p_dn_val = m_dn.predict(val[feat_cols].values)
        auc_dn = roc_auc_score(y_dn_val, p_dn_val)
        print(f"  m_dn_{X}p  AUC={auc_dn:.4f}  train pos frac={y_dn_tr.mean():.3f}  "
              f"val pos frac={y_dn_val.mean():.3f}")

        models[f"m_up_{X}p"] = m_up
        models[f"m_dn_{X}p"] = m_dn

        for tau in (0.5, 0.6, 0.7):
            for name, probs, y in (("up", p_up_val, y_up_val), ("dn", p_dn_val, y_dn_val)):
                fires = (probs >= tau)
                if fires.sum() == 0:
                    prec = None; rec = None
                else:
                    prec = precision_score(y, fires.astype(int), zero_division=0)
                    rec = recall_score(y, fires.astype(int))
                metrics_rows.append(dict(horizon=X, side=name, tau=tau,
                                           fires=int(fires.sum()),
                                           fires_per_sample=round(float(fires.mean()), 4),
                                           precision=round(float(prec), 3) if prec is not None else None,
                                           recall=round(float(rec), 3) if rec is not None else None))
    pd.DataFrame(metrics_rows).to_csv(RESULTS / "directional_val_metrics_v2.csv", index=False)
    print("\n=== Validation metrics (v2) ===")
    print(pd.DataFrame(metrics_rows).to_string(index=False))

    with open(RESULTS / "directional_models_v2.pkl", "wb") as f:
        pickle.dump({k: m.model_to_string() for k, m in models.items()}, f)
    print(f"\nSaved models to {RESULTS / 'directional_models_v2.pkl'}")

    # Feature importance snapshot — are v2 features actually being used?
    print("\n=== Feature importance (m_up_30p, top 20) ===")
    booster = models["m_up_30p"]
    imp = pd.DataFrame({
        "feature": booster.feature_name(),
        "gain": booster.feature_importance(importance_type="gain"),
        "split": booster.feature_importance(importance_type="split"),
    }).sort_values("gain", ascending=False)
    print(imp.head(20).to_string(index=False))
    imp.to_csv(RESULTS / "directional_v2_importance_m_up_30p.csv", index=False)


if __name__ == "__main__":
    main()
