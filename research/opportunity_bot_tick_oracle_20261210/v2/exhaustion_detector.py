"""
ExhaustionDetector — detect that a prior micro-trend is exhausting.

Responsibility: at each tick produce a scalar 0..1 exhaustion score PLUS
the direction of the implied reversal (the direction the UPCOMING new leg
would take). Does NOT trigger entries; feeds into HypothesisArbiter.

Four components, each in [0,1], combined with weighted average:
  f1 rate_of_change_decay — tick density ratio 10s / 60s (low = decay)
  f2 spread_widening      — current spread above 60s-p75 spread
  f3 time_at_extreme      — fraction of last 30s within 1p of 60s extreme
  f4 structural_proximity — 60s extreme is within 10p of a StructureMap level

Direction:
  If price is near its 60s HIGH (within 1-2p) → exhaustion of UPTREND
    → upcoming leg direction = SHORT (-1)
  If price is near its 60s LOW  → exhaustion of DOWNTREND
    → upcoming leg direction = LONG  (+1)

When the score is high AND direction is well-defined, output
(score, direction). Otherwise (0, 0).

Independent measurement:
  Positives: ticks within [leg_start − 15s, leg_start + 15s] whose
    exhaustion direction matches the oracle leg's direction.
  Negatives: random ticks ≥ 5 minutes from any oracle leg start.
  Target AUC ≥ 0.70. Component ablation: each f_i must contribute
  ≥ +0.02 AUC when added to an ablated baseline.

This file: implementation + AUC-measurement harness.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from numba import njit
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).parent))
from timescale_bus import load_day, prev_day_hlc
from structure_map import (aggregate_bars, identify_pivots, pivot_at,
                            CONFIRM_BARS)

PIP = 1e-4
CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")


@njit(cache=True)
def _window_stats(bid: np.ndarray, ts: np.ndarray, i: int, window_ns: np.int64):
    cutoff = ts[i] - window_ns
    lo = bid[i]; hi = bid[i]; cnt = 0
    k = i - 1
    while k >= 0 and ts[k] >= cutoff:
        if bid[k] < lo: lo = bid[k]
        if bid[k] > hi: hi = bid[k]
        cnt += 1
        k -= 1
    return lo, hi, cnt


@njit(cache=True)
def _spread_p75_60s(bid: np.ndarray, ask: np.ndarray, ts: np.ndarray, i: int) -> float:
    cutoff = ts[i] - np.int64(60 * 1_000_000_000)
    k = i - 1; n = 0
    while k >= 0 and ts[k] >= cutoff:
        n += 1
        k -= 1
    if n < 5:
        return (ask[i] - bid[i]) / PIP
    buf = np.empty(n, dtype=np.float64)
    k = i - 1; j = 0
    while k >= 0 and ts[k] >= cutoff:
        buf[j] = (ask[k] - bid[k]) / PIP
        j += 1
        k -= 1
    buf.sort()
    return buf[(3 * n) // 4]


@njit(cache=True)
def _time_at_extreme_30s(bid: np.ndarray, ts: np.ndarray, i: int,
                          lo60: float, hi60: float) -> tuple[float, float]:
    """Return (frac_near_hi, frac_near_lo) = fraction of last 30s ticks
       with bid within 1 pip of lo60 / hi60."""
    cutoff = ts[i] - np.int64(30 * 1_000_000_000)
    thresh = 1.0 * PIP
    k = i - 1; n = 0; nh = 0; nl = 0
    while k >= 0 and ts[k] >= cutoff:
        n += 1
        if hi60 - bid[k] <= thresh: nh += 1
        if bid[k] - lo60 <= thresh: nl += 1
        k -= 1
    if n == 0: return 0.0, 0.0
    return nh / n, nl / n


@njit(cache=True)
def exhaustion_at(bid: np.ndarray, ask: np.ndarray, ts: np.ndarray, i: int,
                   nearest_support_pip: float, nearest_resistance_pip: float,
                   w60_ns: np.int64, w10_ns: np.int64) -> tuple[float, int,
                                                                  float, float, float, float]:
    """Return (score, direction, f1, f2, f3, f4). Direction: +1 upcoming-long (bottom
       exhaustion), -1 upcoming-short (top exhaustion), 0 undefined."""
    lo60, hi60, c60 = _window_stats(bid, ts, i, w60_ns)
    _, _, c10 = _window_stats(bid, ts, i, w10_ns)
    # f1 rate-of-change decay: ratio c10s / (c60s/6) inverted and capped
    expected10 = c60 / 6.0  # per-10s average
    if expected10 < 2:
        f1 = 0.0
    else:
        ratio = c10 / expected10  # 1.0 = on pace, <1 = decay
        f1 = max(0.0, min(1.0, 1.0 - ratio))
    # f2 spread widening
    cur_spread = (ask[i] - bid[i]) / PIP
    p75 = _spread_p75_60s(bid, ask, ts, i)
    if p75 <= 0.0:
        f2 = 0.0
    else:
        f2 = max(0.0, min(1.0, (cur_spread - p75) / max(1.0, p75)))
    # f3 time at extreme
    frac_hi, frac_lo = _time_at_extreme_30s(bid, ts, i, lo60, hi60)
    # f4 structural proximity (only if the ACTIVE extreme is near a level)
    f4_support = 0.0; f4_resistance = 0.0
    if nearest_support_pip >= 0 and nearest_support_pip <= 10:
        f4_support = 1.0 - nearest_support_pip / 10.0
    if nearest_resistance_pip >= 0 and nearest_resistance_pip <= 10:
        f4_resistance = 1.0 - nearest_resistance_pip / 10.0
    # Decide direction by which extreme we're closer to
    dist_to_hi = (hi60 - bid[i]) / PIP
    dist_to_lo = (bid[i] - lo60) / PIP
    if dist_to_hi < dist_to_lo:
        # near HIGH → exhaustion of UP → upcoming SHORT
        direction = -1
        f3 = frac_hi
        f4 = f4_resistance
    else:
        direction = +1
        f3 = frac_lo
        f4 = f4_support
    # Weighted score (uniform weights, can be tuned)
    score = (f1 + f2 + f3 + f4) / 4.0
    # Require 60s range to be meaningful (at least 3 pips) for direction to be trusted
    if (hi60 - lo60) / PIP < 3.0:
        direction = 0
        score = 0.0
    return score, direction, f1, f2, f3, f4


# ---------------------------------------------------------------------
# Validation harness
# ---------------------------------------------------------------------

def _tick_idx_at(ts: np.ndarray, ns: int) -> int:
    return int(np.searchsorted(ts, ns, side="left"))


def _signed_exhaustion_series_at_ticks(ts, bid, ask, idxs: np.ndarray,
                                         structure_at_idx) -> np.ndarray:
    """Compute signed exhaustion score at each idx. Signed = score * direction.
       structure_at_idx is a callable returning (sup_pip, res_pip) at an idx."""
    w60 = np.int64(60 * 1_000_000_000)
    w10 = np.int64(10 * 1_000_000_000)
    scores_dir = np.zeros(idxs.shape[0], dtype=np.float64)
    for j, i in enumerate(idxs):
        sup, res = structure_at_idx(int(i))
        s, d, _, _, _, _ = exhaustion_at(bid, ask, ts, int(i), sup, res, w60, w10)
        scores_dir[j] = s * d
    return scores_dir


def _compute_structure_bulk(ts, bid, bar_last5, blo5, bhi5, pl5, ph5,
                              bar_last15, blo15, bhi15, pl15, ph15,
                              idxs: np.ndarray):
    """Compute (sup_pip, res_pip) for each idx using 5m+15m pivots only."""
    sup = np.full(idxs.shape[0], -1.0, dtype=np.float64)
    res = np.full(idxs.shape[0], -1.0, dtype=np.float64)
    for j, i in enumerate(idxs):
        s5 = pivot_at(ts, bid, bar_last5, blo5, bhi5, pl5, ph5, CONFIRM_BARS, int(i), +1)
        r5 = pivot_at(ts, bid, bar_last5, blo5, bhi5, pl5, ph5, CONFIRM_BARS, int(i), -1)
        s15 = pivot_at(ts, bid, bar_last15, blo15, bhi15, pl15, ph15, CONFIRM_BARS, int(i), +1)
        r15 = pivot_at(ts, bid, bar_last15, blo15, bhi15, pl15, ph15, CONFIRM_BARS, int(i), -1)
        sv = [v for v in (s5, s15) if v >= 0]
        rv = [v for v in (r5, r15) if v >= 0]
        if sv: sup[j] = min(sv)
        if rv: res[j] = min(rv)
    return sup, res


def collect_labels_and_scores(n_negatives_per_day: int = 20) -> tuple[np.ndarray, np.ndarray]:
    """For each oracle leg: positive sample at leg_start-5s (just before leg).
       Add n_negatives_per_day random ticks per day not near any leg.

       Returns (labels, signed_scores) where labels = +1 upcoming-long, -1 upcoming-short,
       0 = neutral negative. For AUC, positives use their direction as label; we compute
       AUC of (signed_score * leg_direction >= threshold) vs (negatives).

       Returns y_true in {0,1} where 1 = positive (upcoming leg of some direction),
       and y_score = signed_score * (leg direction if positive else argmax of own direction).
    """
    legs = pd.read_csv(RESULTS / "selected_legs.csv")
    rng = np.random.default_rng(42)
    y_true = []
    y_score = []
    feature_cols = {"f1": [], "f2": [], "f3": [], "f4": []}
    dates = sorted(legs["date"].unique())
    for di, d in enumerate(dates):
        try:
            ts, bid, ask = load_day(d)
        except Exception:
            continue
        hi_d1, lo_d1, cls_d1 = prev_day_hlc(d)
        _, bl5, blo5, bhi5, _, _ = aggregate_bars(ts, bid, 300)
        pl5, ph5 = identify_pivots(blo5, bhi5, CONFIRM_BARS)
        _, bl15, blo15, bhi15, _, _ = aggregate_bars(ts, bid, 900)
        pl15, ph15 = identify_pivots(blo15, bhi15, CONFIRM_BARS)
        leg_rows = legs[legs["date"] == d]
        # Positive sample: TRUE leg start tick = argmin(ask) in entry bar (long)
        # or argmax(bid) in entry bar (short).
        pos_idxs_list = []
        pos_sides_list = []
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
            if true_idx > 200 and true_idx < len(ts) - 1:
                pos_idxs_list.append(true_idx)
                pos_sides_list.append(s)
        pos_idxs = np.array(pos_idxs_list, dtype=np.int64)
        pos_sides = np.array(pos_sides_list, dtype=np.int64)
        # Negative sample: random ticks ≥ 5 min away from any leg entry_ns
        neg_mask_ns = np.ones(len(ts), dtype=bool)
        buffer_ns = 300 * 1_000_000_000
        for en_ns in leg_rows["entry_ns"].values:
            lo = int(en_ns - buffer_ns); hi = int(en_ns + buffer_ns)
            li = int(np.searchsorted(ts, lo))
            ri = int(np.searchsorted(ts, hi))
            neg_mask_ns[li:ri] = False
        candidates = np.where(neg_mask_ns)[0]
        candidates = candidates[(candidates > 200) & (candidates < len(ts) - 1)]
        if len(candidates) > n_negatives_per_day:
            neg_idxs = rng.choice(candidates, size=n_negatives_per_day, replace=False)
        else:
            neg_idxs = candidates
        w60 = np.int64(60 * 1_000_000_000)
        w10 = np.int64(10 * 1_000_000_000)
        # For each positive, scan a window [leg_start-30s, leg_start+15s]
        # and take MAX signed-in-leg-direction score. Similarly max |feature| for each f_i.
        def _score_window(start_idx: int, side: int, center_ns: int,
                           pre_s: int = 30, post_s: int = 15) -> tuple[float, dict]:
            lo_ns = center_ns - pre_s * 1_000_000_000
            hi_ns = center_ns + post_s * 1_000_000_000
            # Find indices in window
            li = int(np.searchsorted(ts, lo_ns, side="left"))
            ri = int(np.searchsorted(ts, hi_ns, side="left"))
            if ri <= li: ri = li + 1
            best_signed = -1e9
            best_f = {"f1": 0.0, "f2": 0.0, "f3": 0.0, "f4": 0.0}
            for ii in range(li, min(ri + 1, len(ts))):
                s5v = pivot_at(ts, bid, bl5, blo5, bhi5, pl5, ph5, CONFIRM_BARS, ii, +1)
                r5v = pivot_at(ts, bid, bl5, blo5, bhi5, pl5, ph5, CONFIRM_BARS, ii, -1)
                sc, dr, fa, fb, fc, fd = exhaustion_at(bid, ask, ts, ii,
                    s5v if s5v >= 0 else 999, r5v if r5v >= 0 else 999, w60, w10)
                if side != 0:
                    signed = sc if dr == side else -sc
                else:
                    # absolute score for negatives
                    signed = sc * abs(dr) if dr != 0 else 0.0
                if signed > best_signed:
                    best_signed = signed
                    best_f = {"f1": fa, "f2": fb, "f3": fc, "f4": fd}
            if best_signed < -1e8:
                best_signed = 0.0
            return best_signed, best_f
        # Score positives
        for ii, s in zip(pos_idxs, pos_sides):
            center_ns = int(ts[int(ii)])
            signed, feat = _score_window(int(ii), int(s), center_ns, 30, 15)
            y_true.append(1); y_score.append(signed)
            for k, v in feat.items(): feature_cols[k].append(v)
        # Score negatives
        for ii in neg_idxs:
            center_ns = int(ts[int(ii)])
            signed, feat = _score_window(int(ii), 0, center_ns, 15, 15)
            y_true.append(0); y_score.append(signed)
            for k, v in feat.items(): feature_cols[k].append(v)
        if (di + 1) % 50 == 0:
            print(f"  [{di+1}/{len(dates)}] {d} y_true={len(y_true)}", flush=True)
    y_true = np.array(y_true)
    y_score = np.array(y_score)
    # Save features for ablation analysis
    feat_df = pd.DataFrame(feature_cols)
    feat_df["y_true"] = y_true
    feat_df["y_score"] = y_score
    feat_df.to_csv(RESULTS / "exhaustion_features.csv", index=False)
    return y_true, y_score


def auc_roc(y_true: np.ndarray, y_score: np.ndarray) -> float:
    """Simple Mann-Whitney AUC."""
    pos = y_score[y_true == 1]
    neg = y_score[y_true == 0]
    if len(pos) == 0 or len(neg) == 0: return float("nan")
    s = 0; n = 0
    for p in pos:
        s += np.sum(neg < p) + 0.5 * np.sum(neg == p)
        n += len(neg)
    return s / n


def main() -> int:
    t0 = time.time()
    # Warmup
    dummy_ts = np.array([0, 1_000_000_000], dtype=np.int64)
    dummy_bid = np.array([1.0, 1.0001])
    dummy_ask = np.array([1.0001, 1.0002])
    _ = exhaustion_at(dummy_bid, dummy_ask, dummy_ts, 1, 5.0, 5.0,
                       np.int64(60 * 1_000_000_000), np.int64(10 * 1_000_000_000))
    y_true, y_score = collect_labels_and_scores(n_negatives_per_day=10)
    print(f"\ncollected {y_true.sum()} positives, {(1-y_true).sum()} negatives in {time.time()-t0:.1f}s")
    auc = auc_roc(y_true, y_score)
    print(f"AUC = {auc:.4f}")
    # Ablation: compute AUC using each feature alone
    feat = pd.read_csv(RESULTS / "exhaustion_features.csv")
    for col in ("f1", "f2", "f3", "f4"):
        auc_c = auc_roc(feat["y_true"].values, feat[col].values)
        print(f"  {col} alone AUC = {auc_c:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
