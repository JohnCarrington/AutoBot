"""
ExhaustionDetector iteration 2 — redefined features.

The first-iteration features (rate-of-change decay, spread widening, time-at-
extreme, structural proximity) each achieved AUC ~0.5; combined AUC 0.53.
That failed acceptance (target ≥ 0.70).

The 95%-reversal pattern established in `REPORT_attribution.md` says real
oracle legs are reversals of a prior 60-second move. The signal must
capture PRIOR MOVE MAGNITUDE and DECELERATION, not "camping at extreme".

New features (all per-tick, no look-ahead):
  g1_prior_drop   — for an upcoming-long leg: pips the bid DROPPED in the
                    last 60 s. For upcoming-short: pips it ROSE.
                    Positive = prior move in the opposite direction
                    (exhausting a downtrend / uptrend).
  g2_decel        — (move in last 10 s) / (move in last 60 s), signed
                    in the prior-move direction. Low ratio = decelerating.
  g3_recent_touch — seconds since bid was within 1 pip of the 60-s extreme
                    (the extreme being exhausted). Low = recent touch.
  g4_range_width  — 60-s bid range in pips. Prior move needs amplitude.

Combined score: g1 is weighted most, g3 and g4 as filters.

Evaluation: same positives/negatives convention as v1, window-max over
[-30, +15] s around each labelled tick. AUC target ≥ 0.70.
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
from structure_map import aggregate_bars, identify_pivots, pivot_at, CONFIRM_BARS

PIP = 1e-4
CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")


@njit(cache=True)
def window_signed_move(bid: np.ndarray, ts: np.ndarray, i: int,
                        window_ns: np.int64) -> float:
    """Return bid[i] - bid[earliest tick with ts >= ts[i]-window]. Pips."""
    cutoff = ts[i] - window_ns
    k = i - 1
    while k > 0 and ts[k - 1] >= cutoff:
        k -= 1
    return (bid[i] - bid[k]) / PIP


@njit(cache=True)
def window_lohi(bid: np.ndarray, ts: np.ndarray, i: int, window_ns: np.int64):
    cutoff = ts[i] - window_ns
    lo = bid[i]; hi = bid[i]
    k = i - 1
    while k >= 0 and ts[k] >= cutoff:
        if bid[k] < lo: lo = bid[k]
        if bid[k] > hi: hi = bid[k]
        k -= 1
    return lo, hi


@njit(cache=True)
def seconds_since_extreme(bid: np.ndarray, ts: np.ndarray, i: int,
                            extreme_price: float, threshold_pip: float,
                            max_window_ns: np.int64) -> float:
    """How recent was bid within threshold_pip of extreme_price? Seconds."""
    cutoff = ts[i] - max_window_ns
    thresh = threshold_pip * PIP
    best_ns = max_window_ns
    for k in range(i, -1, -1):
        if ts[k] < cutoff:
            break
        if abs(bid[k] - extreme_price) <= thresh:
            best_ns = ts[i] - ts[k]
            break
    return best_ns / 1_000_000_000.0


@njit(cache=True)
def exhaustion_v2_at(bid: np.ndarray, ts: np.ndarray, i: int,
                      upcoming_direction: int) -> tuple[float, float, float, float, float]:
    """Return (score, g1, g2, g3, g4). upcoming_direction = +1 long, -1 short.
       For negatives (direction=0), return score for the direction with HIGHEST raw g1."""
    w60 = np.int64(60 * 1_000_000_000)
    w10 = np.int64(10 * 1_000_000_000)
    move_60 = window_signed_move(bid, ts, i, w60)
    move_10 = window_signed_move(bid, ts, i, w10)
    lo60, hi60 = window_lohi(bid, ts, i, w60)
    range_pip = (hi60 - lo60) / PIP
    if upcoming_direction == 0:
        # Pick direction with higher g1 magnitude
        g1_long = -move_60 if move_60 < 0 else 0.0   # prior drop → upcoming long
        g1_short = move_60 if move_60 > 0 else 0.0   # prior rise → upcoming short
        if g1_long > g1_short:
            direction = +1; g1 = g1_long
        else:
            direction = -1; g1 = g1_short
    else:
        direction = upcoming_direction
        if direction == +1:
            g1 = -move_60 if move_60 < 0 else 0.0
        else:
            g1 = move_60 if move_60 > 0 else 0.0
    # g2 deceleration ratio (signed in prior-move direction)
    # Prior-move direction = -upcoming_direction. Prior move dir sign:
    prior_sign = -direction  # for upcoming-long, prior was DOWN (sign -)
    if abs(move_60) > 0.5:
        # Move_10 in prior direction = move_10 * prior_sign
        signed_10 = move_10 * prior_sign
        signed_60 = move_60 * prior_sign
        if signed_60 > 0:
            g2_raw = signed_10 / signed_60   # 0 = full stop, 1 = unchanged pace
            g2 = max(0.0, min(1.0, 1.0 - g2_raw))
        else:
            g2 = 0.0
    else:
        g2 = 0.0
    # g3 seconds since touching the extreme being exhausted
    # If upcoming-long, prior move was DOWN → extreme = lo60
    extreme = lo60 if direction == +1 else hi60
    g3_s = seconds_since_extreme(bid, ts, i, extreme, 1.0, w60)
    g3 = max(0.0, 1.0 - g3_s / 60.0)  # 1 at extreme, 0 at 60s away
    # g4 range width
    g4 = min(1.0, range_pip / 20.0)
    # Combine: g1 is the dominant signal (prior drop size). Weight heavily.
    # Normalize g1 to ~[0,1] by capping at 20 pip.
    g1n = min(1.0, g1 / 20.0)
    # Weighted combination
    score = 0.5 * g1n + 0.2 * g2 + 0.2 * g3 + 0.1 * g4
    # Score returned carries direction implicitly
    return score * direction, g1n, g2, g3, g4


# ---------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------

def auc_roc(y_true: np.ndarray, y_score: np.ndarray) -> float:
    pos = y_score[y_true == 1]
    neg = y_score[y_true == 0]
    if len(pos) == 0 or len(neg) == 0: return float("nan")
    s = 0; n = 0
    for p in pos:
        s += np.sum(neg < p) + 0.5 * np.sum(neg == p)
        n += len(neg)
    return s / n


def collect(n_negatives_per_day: int = 10):
    legs = pd.read_csv(RESULTS / "selected_legs.csv")
    rng = np.random.default_rng(42)
    y_true, y_score = [], []
    feat = {"g1": [], "g2": [], "g3": [], "g4": []}
    dates = sorted(legs["date"].unique())
    for di, d in enumerate(dates):
        try:
            ts, bid, ask = load_day(d)
        except Exception:
            continue
        leg_rows = legs[legs["date"] == d]
        # True leg start ticks
        pos_idxs_list = []; pos_sides_list = []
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
            if true_idx > 100 and true_idx < len(ts) - 1:
                pos_idxs_list.append(true_idx)
                pos_sides_list.append(s)
        # Negative candidates — far from any leg
        neg_mask = np.ones(len(ts), dtype=bool)
        buf_ns = 300_000_000_000
        for en_ns in leg_rows["entry_ns"].values:
            lo = int(en_ns - buf_ns); hi = int(en_ns + buf_ns)
            li = int(np.searchsorted(ts, lo))
            ri = int(np.searchsorted(ts, hi))
            neg_mask[li:ri] = False
        candidates = np.where(neg_mask)[0]
        candidates = candidates[(candidates > 100) & (candidates < len(ts) - 1)]
        if len(candidates) > n_negatives_per_day:
            neg_idxs = rng.choice(candidates, size=n_negatives_per_day, replace=False)
        else:
            neg_idxs = candidates
        # Window-max scoring for positives
        for ii, s in zip(pos_idxs_list, pos_sides_list):
            center_ns = int(ts[ii])
            li = int(np.searchsorted(ts, center_ns - 30_000_000_000, side="left"))
            ri = int(np.searchsorted(ts, center_ns + 15_000_000_000, side="left"))
            best = -1e9; bf = (0, 0, 0, 0)
            for j in range(li, min(ri + 1, len(ts))):
                sc, g1, g2, g3, g4 = exhaustion_v2_at(bid, ts, j, s)
                signed = sc * s if s != 0 else sc  # multiply by s to get positive if correct direction
                # sc already carries direction via multiply in function; signed = sc * s produces
                # positive when direction matches s
                if signed > best:
                    best = signed; bf = (g1, g2, g3, g4)
            y_true.append(1); y_score.append(best if best > -1e8 else 0)
            feat["g1"].append(bf[0]); feat["g2"].append(bf[1])
            feat["g3"].append(bf[2]); feat["g4"].append(bf[3])
        # Negatives: window-max, direction = either
        for ii in neg_idxs:
            center_ns = int(ts[ii])
            li = int(np.searchsorted(ts, center_ns - 15_000_000_000, side="left"))
            ri = int(np.searchsorted(ts, center_ns + 15_000_000_000, side="left"))
            best = -1e9; bf = (0, 0, 0, 0)
            for j in range(li, min(ri + 1, len(ts))):
                sc, g1, g2, g3, g4 = exhaustion_v2_at(bid, ts, j, 0)
                # sc carries direction; take abs
                v = abs(sc)
                if v > best:
                    best = v; bf = (g1, g2, g3, g4)
            y_true.append(0); y_score.append(best if best > -1e8 else 0)
            feat["g1"].append(bf[0]); feat["g2"].append(bf[1])
            feat["g3"].append(bf[2]); feat["g4"].append(bf[3])
        if (di + 1) % 50 == 0:
            print(f"  [{di+1}/{len(dates)}] {d}", flush=True)
    y_true = np.array(y_true); y_score = np.array(y_score)
    feat_df = pd.DataFrame(feat)
    feat_df["y_true"] = y_true
    feat_df["y_score"] = y_score
    feat_df.to_csv(RESULTS / "exhaustion_v2_features.csv", index=False)
    return y_true, y_score


def main() -> int:
    t0 = time.time()
    # Warmup JIT
    _ = exhaustion_v2_at(np.array([1.0, 1.0001]),
                         np.array([0, 1_000_000_000], dtype=np.int64),
                         1, +1)
    y_true, y_score = collect(n_negatives_per_day=10)
    print(f"collected {y_true.sum()} positives, {(1-y_true).sum()} negatives in {time.time()-t0:.1f}s")
    auc = auc_roc(y_true, y_score)
    print(f"[v2] Combined AUC = {auc:.4f}")
    feat = pd.read_csv(RESULTS / "exhaustion_v2_features.csv")
    for c in ("g1", "g2", "g3", "g4"):
        a = auc_roc(feat["y_true"].values, feat[c].values)
        print(f"  {c} alone AUC = {a:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
