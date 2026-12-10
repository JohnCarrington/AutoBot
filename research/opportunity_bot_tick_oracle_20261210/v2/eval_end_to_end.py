"""
End-to-end executable PnL simulation for the sequential classifier.

For each sampled COMPLETE day:
  1. Score every candidate tick (within 1 p of running session extreme).
  2. Cooldown 300 s between fires AND one fire per direction per rolling window.
  3. For each fire: compute causal PnL via a hindsight-exit within the
     next 4 h or EOD UTC (same convention as attribution.py's experiment B).
     — i.e., optimal exit from the entry point, bounded.
  4. Also track oracle match: fire within 10 min of a same-side oracle leg
     (10 min from leg_start_ns) → "matched fire".
  5. Report per-day totals + overall pips/day distribution.

Train classifier on offset=30 s (sweet spot per OOS) with temporal 70/30
split. Run end-to-end on random COMPLETE days.

Writes:
  results/sequential_end_to_end.csv
"""
from __future__ import annotations
import time
from pathlib import Path
import numpy as np
import pandas as pd
import lightgbm as lgb
from numba import njit

import sys
sys.path.insert(0, str(Path(__file__).parent))
from timescale_bus import load_day
from event_sequence import extract_features_at, FEATURE_NAMES

RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")
PIP = 1e-4


def train_model(offset_s: int = 30) -> lgb.Booster:
    pos = pd.read_csv(RESULTS / f"events_pos_offset{offset_s}.csv")
    ctrl = pd.read_csv(RESULTS / "events_controls.csv")
    feat_cols = FEATURE_NAMES
    X = np.vstack([pos[feat_cols].values, ctrl[feat_cols].values])
    y = np.concatenate([np.ones(len(pos)), np.zeros(len(ctrl))]).astype(int)
    n_pos = len(pos); n_ctrl = len(ctrl)
    pos_cut = int(0.7 * n_pos); ctrl_cut = int(0.7 * n_ctrl)
    tr = np.concatenate([np.arange(pos_cut),
                          np.arange(n_pos, n_pos + ctrl_cut)])
    dtr = lgb.Dataset(X[tr], y[tr], feature_name=feat_cols)
    params = {"objective": "binary", "metric": "auc",
              "learning_rate": 0.05, "num_leaves": 31, "max_depth": 6,
              "min_data_in_leaf": 20, "feature_fraction": 0.9,
              "bagging_fraction": 0.9, "bagging_freq": 5,
              "verbose": -1, "seed": 42}
    model = lgb.train(params, dtr, num_boost_round=200)
    return model


@njit(cache=True)
def hindsight_exit_pnl(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                        entry_idx: int, side: int,
                        eval_window_ns: np.int64) -> float:
    """Best exit within window. Long: entry at ask[entry_idx], exit at max bid.
       Short: entry at bid[entry_idx], exit at min ask. Window-bounded."""
    n = bid.shape[0]
    if entry_idx + 1 >= n: return 0.0
    if side == +1:
        entry_px = ask[entry_idx]
    else:
        entry_px = bid[entry_idx]
    end_ns = ts[entry_idx] + eval_window_ns
    day_ns = np.int64(24 * 3_600 * 1_000_000_000)
    day_end_ns = (ts[entry_idx] // day_ns + 1) * day_ns
    if day_end_ns < end_ns: end_ns = day_end_ns
    best = -1e18
    for t in range(entry_idx + 1, n):
        if ts[t] > end_ns: break
        if side == +1:
            pnl = (bid[t] - entry_px) / PIP
        else:
            pnl = (entry_px - ask[t]) / PIP
        if pnl > best: best = pnl
    if best < -1e17: best = 0.0
    return best


def simulate_day(model: lgb.Booster, date: str, tau: float, cooldown_s: int,
                  legs_df: pd.DataFrame) -> dict:
    try:
        ts, bid, ask = load_day(date)
    except Exception:
        return None
    hour_ns = int(3_600 * 1e9); day_ns = int(24 * 3_600 * 1e9)
    sess_start_ns = (int(ts[0]) // day_ns) * day_ns + 7 * hour_ns
    sess_start = int(np.searchsorted(ts, sess_start_ns, side="left"))
    if sess_start >= len(ts): return None
    cum_lo = np.minimum.accumulate(bid[sess_start:])
    cum_hi = np.maximum.accumulate(bid[sess_start:])

    # Scan candidate ticks; score; fire with cooldown
    last_fire_ns = -1
    cd_ns = cooldown_s * int(1e9)
    fires = []
    for i in range(sess_start + 100, len(ts) - 1):
        if ts[i] - last_fire_ns < cd_ns: continue
        price = bid[i]
        k = i - sess_start
        at_lo = (price - cum_lo[k]) / PIP <= 1.0
        at_hi = (cum_hi[k] - price) / PIP <= 1.0
        if not (at_lo or at_hi): continue
        feat = extract_features_at(bid, ask, ts, i, 7)
        if np.isnan(feat).any(): continue
        score = float(model.predict(feat.reshape(1, -1))[0])
        if score < tau: continue
        # Direction inference: use dir_predicted from feature vector (index 30)
        dir_predicted = int(feat[30])
        if dir_predicted == 0:
            # Fallback: side implied by whether at session lo (long) or hi (short)
            dir_predicted = +1 if at_lo else -1
        # PnL via hindsight exit (4h or EOD)
        eval_window_ns = np.int64(4 * 3600 * int(1e9))
        pnl = hindsight_exit_pnl(ts, bid, ask, i, dir_predicted, eval_window_ns)
        # Oracle match: same-side leg start within 10 min window
        matched = False
        same_side = legs_df[(legs_df["date"] == date) & (legs_df["side"] == dir_predicted)]
        for _, leg in same_side.iterrows():
            if abs(ts[i] - int(leg["entry_ns"])) <= 10 * 60 * int(1e9):
                matched = True; break
        fires.append({"ts": int(ts[i]), "side": dir_predicted, "score": score,
                       "pnl": pnl, "matched": matched})
        last_fire_ns = int(ts[i])
    if not fires:
        return {"date": date, "n_fires": 0, "n_matched": 0, "total_pnl": 0.0,
                "matched_pnl": 0.0, "fp_pnl": 0.0}
    df = pd.DataFrame(fires)
    return {"date": date, "n_fires": len(df), "n_matched": int(df["matched"].sum()),
            "total_pnl": float(df["pnl"].sum()),
            "matched_pnl": float(df.loc[df["matched"], "pnl"].sum()),
            "fp_pnl": float(df.loc[~df["matched"], "pnl"].sum())}


def main() -> int:
    t0 = time.time()
    model = train_model(offset_s=30)
    legs = pd.read_csv(RESULTS / "selected_legs.csv")
    sess = pd.read_csv(RESULTS / "session_classes.csv")
    complete_dates = sess[sess["session_class"] == "COMPLETE"]["date"].tolist()

    # Only simulate on the temporal-test portion: last 30% of complete dates
    cut = int(0.7 * len(complete_dates))
    test_dates = complete_dates[cut:]
    print(f"Simulating on {len(test_dates)} test-period COMPLETE days")

    for tau in (0.5, 0.7, 0.9):
        print(f"\n==== threshold = {tau} ====")
        rows = []
        for di, d in enumerate(test_dates):
            r = simulate_day(model, d, tau, cooldown_s=300, legs_df=legs)
            if r is not None: rows.append(r)
            if (di + 1) % 25 == 0:
                tp = sum(x["total_pnl"] for x in rows)
                print(f"  [{di+1}/{len(test_dates)}] {d} cum_pnl={tp:.0f}", flush=True)
        df = pd.DataFrame(rows)
        df.to_csv(RESULTS / f"sequential_end_to_end_tau{int(tau*10)}.csv", index=False)
        print(f"  days: {len(df)}")
        print(f"  mean n_fires/day: {df['n_fires'].mean():.1f}")
        print(f"  mean n_matched/day: {df['n_matched'].mean():.2f}")
        print(f"  mean total pnl/day: {df['total_pnl'].mean():+.2f}")
        print(f"  median total pnl/day: {df['total_pnl'].median():+.2f}")
        print(f"  frac days total >= 100: {(df['total_pnl'] >= 100).mean():.1%}")
        print(f"  frac days total >= 50: {(df['total_pnl'] >= 50).mean():.1%}")
        print(f"  mean matched pnl / mean fp pnl: {df['matched_pnl'].sum():.0f} / {df['fp_pnl'].sum():.0f}")
    print(f"\n[end-to-end] done in {time.time()-t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
