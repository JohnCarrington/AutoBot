"""Iter J — retrain ML with a directional label.

Approach:
  1. Reuse existing training feature rows (events_pos_offset30.csv, events_controls.csv)
     — these already pass the causal feature-extraction tests from framework_remediation.
  2. Build a new label set using the cache:
        label = sign of forward 60-minute bid-mid move at the feature time:
          +1 if forward_mid - current_mid >= 15 pips
          -1 if forward_mid - current_mid <= -15 pips
           0 otherwise (dropped)
  3. Train the SAME LightGBM hyperparameters (binary classification, long and short
     models separately) on PRE-2025-07-01 rows only. The five evaluation dates are
     explicitly excluded.
  4. Inference on the 5 test days: at each tick with valid features, compute
     p_long and p_short. Fire LONG if p_long > tau and p_long > p_short; vice versa.

Labels built from the cache using ONLY historical ticks (no future info for any
feature). The retraining script asserts: no training row has date >= 2025-07-01.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import DAYS, load_day, uk_window, PIP, NS, SLIP, Trade, execute
from entries_and_exits import run_system, exit_fn_from_name
from day_report import per_day_stats

ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "v2"))
from event_sequence import FEATURE_NAMES, extract_features_at  # noqa: E402

RESULTS = HERE.parent / "results"
TRAIN_RESULTS = ROOT / "results"


def _label_forward_60min(ts, bid, ask, i, horizon_min: int = 60,
                          threshold_pip: float = 15.0) -> int:
    """+1 if forward mid >= +thr pips within horizon_min; -1 if <= -thr; 0 else.
    Causal: uses only ticks AFTER index i, but since this runs during training it looks
    forward (which is label-only, never feature)."""
    target_ns = int(ts[i]) + horizon_min * 60 * NS
    j = int(np.searchsorted(ts, target_ns, side="left"))
    if j >= len(ts): return 0
    mid_now = (bid[i] + ask[i]) / 2
    mid_fwd_window = (bid[i + 1:j + 1] + ask[i + 1:j + 1]) / 2
    if len(mid_fwd_window) == 0: return 0
    up = (mid_fwd_window - mid_now) / PIP
    if up.max() >= threshold_pip and up.argmax() <= (len(up) - 1): return +1
    if up.min() <= -threshold_pip and up.argmin() <= (len(up) - 1): return -1
    return 0


def build_directional_training_set(exclude_dates: set[str], horizon_min=60, thr=15):
    """Build (X, y) from events_pos_offset30.csv + events_controls.csv.
    y = directional label computed from the actual cache at each feature's tick.
    Positive rows contribute the label at their event time; controls do too."""
    pos = pd.read_csv(TRAIN_RESULTS / "events_pos_offset30.csv")
    ctrl = pd.read_csv(TRAIN_RESULTS / "events_controls.csv")
    legs = pd.read_csv(TRAIN_RESULTS / "selected_legs.csv")
    legs_f = legs[legs["pnl_pip"] >= 20].reset_index(drop=True)
    dates_pos = []
    for d in sorted(legs_f["date"].unique()):
        dates_pos.extend([d] * int((legs_f["date"] == d).sum()))
    pos = pos.copy()
    pos["date"] = dates_pos[:len(pos)]
    # Event time for pos: entry_ns + 30s. For ctrl: event_ns column if present else zero.
    pos["event_ns"] = legs_f.loc[:len(pos) - 1, "entry_ns"].values + 30 * NS
    uniq_dates = sorted(legs_f["date"].unique())
    c_dates = []
    for d in uniq_dates: c_dates.extend([d] * 20)
    ctrl = ctrl.copy()
    ctrl["date"] = c_dates[:len(ctrl)]
    # Controls are already uniformly sampled; we use the saved event_ns column if any
    if "event_ns" not in ctrl.columns:
        # Fabricate event_ns deterministically from the date (noon UTC) so labels can be read
        ctrl["event_ns"] = ctrl["date"].apply(lambda d: int(pd.Timestamp(f"{d} 12:00", tz="UTC").value))
    rows = []
    for name, df in (("pos", pos), ("ctrl", ctrl)):
        for r in df.itertuples(index=False):
            d = str(r.date)
            if d in exclude_dates: continue
            if d >= "2025-07-01": continue  # strict training-window
            try:
                ts, bid, ask = load_day(d)
            except FileNotFoundError:
                continue
            # find the tick at event_ns
            i = int(np.searchsorted(ts, int(r.event_ns), side="left"))
            if i >= len(ts) - 2: continue
            try:
                feat = extract_features_at(bid, ask, ts, i, 7)
            except Exception:
                continue
            if np.isnan(feat).any(): continue
            y = _label_forward_60min(ts, bid, ask, i, 60, 15)
            if y == 0: continue
            rows.append({"date": d, "y": y, **{f"f{i}": v for i, v in enumerate(feat)}})
    X_y = pd.DataFrame(rows)
    return X_y


def train_long_short_models(X_y: pd.DataFrame):
    import lightgbm as lgb
    feat_cols = [c for c in X_y.columns if c.startswith("f")]
    y_long = (X_y["y"] == +1).astype(int)
    y_short = (X_y["y"] == -1).astype(int)
    X = X_y[feat_cols].values
    params = {"objective": "binary", "metric": "auc",
              "learning_rate": 0.05, "num_leaves": 31, "max_depth": 6,
              "min_data_in_leaf": 20, "feature_fraction": 0.9,
              "bagging_fraction": 0.9, "bagging_freq": 5,
              "verbose": -1, "seed": 42}
    m_long = lgb.train(params, lgb.Dataset(X, y_long, feature_name=feat_cols),
                        num_boost_round=200)
    m_short = lgb.train(params, lgb.Dataset(X, y_short, feature_name=feat_cols),
                         num_boost_round=200)
    return m_long, m_short


def infer_day(ts, bid, ask, model_long, model_short, tau: float = 0.5,
              cooldown_s: int = 300, lock_min: int = 30, s_ns=None):
    day_ns = int(24 * 3_600 * 1e9); hour_ns = int(3_600 * 1e9)
    sess_start_ns = (int(ts[0]) // day_ns) * day_ns + 7 * hour_ns
    sess_start = int(np.searchsorted(ts, sess_start_ns, side="left"))
    if sess_start >= len(ts): return []
    signals = []
    last_fire_ns = -10**18
    start_i = max(sess_start + 100, int(np.searchsorted(ts, s_ns + lock_min * 60 * NS,
                                                         side="left")))
    for i in range(start_i, len(ts) - 1):
        if ts[i] - last_fire_ns < cooldown_s * int(1e9): continue
        try:
            feat = extract_features_at(bid, ask, ts, i, 7)
        except Exception:
            continue
        if np.isnan(feat).any(): continue
        p_long = float(model_long.predict(feat.reshape(1, -1))[0])
        p_short = float(model_short.predict(feat.reshape(1, -1))[0])
        if p_long > tau and p_long > p_short:
            signals.append((int(i), +1)); last_fire_ns = int(ts[i])
        elif p_short > tau and p_short > p_long:
            signals.append((int(i), -1)); last_fire_ns = int(ts[i])
    return signals


def main():
    print("Building directional training dataset (excluding 5 eval dates, excluding >= 2025-07-01)…",
          flush=True)
    exclude = set(DAYS)
    X_y = build_directional_training_set(exclude)
    print(f"Training rows: {len(X_y)}   pos: {(X_y.y == +1).sum()}  neg: {(X_y.y == -1).sum()}")
    assert (X_y["date"] >= "2025-07-01").sum() == 0, "training contains >= 2025-07-01 rows"
    assert X_y["date"].isin(exclude).sum() == 0, "training overlaps eval dates"

    import lightgbm as lgb  # noqa: F401
    m_long, m_short = train_long_short_models(X_y)
    print("Trained long + short models (deterministic, seed=42).")

    variants = [
        ("J1_ml_dir_tau05_trail30",   dict(tau=0.5, exit="trail_R30")),
        ("J2_ml_dir_tau04_trail30",   dict(tau=0.4, exit="trail_R30")),
        ("J3_ml_dir_tau05_ratchet",   dict(tau=0.5, exit="ratchet_30_10_20")),
    ]
    all_rows = []
    for name, cfg in variants:
        day_rows = []
        for d in DAYS:
            ts, bid, ask = load_day(d)
            s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
            sigs = infer_day(ts, bid, ask, m_long, m_short, tau=cfg["tau"], s_ns=s_ns)
            trades = run_system(ts, bid, ask, sigs, exit_fn_from_name(cfg["exit"]), dl, name)
            stats = per_day_stats(trades)
            day_rows.append(dict(date=d, **stats, signals=len(sigs)))
        df = pd.DataFrame(day_rows); df.insert(0, "system", name)
        total = df.drop(columns=["system", "date"]).sum(numeric_only=True)
        total["max_drawdown"] = df["max_drawdown"].max()
        df_full = pd.concat([df, pd.DataFrame([{"system": name, "date": "TOTAL",
                                                  **total.to_dict()}])], ignore_index=True)
        print(f"\n=== {name} ===")
        print(df_full.to_string(index=False))
        all_rows.append(df_full)
    out = pd.concat(all_rows, ignore_index=True)
    out.to_csv(RESULTS / "iter_j_ml_retrain.csv", index=False)


if __name__ == "__main__":
    main()
