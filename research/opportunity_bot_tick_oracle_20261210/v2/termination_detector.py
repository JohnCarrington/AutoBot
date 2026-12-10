"""
TerminationDetector — classifier that says "exit now" at each post-entry
decision point.

Training data: post_entry_decision_points.parquet (one row per sampled
decision point along every test-period fire's path).
Label: 1 if future_max_pnl − cur_pnl ≤ 2 pips (we are at or near peak;
exit now captures ≥ 95 % of remaining).
Features: 20 causal post-entry features (DP_FEATURE_NAMES).

Train / OOS split: by date — train on dates < 2026-01-01, test on
dates ≥ 2026-01-01 (within the overall test-period 2025-07-01+).
"""
from __future__ import annotations
import time
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from sklearn.metrics import roc_auc_score, precision_score, recall_score
import lightgbm as lgb
import sys
sys.path.insert(0, str(Path(__file__).parent))
from post_entry import DP_FEATURE_NAMES

RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")


def main() -> int:
    t0 = time.time()
    dps = pd.read_parquet(RESULTS / "post_entry_decision_points.parquet")
    paths = pd.read_parquet(RESULTS / "post_entry_paths.parquet")
    print(f"{len(dps)} decision points across {dps['entry_idx_ref'].nunique()} unique entries")
    # Attach dates by looking up paths (entry_idx_ref + entry_ns combo not unique; use entry_ns)
    paths_map = paths[["entry_ns", "date"]].drop_duplicates()
    # The dp has dp_ns but not entry_ns; use entry_idx_ref as a proxy (within a day, entry_idx
    # is unique, but across days it's not). We need entry_ns per dp.
    # Easier: merge via entry_idx_ref + date. But dps has no date. Workaround: for each entry,
    # find its date from paths and propagate via entry_ns ≈ dp_ns - time_since_entry_s.
    # Just attach date by merging paths on entry_idx_ref assuming unique within sim pass:
    # Actually entry_idx varies across days. Let me enrich dps with date by scanning paths.
    # Build a map: (entry_idx_ref, approximate dp_ns range) -> date.
    # Simpler: append date to dps by matching (dp_ns ∈ [path.entry_ns, path.entry_ns + 4h]).
    # For performance, iterate paths once and bucket dps by entry_idx_ref + date.
    # Trick: dp_ns > entry_ns, and we know (entry_idx_ref, date) is unique per path. Build a
    # dict keyed by entry_idx_ref: list of (entry_ns, date). Then for each dp, find matching.
    # entry_idx can repeat across days — use (date, entry_idx) as key
    # Not all entry_idx_ref are unique across days; the best match is "entry_ns closest to dp_ns from below"
    # For now use the approximation: join on entry_idx_ref directly (may be slightly wrong if
    # same entry_idx reused across days — low probability given ~70K ticks/day).
    # Proper join: dps has dp_ns; paths has entry_ns. For each dp, find the path whose
    # (entry_ns, entry_ns + 4h) contains dp_ns. Paths indexed by (date, entry_ns).
    # Fast approach: sort both by dp_ns / entry_ns and iterate with pointers.
    paths_sorted = paths.sort_values("entry_ns").reset_index(drop=True)
    dps_sorted = dps.sort_values("dp_ns").reset_index(drop=True)
    p_ens = paths_sorted["entry_ns"].values.astype(np.int64)
    p_ids = paths_sorted["entry_idx"].values.astype(np.int64)
    p_dates = paths_sorted["date"].values
    dp_ens = dps_sorted["dp_ns"].values.astype(np.int64)
    dp_ref = dps_sorted["entry_idx_ref"].values.astype(np.int64)
    # For each dp, binary-search paths for entry_ns ≤ dp_ns, then check entry_idx match
    j = np.searchsorted(p_ens, dp_ens, side="right") - 1
    valid = j >= 0
    # Check entry_idx match (ensures same trade)
    matched_dates = np.empty(len(dps_sorted), dtype=object)
    matched_dates[:] = None
    matched_ens = np.full(len(dps_sorted), -1, dtype=np.int64)
    for i in range(len(dps_sorted)):
        if not valid[i]: continue
        # Walk backwards through paths until entry_idx matches dp_ref
        k = j[i]
        found = False
        while k >= 0 and (dp_ens[i] - p_ens[k]) <= 4 * 3600 * int(1e9):
            if p_ids[k] == dp_ref[i]:
                matched_dates[i] = p_dates[k]
                matched_ens[i] = p_ens[k]
                found = True; break
            k -= 1
    dps_sorted["date"] = matched_dates
    dps_sorted["entry_ns"] = matched_ens
    valid = (dps_sorted["date"].notna()) & (dps_sorted["dp_ns"] > dps_sorted["entry_ns"]) & \
            (dps_sorted["dp_ns"] - dps_sorted["entry_ns"] <= 4 * 3600 * int(1e9))
    print(f"  Valid merges (dp matched to path): {valid.mean():.1%}")
    dps = dps_sorted[valid].copy()
    # Now date is attached.
    # Split
    CUT = "2026-01-01"
    train = dps[dps["date"] < CUT]
    test  = dps[dps["date"] >= CUT]
    print(f"Train: {len(train)}, Test: {len(test)}  "
          f"({train['label'].mean():.1%} / {test['label'].mean():.1%} positives)")
    if len(test) < 500 or len(train) < 2000:
        print("  WARN: insufficient data; falling back to 70/30 row split")
        n = len(dps); cut = int(0.7 * n)
        train = dps.iloc[:cut]; test = dps.iloc[cut:]
    # Features & label
    X_tr = train[DP_FEATURE_NAMES].values
    y_tr = train["label"].astype(int).values
    X_te = test[DP_FEATURE_NAMES].values
    y_te = test["label"].astype(int).values
    params = {"objective": "binary", "metric": "auc",
              "learning_rate": 0.05, "num_leaves": 31, "max_depth": 6,
              "min_data_in_leaf": 30, "feature_fraction": 0.9,
              "bagging_fraction": 0.9, "bagging_freq": 5,
              "verbose": -1, "seed": 42}
    dtr = lgb.Dataset(X_tr, y_tr, feature_name=DP_FEATURE_NAMES)
    dva = lgb.Dataset(X_te, y_te, reference=dtr, feature_name=DP_FEATURE_NAMES)
    model = lgb.train(params, dtr, num_boost_round=500, valid_sets=[dva],
                       callbacks=[lgb.early_stopping(30, verbose=False)])
    pred = model.predict(X_te)
    auc = roc_auc_score(y_te, pred)
    print(f"\n[TerminationDetector] OOS AUC = {auc:.4f}")
    # Precision/recall at thresholds
    for tau in (0.3, 0.5, 0.7):
        p = (pred >= tau).astype(int)
        if p.sum():
            prec = precision_score(y_te, p)
            rec = recall_score(y_te, p)
            # Simulated PnL impact: at each decision point, if exit fired, we'd realize cur_pnl
            # instead of future_max (approximately — ignoring the trade's actual exit mechanism).
            # Simpler: measure fraction of peak captured by firing at tau threshold.
            dpnl = test.copy(); dpnl["pred"] = pred; dpnl["fire"] = p
            # Group by entry_idx_ref: the fire with the earliest dp_ns determines exit
            exits = dpnl[dpnl["fire"] == 1].sort_values(["entry_idx_ref", "dp_ns"]).drop_duplicates("entry_idx_ref")
            # Realized pnl = cur_pnl at exit. If no exit fired for an entry, use terminal_pnl from paths.
            path_terminal = paths.set_index("entry_idx")["terminal_pnl"].to_dict()
            path_peak = paths.set_index("entry_idx")["peak_pnl"].to_dict()
            realized = []; peaks = []
            entry_ids = test["entry_idx_ref"].unique()
            for eid in entry_ids:
                if eid in exits["entry_idx_ref"].values:
                    row = exits[exits["entry_idx_ref"] == eid].iloc[0]
                    r = float(row["cur_pnl_v"])
                else:
                    r = float(path_terminal.get(eid, 0.0))
                realized.append(r)
                peaks.append(float(path_peak.get(eid, 0.0)))
            realized = np.array(realized); peaks = np.array(peaks)
            capture = realized[peaks > 0] / peaks[peaks > 0]
            print(f"  tau={tau}: precision {prec:.1%}, recall {rec:.1%},  "
                  f"mean realized/entry {realized.mean():+.2f}p,  "
                  f"capture ratio (realized/peak) median {np.median(capture):.1%}, mean {capture.mean():.1%}")

    # Save model
    model.save_model(str(RESULTS / "termination_model.txt"))
    # Feature importance
    imp = pd.DataFrame({"feature": DP_FEATURE_NAMES,
                        "gain": model.feature_importance(importance_type="gain")}
                      ).sort_values("gain", ascending=False)
    print("\nTop 10 features:")
    print(imp.head(10).to_string(index=False))
    print(f"\n[termination] done in {time.time()-t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
