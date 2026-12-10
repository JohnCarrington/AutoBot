"""
Unified candidate generation and labeling — Stage 1 correctness fix.

The reviewer noted: positive and negative samples must originate from the
SAME candidate-generation process; dates and event identifiers must be
recorded; and challenging negatives (unsuccessful movements near real
turning points) must be included.

This module scans EVERY candidate tick in every day and produces a row
per candidate with:
  date, tick_idx, dp_ns, event_id (uuid-like), candidate_type, side_hint,
  features..., label_entry (1 if same-side leg_start within ±60 s),
  label_direction (+1/−1 if labelled).

Candidate types (unified entry universe, Stage 2 start):
  SE_EXTREME    — within 1 pip of running session low (long-hint) or high
                  (short-hint). The original V1-V3 candidate type.
  P5M           — within 1 pip of the most recent CONFIRMED 5-minute swing
                  low (long-hint) or high (short-hint).
  P15M          — within 1 pip of the most recent CONFIRMED 15-minute swing
                  low (long-hint) or high (short-hint).

(Stage 2 full menu — intraday pivots, reversal-away-from-SE,
consolidation/expansion, retracement/resumption, news — mostly reduces to
events detectable at structural levels that SE_EXTREME / P5M / P15M cover
or that add additional levels. We ship these three first and expand
later.)

Positives: for each oracle leg (pnl_pip ≥ 20), identify its true start
tick. Every candidate within ±60 s of a same-side leg_start is labelled
positive. Candidates outside this window are negatives — INCLUDING those
near sessions extremes that didn't lead to a leg (challenging negatives).

Each row carries a unique `event_id` constructed from (date, tick_idx,
candidate_type) so we can audit joins later.
"""
from __future__ import annotations
import time
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from numba import njit
import hashlib

import sys
sys.path.insert(0, str(Path(__file__).parent))
from timescale_bus import load_day
from event_sequence import extract_features_at, FEATURE_NAMES
from structure_map import aggregate_bars, identify_pivots, CONFIRM_BARS

PIP = 1e-4
CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")

POS_WINDOW_NS = 60 * int(1e9)      # ±60 s around true leg start
CANDIDATE_PROXIMITY_P = 1.0         # within 1 pip of the anchor price


@njit(cache=True)
def is_near_level(bid: np.ndarray, level: float, idx: int, tol_p: float) -> bool:
    return abs(bid[idx] - level) <= tol_p * PIP


@njit(cache=True)
def pivot_prices_per_tick(ts: np.ndarray, bar_last: np.ndarray, blo: np.ndarray, bhi: np.ndarray,
                           pl: np.ndarray, ph: np.ndarray, confirm_bars: int):
    """For every tick, compute (latest confirmed pivot_low_price, pivot_high_price).
       -1 if none. O(n_ticks + n_bars) via two pointers."""
    n = ts.shape[0]
    nbars = blo.shape[0]
    plow_arr = np.full(n, -1.0, dtype=np.float64)
    phigh_arr = np.full(n, -1.0, dtype=np.float64)
    cur_lo = -1.0; cur_hi = -1.0
    b = 0
    for i in range(n):
        # Advance bar pointer: include bars that have been CONFIRMED by tick i
        # i.e. bar_last[b + confirm_bars] < i
        while b + confirm_bars < nbars and bar_last[b + confirm_bars] < i:
            if pl[b]:
                cur_lo = blo[b]
            if ph[b]:
                cur_hi = bhi[b]
            b += 1
        plow_arr[i] = cur_lo
        phigh_arr[i] = cur_hi
    return plow_arr, phigh_arr


@njit(cache=True)
def scan_candidates_jit(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                         sess_start: int,
                         cum_lo: np.ndarray, cum_hi: np.ndarray,
                         plow5: np.ndarray, phigh5: np.ndarray,
                         plow15: np.ndarray, phigh15: np.ndarray,
                         pos_long_ns: np.ndarray, pos_short_ns: np.ndarray,
                         pos_window_ns: np.int64,
                         throttle_ns: np.int64,
                         proximity_abs: float):
    """Scan ticks and emit candidate rows as a numpy array.
       Each row: (tick_idx, cand_type_code, side_hint, label_entry)
       cand_type_code: 0=SE_EXTREME, 1=P5M, 2=P15M."""
    n = ts.shape[0]
    cap = n * 3  # worst case 3 candidate types per tick
    rows = np.zeros((cap, 4), dtype=np.int64)
    k = 0
    last_emit_SE = -10**18
    last_emit_P5M = -10**18
    last_emit_P15M = -10**18
    for i in range(sess_start + 100, n - 1):
        price = bid[i]
        price_ns = ts[i]
        # SE
        at_lo = (price - cum_lo[i - sess_start]) <= proximity_abs
        at_hi = (cum_hi[i - sess_start] - price) <= proximity_abs
        # P5M
        p5l = plow5[i]; p5h = phigh5[i]
        near_p5m_lo = (p5l >= 0 and abs(price - p5l) <= proximity_abs)
        near_p5m_hi = (p5h >= 0 and abs(price - p5h) <= proximity_abs)
        # P15M
        p15l = plow15[i]; p15h = phigh15[i]
        near_p15m_lo = (p15l >= 0 and abs(price - p15l) <= proximity_abs)
        near_p15m_hi = (p15h >= 0 and abs(price - p15h) <= proximity_abs)
        # Process each candidate type
        for cand_pair in range(6):
            cand_type = -1; side = 0
            if cand_pair == 0 and at_lo:
                cand_type = 0; side = +1; last_emit = last_emit_SE
            elif cand_pair == 1 and at_hi:
                cand_type = 0; side = -1; last_emit = last_emit_SE
            elif cand_pair == 2 and near_p5m_lo:
                cand_type = 1; side = +1; last_emit = last_emit_P5M
            elif cand_pair == 3 and near_p5m_hi:
                cand_type = 1; side = -1; last_emit = last_emit_P5M
            elif cand_pair == 4 and near_p15m_lo:
                cand_type = 2; side = +1; last_emit = last_emit_P15M
            elif cand_pair == 5 and near_p15m_hi:
                cand_type = 2; side = -1; last_emit = last_emit_P15M
            else:
                continue
            if price_ns - last_emit < throttle_ns: continue
            # Label
            label = 0
            if side == +1 and pos_long_ns.shape[0] > 0:
                for pj in range(pos_long_ns.shape[0]):
                    if abs(pos_long_ns[pj] - price_ns) <= pos_window_ns:
                        label = 1; break
            elif side == -1 and pos_short_ns.shape[0] > 0:
                for pj in range(pos_short_ns.shape[0]):
                    if abs(pos_short_ns[pj] - price_ns) <= pos_window_ns:
                        label = 1; break
            # Update last_emit per type
            if cand_type == 0: last_emit_SE = price_ns
            elif cand_type == 1: last_emit_P5M = price_ns
            else: last_emit_P15M = price_ns
            rows[k, 0] = i; rows[k, 1] = cand_type; rows[k, 2] = side; rows[k, 3] = label
            k += 1
    return rows[:k].copy()


def make_event_id(date: str, tick_idx: int, cand_type: str) -> str:
    key = f"{date}:{tick_idx}:{cand_type}"
    return hashlib.md5(key.encode()).hexdigest()[:16]


def scan_day_candidates(date: str, leg_rows: pd.DataFrame) -> list[dict]:
    """Return a list of candidate records with features + labels."""
    try:
        ts, bid, ask = load_day(date)
    except Exception:
        return []
    hour_ns = int(3_600 * 1e9); day_ns = int(24 * 3_600 * 1e9)
    sess_start_ns = (int(ts[0]) // day_ns) * day_ns + 7 * hour_ns
    sess_start = int(np.searchsorted(ts, sess_start_ns, side="left"))
    if sess_start >= len(ts): return []
    # Session cumulative extremes
    cum_lo = np.minimum.accumulate(bid[sess_start:])
    cum_hi = np.maximum.accumulate(bid[sess_start:])
    # 5m and 15m pivots
    _, bl5, blo5, bhi5, _, _ = aggregate_bars(ts, bid, 300)
    pl5, ph5 = identify_pivots(blo5, bhi5, CONFIRM_BARS)
    _, bl15, blo15, bhi15, _, _ = aggregate_bars(ts, bid, 900)
    pl15, ph15 = identify_pivots(blo15, bhi15, CONFIRM_BARS)

    # Build positive leg-start lookup: (side, start_tick_ns)
    positives = []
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
        positives.append((s, int(ts[true_idx])))
    pos_arr_long = np.array([t for (s, t) in positives if s == +1], dtype=np.int64)
    pos_arr_short = np.array([t for (s, t) in positives if s == -1], dtype=np.int64)
    pos_arr_long.sort(); pos_arr_short.sort()

    # JIT-compute pivot prices per tick
    plow5_arr, phigh5_arr = pivot_prices_per_tick(ts, bl5, blo5, bhi5, pl5, ph5, CONFIRM_BARS)
    plow15_arr, phigh15_arr = pivot_prices_per_tick(ts, bl15, blo15, bhi15, pl15, ph15, CONFIRM_BARS)
    # Expand cum_lo/hi to full-length arrays indexed by tick index (not sess-relative)
    cum_lo_full = np.zeros(len(ts), dtype=np.float64)
    cum_hi_full = np.zeros(len(ts), dtype=np.float64)
    cum_lo_full[sess_start:] = cum_lo
    cum_hi_full[sess_start:] = cum_hi

    cand_rows = scan_candidates_jit(
        ts, bid, ask, sess_start,
        cum_lo_full, cum_hi_full,
        plow5_arr, phigh5_arr,
        plow15_arr, phigh15_arr,
        pos_arr_long, pos_arr_short,
        np.int64(POS_WINDOW_NS),
        np.int64(60 * int(1e9)),  # throttle
        CANDIDATE_PROXIMITY_P * PIP,
    )
    # Convert to full rows with features
    rows = []
    cand_type_counts = {"SE_EXTREME": 0, "P5M": 0, "P15M": 0}
    ct_names = ["SE_EXTREME", "P5M", "P15M"]
    for r in cand_rows:
        i = int(r[0]); cand_code = int(r[1]); side = int(r[2]); label = int(r[3])
        ct = ct_names[cand_code]
        feat = extract_features_at(bid, ask, ts, i, 7)
        if np.isnan(feat).any(): continue
        event_id = make_event_id(date, i, ct)
        row = {
            "event_id": event_id,
            "date": date,
            "tick_idx": int(i),
            "dp_ns": int(ts[i]),
            "candidate_type": ct,
            "side_hint": side,
            "label_entry": label,
            **{name: float(feat[j]) for j, name in enumerate(FEATURE_NAMES)},
        }
        rows.append(row)
        cand_type_counts[ct] += 1
    return rows, cand_type_counts


def main() -> int:
    t0 = time.time()
    sess = pd.read_csv(RESULTS / "session_classes.csv")
    legs = pd.read_csv(RESULTS / "selected_legs.csv")
    legs = legs[legs["pnl_pip"] >= 20]
    complete_dates = sess[sess["session_class"] == "COMPLETE"]["date"].tolist()
    print(f"{len(complete_dates)} COMPLETE days; {len(legs)} oracle legs (≥20p)", flush=True)
    all_rows = []
    totals = {"SE_EXTREME": 0, "P5M": 0, "P15M": 0}
    for di, d in enumerate(complete_dates):
        day_legs = legs[legs["date"] == d]
        rows, counts = scan_day_candidates(d, day_legs)
        all_rows.extend(rows)
        for ct in totals: totals[ct] += counts.get(ct, 0)
        if (di + 1) % 50 == 0:
            n_pos = sum(1 for r in all_rows if r["label_entry"] == 1)
            print(f"  [{di+1}/{len(complete_dates)}] {d} total={len(all_rows)} pos={n_pos} "
                  f"SE={totals['SE_EXTREME']} P5M={totals['P5M']} P15M={totals['P15M']}",
                  flush=True)
    df = pd.DataFrame(all_rows)
    df.to_parquet(RESULTS / "candidates_unified.parquet")
    print(f"\n[unified] saved {len(df)} candidate rows ({(df['label_entry']==1).mean():.3%} positive)")
    print(f"  candidate_type distribution:")
    print(df["candidate_type"].value_counts().to_string())
    print(f"  per type label_entry rate:")
    for ct in totals:
        sub = df[df["candidate_type"] == ct]
        if len(sub):
            print(f"    {ct}: {len(sub)} rows, {(sub['label_entry']==1).mean():.3%} pos")
    print(f"[done in {time.time()-t0:.1f}s]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
