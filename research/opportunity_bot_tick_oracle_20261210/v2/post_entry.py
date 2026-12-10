"""
Post-entry profit profile for every entry-classifier fire.

For each fire (entry_tick, side) in the test-period COMPLETE days,
record the full tick-level price path up to 4 h or EOD. Extract:

  peak_pnl_pip             — maximum unrealized profit (long: bid - entry_ask;
                              short: entry_bid - ask)
  time_to_peak_s           — seconds from entry to peak
  mae_pip                  — maximum adverse excursion
  time_to_mae_s            — seconds from entry to MAE
  drawdown_from_peak_pip   — how much profit surrendered after peak
  terminal_pnl_pip         — pnl at 4h horizon (close-at-market)
  terminal_pattern         — string label describing trajectory shape
  n_retrace_from_peak      — number of ≥3p retracements from running peak

Labels per-tick for TerminationDetector training:
  for each tick t post-entry, compute:
    exit_now_pnl = pnl at t
    future_max_pnl = max pnl from t to end of 4h window
    label = 1 if future_max_pnl - exit_now_pnl ≤ 2 pips  (should exit)
          = 0 otherwise  (should hold)

Also records event-sequence features at each decision-point tick so the
TerminationDetector can be trained.

Writes:
  results/post_entry_paths.parquet       per-fire summary
  results/post_entry_decision_points.parquet   per (fire, decision tick) with
                                              features + label
"""
from __future__ import annotations
import time
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from numba import njit
import lightgbm as lgb

import sys
sys.path.insert(0, str(Path(__file__).parent))
from timescale_bus import load_day
from event_sequence import extract_features_at, FEATURE_NAMES

RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")
PIP = 1e-4


def train_entry_model(offset_s: int = 30) -> lgb.Booster:
    """Re-train entry classifier on temporal-train portion (date < cut)."""
    pos = pd.read_csv(RESULTS / f"events_pos_offset{offset_s}.csv")
    ctrl = pd.read_csv(RESULTS / "events_controls.csv")
    legs = pd.read_csv(RESULTS / "selected_legs.csv")
    legs = legs[legs["pnl_pip"] >= 20].reset_index(drop=True)
    # Attach dates
    dates_pos = []
    for d in sorted(legs["date"].unique()):
        n = int((legs["date"] == d).sum())
        dates_pos.extend([d] * n)
    pos = pos.copy()
    pos["date"] = dates_pos[:len(pos)]
    uniq = sorted(legs["date"].unique())
    c_dates = []
    for d in uniq: c_dates.extend([d] * 20)
    ctrl = ctrl.copy()
    ctrl["date"] = c_dates[:len(ctrl)]
    CUT = "2025-07-01"
    train_pos = pos[pos["date"] < CUT]
    train_ctrl = ctrl[ctrl["date"] < CUT]
    X = np.vstack([train_pos[FEATURE_NAMES].values, train_ctrl[FEATURE_NAMES].values])
    y = np.concatenate([np.ones(len(train_pos)), np.zeros(len(train_ctrl))]).astype(int)
    params = {"objective": "binary", "metric": "auc",
              "learning_rate": 0.05, "num_leaves": 31, "max_depth": 6,
              "min_data_in_leaf": 20, "feature_fraction": 0.9,
              "bagging_fraction": 0.9, "bagging_freq": 5,
              "verbose": -1, "seed": 42}
    dtr = lgb.Dataset(X, y, feature_name=FEATURE_NAMES)
    return lgb.train(params, dtr, num_boost_round=200)


@njit(cache=True)
def path_metrics(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                  entry_idx: int, side: int, eval_window_ns: np.int64,
                  entry_px: float):
    """Compute peak_pnl, time_to_peak, mae, time_to_mae, terminal_pnl,
       drawdown_from_peak, n_retrace_from_peak."""
    n = bid.shape[0]
    end_ns = ts[entry_idx] + eval_window_ns
    day_ns = np.int64(24 * 3_600 * 1_000_000_000)
    day_end_ns = (ts[entry_idx] // day_ns + 1) * day_ns
    if day_end_ns < end_ns: end_ns = day_end_ns
    peak = -1e18; peak_idx = entry_idx + 1
    mae = 0.0; mae_idx = entry_idx + 1
    retrace_count = 0
    running_peak = -1e18
    last_tick_in_window = entry_idx + 1
    retrace_active = False
    retrace_low_profit = 0.0
    for t in range(entry_idx + 1, n):
        if ts[t] > end_ns: break
        last_tick_in_window = t
        if side == +1:
            pnl = (bid[t] - entry_px) / PIP
        else:
            pnl = (entry_px - ask[t]) / PIP
        if pnl > peak:
            peak = pnl; peak_idx = t
        # MAE = minimum PnL
        adverse = -pnl  # how much we're DOWN (positive if pnl negative)
        if adverse > mae:
            mae = adverse; mae_idx = t
        # Running-peak tracking + retrace detection
        if pnl > running_peak:
            running_peak = pnl
            if retrace_active and (running_peak - retrace_low_profit) >= 1.0:
                # New peak after a retrace → the retrace "completed"
                retrace_active = False
        else:
            # pnl < running_peak
            if not retrace_active and (running_peak - pnl) >= 3.0:
                retrace_active = True
                retrace_low_profit = pnl
                retrace_count += 1
            elif retrace_active and pnl < retrace_low_profit:
                retrace_low_profit = pnl
    # Terminal PnL
    if last_tick_in_window >= n: last_tick_in_window = n - 1
    if side == +1:
        terminal = (bid[last_tick_in_window] - entry_px) / PIP
    else:
        terminal = (entry_px - ask[last_tick_in_window]) / PIP
    drawdown = peak - terminal if peak > 0 else 0.0
    time_to_peak_s = (ts[peak_idx] - ts[entry_idx]) / 1e9
    time_to_mae_s = (ts[mae_idx] - ts[entry_idx]) / 1e9
    return peak, time_to_peak_s, mae, time_to_mae_s, terminal, drawdown, retrace_count, last_tick_in_window


@njit(cache=True)
def extract_decision_point_features(bid: np.ndarray, ask: np.ndarray, ts: np.ndarray,
                                      entry_idx: int, side: int, dp_idx: int,
                                      entry_px: float, w_ns: np.int64):
    """Features computed causally at decision point dp_idx (post-entry).
       Returns array of 20 features. All observable at dp_idx."""
    out = np.zeros(20, dtype=np.float64)
    if dp_idx <= entry_idx: return out
    # Current unrealized pnl
    if side == +1:
        cur_pnl = (bid[dp_idx] - entry_px) / PIP
    else:
        cur_pnl = (entry_px - ask[dp_idx]) / PIP
    # Walk entry → dp_idx to compute running stats
    peak_so_far = -1e18; peak_idx = entry_idx + 1
    mae_so_far = 0.0
    retrace_count = 0
    running_peak = -1e18
    retrace_active = False; retrace_low = 0.0
    for t in range(entry_idx + 1, dp_idx + 1):
        if side == +1: pnl = (bid[t] - entry_px) / PIP
        else: pnl = (entry_px - ask[t]) / PIP
        if pnl > peak_so_far: peak_so_far = pnl; peak_idx = t
        if -pnl > mae_so_far: mae_so_far = -pnl
        if pnl > running_peak:
            running_peak = pnl
            if retrace_active and (running_peak - retrace_low) >= 1.0:
                retrace_active = False
        else:
            if not retrace_active and (running_peak - pnl) >= 3.0:
                retrace_active = True; retrace_low = pnl; retrace_count += 1
            elif retrace_active and pnl < retrace_low:
                retrace_low = pnl
    time_since_entry_s = (ts[dp_idx] - ts[entry_idx]) / 1e9
    time_since_peak_s = (ts[dp_idx] - ts[peak_idx]) / 1e9 if peak_idx > entry_idx else 0.0
    drawdown_from_peak = (peak_so_far - cur_pnl) if peak_so_far > -1e17 else 0.0
    # Recent dynamics: pnl change in last 30s
    cutoff = ts[dp_idx] - np.int64(30 * 1_000_000_000)
    k = dp_idx - 1
    while k > entry_idx and ts[k - 1] >= cutoff:
        k -= 1
    if side == +1:
        pnl_30s_ago = (bid[k] - entry_px) / PIP
    else:
        pnl_30s_ago = (entry_px - ask[k]) / PIP
    pnl_delta_30s = cur_pnl - pnl_30s_ago
    # Bid range in last 60s
    cutoff = ts[dp_idx] - np.int64(60 * 1_000_000_000)
    k = dp_idx - 1; lo60 = bid[dp_idx]; hi60 = bid[dp_idx]
    while k > entry_idx and ts[k - 1] >= cutoff:
        if bid[k] < lo60: lo60 = bid[k]
        if bid[k] > hi60: hi60 = bid[k]
        k -= 1
    range_60 = (hi60 - lo60) / PIP
    # Dominance in last 60s
    cutoff = ts[dp_idx] - np.int64(60 * 1_000_000_000)
    k = dp_idx - 1; up = 0; dn = 0
    while k > entry_idx and ts[k - 1] >= cutoff:
        d = bid[k] - bid[k - 1]
        if d > 0: up += 1
        elif d < 0: dn += 1
        k -= 1
    dom_60 = (up - dn) / max(1, up + dn)
    # Side-aligned dominance: + if favorable to our position
    dom_aligned = dom_60 * side
    out[0] = cur_pnl
    out[1] = peak_so_far
    out[2] = mae_so_far
    out[3] = drawdown_from_peak
    out[4] = time_since_entry_s
    out[5] = time_since_peak_s
    out[6] = retrace_count
    out[7] = pnl_delta_30s
    out[8] = range_60
    out[9] = dom_aligned
    out[10] = cur_pnl / max(1.0, peak_so_far) if peak_so_far > 0 else 0.0  # retention ratio
    out[11] = drawdown_from_peak / max(1.0, peak_so_far) if peak_so_far > 0 else 0.0
    out[12] = 1.0 if cur_pnl < 0 else 0.0  # currently losing
    out[13] = 1.0 if peak_so_far > 0 else 0.0  # ever profitable
    out[14] = cur_pnl - mae_so_far * (-1)  # cur_pnl + mae (how far above worst)
    out[15] = pnl_delta_30s / 30.0 * side  # signed velocity per second
    out[16] = peak_so_far - cur_pnl  # abs drawdown from peak (same as #3)
    out[17] = time_since_peak_s / max(1.0, time_since_entry_s)  # fraction of trade in post-peak state
    out[18] = retrace_count / max(1.0, time_since_entry_s / 60.0)  # retraces per minute
    out[19] = 1.0 if side == +1 else -1.0
    return out


DP_FEATURE_NAMES = [
    "cur_pnl", "peak_so_far", "mae_so_far", "drawdown_from_peak",
    "time_since_entry_s", "time_since_peak_s", "retrace_count",
    "pnl_delta_30s", "range_60", "dom_aligned",
    "retention_ratio", "drawdown_ratio", "currently_losing", "ever_profitable",
    "cur_plus_mae", "signed_velocity_s", "abs_dd_peak", "frac_in_post_peak",
    "retraces_per_min", "side",
]


def classify_terminal_pattern(peak: float, time_to_peak_s: float,
                                terminal: float, drawdown: float,
                                retrace_count: int) -> str:
    """Rough 7-category labelling per the operator's list."""
    if peak < 5:
        return "FAILED"  # no meaningful profit
    if drawdown < 3 and terminal > peak * 0.9:
        return "SUSTAINED"
    if retrace_count >= 1 and terminal > peak * 0.7:
        return "HEALTHY_RETRACE_RESUMPTION"
    if retrace_count >= 2 and terminal < peak * 0.3:
        return "PROGRESSIVE_EXHAUSTION"
    if peak > 10 and terminal < 0:
        return "TERMINAL_REVERSAL"
    if drawdown > peak * 0.5 and terminal > peak * 0.5:
        return "CONSOL_CONTINUE"
    return "MIXED"


def run_for_test_period(entry_model: lgb.Booster, tau: float = 0.5,
                         cooldown_s: int = 300,
                         max_days: int | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    sess = pd.read_csv(RESULTS / "session_classes.csv")
    complete_dates = sess[sess["session_class"] == "COMPLETE"]["date"].tolist()
    # Test period: date >= 2025-07-01
    CUT = "2025-07-01"
    test_dates = [d for d in complete_dates if d >= CUT]
    if max_days: test_dates = test_dates[:max_days]
    print(f"Running on {len(test_dates)} test-period COMPLETE days", flush=True)
    paths = []
    dps = []
    eval_window_ns = np.int64(4 * 3600 * 1_000_000_000)
    for di, d in enumerate(test_dates):
        try:
            ts, bid, ask = load_day(d)
        except Exception:
            continue
        hour_ns = int(3_600 * 1e9); day_ns = int(24 * 3_600 * 1e9)
        sess_start_ns = (int(ts[0]) // day_ns) * day_ns + 7 * hour_ns
        sess_start = int(np.searchsorted(ts, sess_start_ns, side="left"))
        if sess_start >= len(ts): continue
        cum_lo = np.minimum.accumulate(bid[sess_start:])
        cum_hi = np.maximum.accumulate(bid[sess_start:])
        last_fire_ns = -10**18
        for i in range(sess_start + 100, len(ts) - 1):
            if ts[i] - last_fire_ns < cooldown_s * int(1e9): continue
            price = bid[i]
            k = i - sess_start
            at_lo = (price - cum_lo[k]) / PIP <= 1.0
            at_hi = (cum_hi[k] - price) / PIP <= 1.0
            if not (at_lo or at_hi): continue
            feat = extract_features_at(bid, ask, ts, i, 7)
            if np.isnan(feat).any(): continue
            score = float(entry_model.predict(feat.reshape(1, -1))[0])
            if score < tau: continue
            # Direction
            dir_pred = int(feat[30])
            if dir_pred == 0:
                dir_pred = +1 if at_lo else -1
            entry_idx = i
            entry_px = ask[entry_idx] if dir_pred == +1 else bid[entry_idx]
            # Path metrics
            peak, ttpk, mae, ttmae, terminal, drawdown, nretrace, last_idx = path_metrics(
                ts, bid, ask, entry_idx, dir_pred, eval_window_ns, entry_px)
            pattern = classify_terminal_pattern(peak, ttpk, terminal, drawdown, nretrace)
            paths.append({"date": d, "entry_idx": entry_idx, "entry_ns": int(ts[entry_idx]),
                           "side": dir_pred, "entry_px": entry_px, "score": score,
                           "peak_pnl": peak, "time_to_peak_s": ttpk, "mae": mae,
                           "time_to_mae_s": ttmae, "terminal_pnl": terminal,
                           "drawdown_from_peak": drawdown, "n_retrace": nretrace,
                           "last_tick_idx": last_idx, "pattern": pattern})
            # Decision-point sampling: every 30s post-entry up to last_tick_idx
            step_ns = int(30 * 1e9)
            next_dp_ns = int(ts[entry_idx]) + step_ns
            for dp in range(entry_idx + 1, last_idx + 1):
                if ts[dp] < next_dp_ns: continue
                next_dp_ns += step_ns
                # Features at dp
                df = extract_decision_point_features(bid, ask, ts, entry_idx, dir_pred, dp, entry_px, eval_window_ns)
                # Label: future max pnl - current pnl ≤ 2 pips → exit
                cur = df[0]
                future_max = -1e18
                for t2 in range(dp, last_idx + 1):
                    if dir_pred == +1: pnl = (bid[t2] - entry_px) / PIP
                    else: pnl = (entry_px - ask[t2]) / PIP
                    if pnl > future_max: future_max = pnl
                label = 1 if (future_max - cur) <= 2.0 else 0
                dps.append(np.concatenate([df, [label, cur, future_max, int(ts[dp]), entry_idx]]))
            last_fire_ns = int(ts[i])
        if (di + 1) % 25 == 0:
            print(f"  [{di+1}/{len(test_dates)}] {d} paths_so_far={len(paths)} dps_so_far={len(dps)}",
                  flush=True)
    paths_df = pd.DataFrame(paths)
    if dps:
        dps_df = pd.DataFrame(np.vstack(dps),
                               columns=DP_FEATURE_NAMES + ["label", "cur_pnl_v", "future_max_v",
                                                            "dp_ns", "entry_idx_ref"])
    else:
        dps_df = pd.DataFrame(columns=DP_FEATURE_NAMES + ["label", "cur_pnl_v", "future_max_v",
                                                            "dp_ns", "entry_idx_ref"])
    return paths_df, dps_df


def main() -> int:
    t0 = time.time()
    print("Training entry model on train period (date < 2025-07-01)…", flush=True)
    entry_model = train_entry_model(offset_s=30)
    print(f"Entry model ready ({time.time()-t0:.1f}s)")

    paths_df, dps_df = run_for_test_period(entry_model, tau=0.5, cooldown_s=300)
    print(f"\nFires: {len(paths_df)}; decision points: {len(dps_df)}")
    paths_df.to_parquet(RESULTS / "post_entry_paths.parquet")
    dps_df.to_parquet(RESULTS / "post_entry_decision_points.parquet")

    # Summary
    print("\n=== PATH SUMMARY ===")
    print(paths_df[["peak_pnl", "time_to_peak_s", "mae", "terminal_pnl", "drawdown_from_peak",
                      "n_retrace"]].describe().round(1).to_string())
    print("\n=== terminal_pattern distribution ===")
    print(paths_df["pattern"].value_counts().to_string())
    print(f"\nMean peak profit per fire: {paths_df['peak_pnl'].mean():.1f} pips")
    print(f"Mean terminal profit per fire: {paths_df['terminal_pnl'].mean():.1f} pips")
    print(f"Capture ratio (terminal / peak) if peak > 0: "
          f"{(paths_df[paths_df['peak_pnl']>0]['terminal_pnl'] / paths_df[paths_df['peak_pnl']>0]['peak_pnl']).mean():.1%}")
    print(f"\n[done in {time.time()-t0:.1f}s]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
