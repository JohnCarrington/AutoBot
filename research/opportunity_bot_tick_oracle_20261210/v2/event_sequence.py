"""
Event-sequence feature extractor.

At each tick, publish a feature vector summarising the SEQUENCE of events
that preceded this tick. Features capture the eight patterns the operator
asked us to investigate:

  1 successive directional extensions
  2 changes in directional efficiency over time
  3 failed attempts to establish new extremes
  4 changes in retracement magnitude and duration
  5 recovery speed following retracements
  6 repeated structural tests and their outcomes
  7 changes in directional dominance
  8 the ordering, duration and interaction of the above

Events emitted by the tick-stream state machine (all per-tick, no look-ahead):

  E_NEW_EXTREME_60  — bid made a new 60-s extreme (direction = side of extreme)
  E_NEW_EXTREME_300 — same for 300-s
  E_NEW_SESSION     — new session extreme
  E_FAILED_BREAK    — bid came within 1 p of the 60-s extreme but did not exceed
                       over the following ≤ 10 s (resolved retrospectively but
                       NOT using any tick after the decision point)
  E_RETRACE_START   — after reaching a 60-s extreme, price moved ≥ 3 p the
                       opposite way
  E_RETRACE_END     — retracement ended (price bounced back or fresh extreme)
  E_DOMINANCE_FLIP  — direction of 60-s mean move flipped vs direction of 300-s
                       mean move

(We do NOT implement "repeated structural tests" with StructureMap pivots here
 because pivots have 15-min confirmation lag; instead we rely on 60-s extremes
 as structural proxies. This is a research shortcut, acknowledged.)

For each DECISION POINT (tick), the feature vector summarises the last
60-s / 300-s / 900-s windows of events:

  count of each event type (per direction)
  time since most recent event of each type
  magnitude of most recent retracement
  duration of most recent retracement
  cumulative efficiency = (bid_end - bid_start) / sum(|bid_delta|)
  dominance_ratio_60 = (up-ticks - down-ticks) / total in last 60s
  dominance_ratio_300 = same for 300s

The feature vector has fixed shape so it can feed LightGBM directly.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from numba import njit
from pathlib import Path
import sys, time

sys.path.insert(0, str(Path(__file__).parent))
from timescale_bus import load_day

PIP = 1e-4
CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")

# Feature column names (also used for LightGBM feature_names)
FEATURE_NAMES = [
    # 60-s window
    "cnt_ext60_up_60",  "cnt_ext60_dn_60",
    "cnt_ext300_up_60", "cnt_ext300_dn_60",
    "cnt_sess_up_60",   "cnt_sess_dn_60",
    "cnt_fail_up_60",   "cnt_fail_dn_60",
    "cnt_retrace_60",
    "cnt_domflip_60",
    "t_since_ext60",
    "t_since_ext300",
    "t_since_retrace_start",
    "t_since_retrace_end",
    "t_since_domflip",
    "last_retrace_mag_pip",
    "last_retrace_dur_s",
    "efficiency_60",
    "efficiency_300",
    "dominance_60",
    "dominance_300",
    "n_ticks_60",
    "n_ticks_300",
    # 300-s window
    "cnt_ext60_up_300",  "cnt_ext60_dn_300",
    "cnt_fail_up_300",   "cnt_fail_dn_300",
    "cnt_retrace_300",
    # Signed-direction features (positive = up direction has more events)
    "net_ext60_60",      # up-dn in 60s
    "net_ext60_300",
    "dir_predicted",     # +1 if more down events (upcoming long), -1 if more up events
    "range_60_pip",
    "range_300_pip",
    "range_session_pip",
    "sess_lo_dist_pip",  # price - sess_lo
    "sess_hi_dist_pip",
    "ticks_since_session_extreme",
]
N_FEATURES = len(FEATURE_NAMES)


@njit(cache=True)
def extract_features_at(bid: np.ndarray, ask: np.ndarray, ts: np.ndarray,
                         idx: int, session_start_h: int) -> np.ndarray:
    """Compute the feature vector at tick `idx`. No look-ahead: uses only
       ticks ≤ idx."""
    out = np.full(N_FEATURES, np.nan, dtype=np.float64)
    n = bid.shape[0]
    if idx < 100: return out  # too little history
    day_ns = np.int64(24 * 3_600 * 1_000_000_000)
    hour_ns = np.int64(3_600 * 1_000_000_000)
    w60 = np.int64(60 * 1_000_000_000)
    w300 = np.int64(300 * 1_000_000_000)
    now_ns = ts[idx]

    # Walk the 300-s window, build state as we go.
    # We'll detect events online, tallying counts for 60s and 300s separately.
    # For each tick j in the window, we need to know the running 60-s extreme
    # LEADING UP TO j — a state machine.

    # Step A: find window start indices
    start_300 = idx
    while start_300 > 0 and ts[start_300 - 1] >= now_ns - w300:
        start_300 -= 1
    start_60 = idx
    while start_60 > 0 and ts[start_60 - 1] >= now_ns - w60:
        start_60 -= 1
    # Session start
    day_start_ns = (now_ns // day_ns) * day_ns
    sess_ns = day_start_ns + session_start_h * hour_ns
    sess_start = idx
    while sess_start > 0 and ts[sess_start - 1] >= sess_ns:
        sess_start -= 1
    # If before session: use day start
    if sess_start >= idx:
        sess_start = 0

    # Session extremes and ticks since latest
    sess_lo = bid[sess_start]; sess_hi = bid[sess_start]
    sess_lo_idx = sess_start; sess_hi_idx = sess_start
    for j in range(sess_start + 1, idx + 1):
        if bid[j] < sess_lo:
            sess_lo = bid[j]; sess_lo_idx = j
        if bid[j] > sess_hi:
            sess_hi = bid[j]; sess_hi_idx = j

    # Walk 300-s window; detect events and track 60-s rolling extreme
    # We'll keep a simple state:
    #   state_dir: current micro-trend direction (+1 if last extreme was HI, -1 if LO)
    #   peak_bid / trough_bid: current peak/trough of ongoing move
    #   in_retrace: whether we're in a retracement
    #   retrace_start_bid / retrace_start_ns: ...
    #   last_retrace_mag / last_retrace_dur: finalized last retrace
    cnt_ext60_up_60 = 0; cnt_ext60_dn_60 = 0
    cnt_ext60_up_300 = 0; cnt_ext60_dn_300 = 0
    cnt_ext300_up_60 = 0; cnt_ext300_dn_60 = 0
    cnt_sess_up_60 = 0; cnt_sess_dn_60 = 0
    cnt_fail_up_60 = 0; cnt_fail_dn_60 = 0
    cnt_fail_up_300 = 0; cnt_fail_dn_300 = 0
    cnt_retrace_60 = 0; cnt_retrace_300 = 0
    cnt_domflip_60 = 0

    last_ext60_ns = -1
    last_ext300_ns = -1
    last_retrace_start_ns = -1
    last_retrace_end_ns = -1
    last_domflip_ns = -1
    last_retrace_mag = 0.0
    last_retrace_dur = 0.0

    # Rolling 60-s extreme (updated as we walk)
    rolling60_hi = bid[start_300]
    rolling60_lo = bid[start_300]
    rolling60_hi_ns = ts[start_300]
    rolling60_lo_ns = ts[start_300]

    # For failed-break: track approach to extreme but no exceed within ~10s
    near_hi_at = -1; near_hi_bid = 0.0
    near_lo_at = -1; near_lo_bid = 0.0
    fail_window_ns = np.int64(10 * 1_000_000_000)

    # Retracement tracking
    current_dir = 0  # +1 last extreme was high, -1 last extreme was low
    last_extreme_bid = bid[start_300]
    last_extreme_ns = ts[start_300]
    in_retrace = False
    retrace_start_bid = 0.0
    retrace_start_ns = 0

    # Walk
    for j in range(start_300 + 1, idx + 1):
        b = bid[j]; t = ts[j]
        in_60 = (t >= now_ns - w60)
        # Age-out rolling60 extremes
        if t - rolling60_hi_ns > w60:
            # Recompute from scratch within last 60s before j
            rh = -1e9; rh_ns = t
            k = j
            while k > 0 and t - ts[k - 1] <= w60:
                k -= 1
            for kk in range(k, j):
                if bid[kk] > rh:
                    rh = bid[kk]; rh_ns = ts[kk]
            rolling60_hi = rh; rolling60_hi_ns = rh_ns
        if t - rolling60_lo_ns > w60:
            rl = 1e9; rl_ns = t
            k = j
            while k > 0 and t - ts[k - 1] <= w60:
                k -= 1
            for kk in range(k, j):
                if bid[kk] < rl:
                    rl = bid[kk]; rl_ns = ts[kk]
            rolling60_lo = rl; rolling60_lo_ns = rl_ns
        # New 60-s highs / lows
        if b > rolling60_hi:
            rolling60_hi = b; rolling60_hi_ns = t
            cnt_ext60_up_300 += 1
            if in_60: cnt_ext60_up_60 += 1
            last_ext60_ns = t
            # Update retrace state
            if current_dir == +1:
                # extending up, nothing new
                last_extreme_bid = b; last_extreme_ns = t
                if in_retrace:
                    # Retrace ended by new extreme
                    last_retrace_mag = (last_extreme_bid - retrace_start_bid) / PIP
                    last_retrace_dur = (t - retrace_start_ns) / 1e9
                    last_retrace_end_ns = t
                    in_retrace = False
            else:
                current_dir = +1
                last_extreme_bid = b; last_extreme_ns = t
                in_retrace = False
        if b < rolling60_lo:
            rolling60_lo = b; rolling60_lo_ns = t
            cnt_ext60_dn_300 += 1
            if in_60: cnt_ext60_dn_60 += 1
            last_ext60_ns = t
            if current_dir == -1:
                last_extreme_bid = b; last_extreme_ns = t
                if in_retrace:
                    last_retrace_mag = (retrace_start_bid - last_extreme_bid) / PIP
                    last_retrace_dur = (t - retrace_start_ns) / 1e9
                    last_retrace_end_ns = t
                    in_retrace = False
            else:
                current_dir = -1
                last_extreme_bid = b; last_extreme_ns = t
                in_retrace = False
        # Detect retracement start
        if not in_retrace and current_dir != 0:
            if current_dir == +1 and (last_extreme_bid - b) / PIP >= 3.0:
                in_retrace = True
                retrace_start_bid = last_extreme_bid
                retrace_start_ns = last_extreme_ns
                last_retrace_start_ns = t
                if in_60: cnt_retrace_60 += 1
                cnt_retrace_300 += 1
            elif current_dir == -1 and (b - last_extreme_bid) / PIP >= 3.0:
                in_retrace = True
                retrace_start_bid = last_extreme_bid
                retrace_start_ns = last_extreme_ns
                last_retrace_start_ns = t
                if in_60: cnt_retrace_60 += 1
                cnt_retrace_300 += 1
        # Session extremes
        if b < sess_lo:
            sess_lo = b
            if in_60: cnt_sess_dn_60 += 1
        if b > sess_hi:
            sess_hi = b
            if in_60: cnt_sess_up_60 += 1
        # Failed break detection — approach within 1p of rolling60 extreme but don't exceed within fail_window
        if near_hi_at > 0 and (t - ts[near_hi_at] > fail_window_ns):
            # If we never exceeded rolling60_hi (near_hi_bid was within 1p but didn't surpass)
            if b <= rolling60_hi and near_hi_bid <= rolling60_hi:
                # failed break
                if in_60: cnt_fail_up_60 += 1
                cnt_fail_up_300 += 1
            near_hi_at = -1
        if near_lo_at > 0 and (t - ts[near_lo_at] > fail_window_ns):
            if b >= rolling60_lo and near_lo_bid >= rolling60_lo:
                if in_60: cnt_fail_dn_60 += 1
                cnt_fail_dn_300 += 1
            near_lo_at = -1
        if rolling60_hi - b <= 1.0 * PIP and near_hi_at < 0:
            near_hi_at = j; near_hi_bid = b
        if b - rolling60_lo <= 1.0 * PIP and near_lo_at < 0:
            near_lo_at = j; near_lo_bid = b

    # Efficiency: net move over sum of absolute bid deltas (60s and 300s)
    net_60 = bid[idx] - bid[start_60]
    abs_sum_60 = 0.0
    up_60 = 0; dn_60 = 0; n60 = 0
    for j in range(start_60 + 1, idx + 1):
        d = bid[j] - bid[j - 1]
        abs_sum_60 += abs(d)
        if d > 0: up_60 += 1
        elif d < 0: dn_60 += 1
        n60 += 1
    eff_60 = (net_60 / abs_sum_60) if abs_sum_60 > 1e-12 else 0.0
    dom_60 = ((up_60 - dn_60) / max(1, n60))
    net_300 = bid[idx] - bid[start_300]
    abs_sum_300 = 0.0
    up_300 = 0; dn_300 = 0; n300 = 0
    for j in range(start_300 + 1, idx + 1):
        d = bid[j] - bid[j - 1]
        abs_sum_300 += abs(d)
        if d > 0: up_300 += 1
        elif d < 0: dn_300 += 1
        n300 += 1
    eff_300 = (net_300 / abs_sum_300) if abs_sum_300 > 1e-12 else 0.0
    dom_300 = ((up_300 - dn_300) / max(1, n300))
    # Dominance flip detection
    if (dom_60 > 0 and dom_300 < 0) or (dom_60 < 0 and dom_300 > 0):
        cnt_domflip_60 = 1
        last_domflip_ns = now_ns

    # Ranges
    range_60 = 0.0; range_300 = 0.0
    hi60 = -1e9; lo60 = 1e9
    hi300 = -1e9; lo300 = 1e9
    for j in range(start_60, idx + 1):
        if bid[j] > hi60: hi60 = bid[j]
        if bid[j] < lo60: lo60 = bid[j]
    range_60 = (hi60 - lo60) / PIP
    for j in range(start_300, idx + 1):
        if bid[j] > hi300: hi300 = bid[j]
        if bid[j] < lo300: lo300 = bid[j]
    range_300 = (hi300 - lo300) / PIP
    range_session = (sess_hi - sess_lo) / PIP

    # Ticks since the most recent session extreme (lo or hi)
    latest_extreme_idx = max(sess_lo_idx, sess_hi_idx)
    ticks_since_sess = idx - latest_extreme_idx

    # Fill output
    out[0]  = cnt_ext60_up_60
    out[1]  = cnt_ext60_dn_60
    out[2]  = cnt_ext300_up_60
    out[3]  = cnt_ext300_dn_60
    out[4]  = cnt_sess_up_60
    out[5]  = cnt_sess_dn_60
    out[6]  = cnt_fail_up_60
    out[7]  = cnt_fail_dn_60
    out[8]  = cnt_retrace_60
    out[9]  = cnt_domflip_60
    out[10] = (now_ns - last_ext60_ns) / 1e9 if last_ext60_ns > 0 else 999.0
    out[11] = (now_ns - last_ext300_ns) / 1e9 if last_ext300_ns > 0 else 999.0
    out[12] = (now_ns - last_retrace_start_ns) / 1e9 if last_retrace_start_ns > 0 else 999.0
    out[13] = (now_ns - last_retrace_end_ns) / 1e9 if last_retrace_end_ns > 0 else 999.0
    out[14] = (now_ns - last_domflip_ns) / 1e9 if last_domflip_ns > 0 else 999.0
    out[15] = last_retrace_mag
    out[16] = last_retrace_dur
    out[17] = eff_60
    out[18] = eff_300
    out[19] = dom_60
    out[20] = dom_300
    out[21] = n60
    out[22] = n300
    out[23] = cnt_ext60_up_300
    out[24] = cnt_ext60_dn_300
    out[25] = cnt_fail_up_300
    out[26] = cnt_fail_dn_300
    out[27] = cnt_retrace_300
    out[28] = cnt_ext60_up_60 - cnt_ext60_dn_60
    out[29] = cnt_ext60_up_300 - cnt_ext60_dn_300
    # Predicted direction: if 300s has been down-dominated (bid dropping), upcoming long
    out[30] = +1.0 if net_300 < 0 else (-1.0 if net_300 > 0 else 0.0)
    out[31] = range_60
    out[32] = range_300
    out[33] = range_session
    out[34] = (bid[idx] - sess_lo) / PIP
    out[35] = (sess_hi - bid[idx]) / PIP
    out[36] = ticks_since_sess
    return out


# ---------------------------------------------------------------------
# Sampling + evaluation
# ---------------------------------------------------------------------

def sample_positives_and_controls(n_controls_per_day: int = 20,
                                    multi_point_offsets_s: list[int] = None
                                   ) -> tuple[pd.DataFrame, list[pd.DataFrame]]:
    """For each oracle leg, build feature vectors at decision points OFFSET s
       into the developing movement (0 = leg start; 15 s = 15 s later, etc.).

       Returns:
         pos_df_list: one DataFrame per offset, each row = positive sample.
         ctrl_df: control samples (matched to similar initial conditions).
    """
    if multi_point_offsets_s is None:
        multi_point_offsets_s = [0, 15, 30, 60, 120]

    legs = pd.read_csv(RESULTS / "selected_legs.csv")
    # Only use legs with pnl >= 20p to focus on 'real' legs (skip micro-legs)
    legs = legs[legs["pnl_pip"] >= 20].reset_index(drop=True)
    dates = sorted(legs["date"].unique())
    rng = np.random.default_rng(42)

    pos_lists = [[] for _ in multi_point_offsets_s]
    ctrl_list = []

    for di, d in enumerate(dates):
        try:
            ts, bid, ask = load_day(d)
        except Exception:
            continue
        leg_rows = legs[legs["date"] == d]
        # Identify true leg start ticks
        true_starts = []  # (leg_start_idx, side, pnl)
        for _, leg in leg_rows.iterrows():
            bar_start_ns = int(leg["entry_ns"])
            s = int(leg["side"])
            i0 = int(np.searchsorted(ts, bar_start_ns, side="left"))
            i1 = int(np.searchsorted(ts, bar_start_ns + 300_000_000_000, side="left"))
            if i1 <= i0: continue
            if s == +1:
                true_idx = i0 + int(np.argmin(ask[i0:i1]))
            else:
                true_idx = i0 + int(np.argmax(bid[i0:i1]))
            if true_idx > 100:
                true_starts.append((true_idx, s, float(leg["pnl_pip"])))
        # Extract features at each offset
        for off_i, off_s in enumerate(multi_point_offsets_s):
            off_ns = off_s * 1_000_000_000
            for start_idx, side, pnl in true_starts:
                target_ns = ts[start_idx] + off_ns
                dp_idx = int(np.searchsorted(ts, target_ns, side="left"))
                if dp_idx >= len(ts): continue
                feat = extract_features_at(bid, ask, ts, dp_idx, 7)
                if np.isnan(feat).any(): continue
                pos_lists[off_i].append(np.concatenate([feat, [side, pnl, dp_idx, off_s]]))
        # Matched controls: ticks where bid is within 1 pip of session_lo (candidate
        # upcoming long) or session_hi (candidate upcoming short), NOT near any oracle
        # leg entry (buffer 10 min).
        buf_ns = 10 * 60 * 1_000_000_000
        leg_ns_set = leg_rows["entry_ns"].values
        # Compute cumulative session_lo / session_hi
        session_start_ns = (ts[0] // (24 * 3600 * int(1e9))) * (24 * 3600 * int(1e9)) + 7 * 3600 * int(1e9)
        # Find first tick at/after session start
        sess_start = int(np.searchsorted(ts, session_start_ns, side="left"))
        if sess_start >= len(ts): continue
        cum_lo = np.minimum.accumulate(bid[sess_start:])
        cum_hi = np.maximum.accumulate(bid[sess_start:])
        # Candidate control: tick is within 1p of running session extreme
        candidates = []
        for i in range(sess_start + 100, len(ts) - 1):
            # Skip if near any leg start (same side would be ambiguous)
            near_leg = False
            for leg_ns in leg_ns_set:
                if abs(ts[i] - int(leg_ns)) <= buf_ns:
                    near_leg = True; break
            if near_leg: continue
            price = bid[i]
            # Check against session extremes
            at_lo = (price - cum_lo[i - sess_start]) / PIP <= 1.0
            at_hi = (cum_hi[i - sess_start] - price) / PIP <= 1.0
            if at_lo:
                candidates.append((i, +1))
            if at_hi:
                candidates.append((i, -1))
        if len(candidates) > n_controls_per_day:
            sel = rng.choice(len(candidates), size=n_controls_per_day, replace=False)
            candidates = [candidates[j] for j in sel]
        for ii, s in candidates:
            feat = extract_features_at(bid, ask, ts, ii, 7)
            if np.isnan(feat).any(): continue
            ctrl_list.append(np.concatenate([feat, [s, 0.0, ii, 0]]))
        if (di + 1) % 50 == 0:
            print(f"  [{di+1}/{len(dates)}] {d} "
                  f"pos_so_far_offset0={len(pos_lists[0])} "
                  f"ctrl_so_far={len(ctrl_list)}", flush=True)

    cols = FEATURE_NAMES + ["side", "pnl", "dp_idx", "offset_s"]
    pos_dfs = [pd.DataFrame(np.vstack(p), columns=cols) if p else pd.DataFrame(columns=cols)
               for p in pos_lists]
    ctrl_df = pd.DataFrame(np.vstack(ctrl_list), columns=cols) if ctrl_list else pd.DataFrame(columns=cols)
    return pos_dfs, ctrl_df


def main() -> int:
    t0 = time.time()
    # Warmup JIT
    dummy_ts = np.array([0, 1_000_000_000], dtype=np.int64)
    dummy_bid = np.array([1.0, 1.0001])
    dummy_ask = np.array([1.0001, 1.0002])
    _ = extract_features_at(dummy_bid, dummy_ask, dummy_ts, 1, 7)
    offsets = [0, 15, 30, 60, 120]
    pos_dfs, ctrl_df = sample_positives_and_controls(n_controls_per_day=20,
                                                       multi_point_offsets_s=offsets)
    for off, df in zip(offsets, pos_dfs):
        df.to_csv(RESULTS / f"events_pos_offset{off}.csv", index=False)
    ctrl_df.to_csv(RESULTS / "events_controls.csv", index=False)
    print(f"\n[event_sequence] saved {sum(len(df) for df in pos_dfs)} positives across "
          f"{len(offsets)} offsets + {len(ctrl_df)} controls in {time.time()-t0:.1f}s")
    for off, df in zip(offsets, pos_dfs):
        print(f"  offset {off}s: {len(df)} positives")
    print(f"  controls: {len(ctrl_df)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
