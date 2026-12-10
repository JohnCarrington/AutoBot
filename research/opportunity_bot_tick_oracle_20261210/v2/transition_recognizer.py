"""
TransitionRecognizer — soft early directional transition signals.

Responsibility: at each tick, emit 0 or more weak-signal events with
`direction` ∈ {+1, −1} and `confidence` ∈ [0,1], tagged with the
evidence that fired them.

Three evidence tags:
  T1 micro_run       — a run of ≥ `run_len` consecutive same-direction
                       bid micro-moves (uses TimescaleBus.micros_same_dir_run)
  T2 range_break_5m  — bid clears the 5-min range extreme (long if
                       break above hi_5m, short if break below lo_5m).
                       Uses TimescaleBus.bid_hi_300 / bid_lo_300.
  T3 structure_clear — bid clears a confirmed StructureMap pivot
                       (long clears above a pivot high, short below a pivot low).

An event FIRES in direction `d` if at least one tag fires in that
direction at the tick. Multiple tags firing → sum of confidences
(clipped to 1.0) — the "softer" multi-tag signal.

Independent measurement:
  Of the 60 tight-matched legs (lag ≤ 30 min), measure fraction with a
  same-side TransitionRecognizer event within 30 s of leg_start_tick.
  Target ≥ 70 %. False positives per day on a random-tick baseline:
  target ≤ 15 per COMPLETE session.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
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

RUN_LEN = 5             # T1: min micro-run length
STRUCT_CLEAR_P = 0.5    # T3: pip tolerance for "clearing" a pivot


@njit(cache=True)
def _micros_run(bid: np.ndarray, i: int, lookback: int = 20) -> int:
    if i < 2: return 0
    last = 0; run = 0
    for k in range(i, max(0, i - lookback), -1):
        if k - 1 < 0: break
        d = bid[k] - bid[k - 1]
        if d > 0: s = 1
        elif d < 0: s = -1
        else: s = 0
        if last == 0:
            if s != 0: last = s; run = 1
            else: break
        else:
            if s == last: run += 1
            else: break
    return last * run


@njit(cache=True)
def _window_lohi(bid: np.ndarray, ts: np.ndarray, i: int, window_ns: np.int64) -> tuple[float, float]:
    cutoff = ts[i] - window_ns
    lo = bid[i]; hi = bid[i]
    k = i - 1
    while k >= 0 and ts[k] >= cutoff:
        if bid[k] < lo: lo = bid[k]
        if bid[k] > hi: hi = bid[k]
        k -= 1
    return lo, hi


@njit(cache=True)
def transition_at(bid: np.ndarray, ts: np.ndarray, i: int,
                   pivot_above: float, pivot_below: float,
                   run_len: int = RUN_LEN,
                   w300_ns: np.int64 = np.int64(300 * 1_000_000_000),
                   w900_ns: np.int64 = np.int64(900 * 1_000_000_000)) -> tuple[int, float, int, int, int]:
    """Returns (direction, confidence, t1_fired, t2_fired, t3_fired).
       direction in {-1, 0, +1}. pivot_above/below are the nearest pivot
       prices (above/below current bid). -1 if none."""
    # T1 micro run
    run = _micros_run(bid, i, 20)
    t1_long = 0; t1_short = 0
    if run >= run_len: t1_long = 1
    if run <= -run_len: t1_short = 1
    # T2 5-min range break
    lo300, hi300 = _window_lohi(bid, ts, i, w300_ns)
    t2_long = 1 if bid[i] > hi300 else 0  # break above 5m range
    t2_short = 1 if bid[i] < lo300 else 0
    # T3 structure clearance (long = clears above, short = clears below)
    clear_pip = STRUCT_CLEAR_P * PIP
    t3_long = 0; t3_short = 0
    if pivot_above > 0 and bid[i] > pivot_above + clear_pip:
        t3_long = 1
    if pivot_below > 0 and bid[i] < pivot_below - clear_pip:
        t3_short = 1
    long_votes = t1_long + t2_long + t3_long
    short_votes = t1_short + t2_short + t3_short
    if long_votes > short_votes:
        direction = +1
        # Base conf 0.3 per tag, cap 1.0
        conf = min(1.0, 0.3 * long_votes)
        return direction, conf, t1_long, t2_long, t3_long
    elif short_votes > long_votes:
        direction = -1
        conf = min(1.0, 0.3 * short_votes)
        return direction, conf, t1_short, t2_short, t3_short
    else:
        return 0, 0.0, 0, 0, 0


# ---------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------

def _tick_idx_at(ts: np.ndarray, ns: int) -> int:
    return int(np.searchsorted(ts, ns, side="left"))


@njit(cache=True)
def _pivot_prices_bulk(ts: np.ndarray, bid: np.ndarray,
                        bl5: np.ndarray, blo5: np.ndarray, bhi5: np.ndarray,
                        pl5: np.ndarray, ph5: np.ndarray):
    """For every tick, compute (pivot_above, pivot_below) prices. Returns two
       arrays of length n, with -1 where no pivot is available yet."""
    n = ts.shape[0]
    pa = np.full(n, -1.0, dtype=np.float64)
    pb = np.full(n, -1.0, dtype=np.float64)
    nbars = bl5.shape[0]
    # For each tick, visible bars are those with bl5[b] < t and b <= nbars-1
    # Walk bars in order; at each tick advance "visible" pointer; maintain
    # candidate pivot lists (as running max of lows below price and min of
    # highs above price).
    visible = -1
    # Keep sorted lists of pivot lows and pivot highs as we pass their
    # confirmation. Since pivots can be anywhere, track all confirmed so far
    # and query per tick (linear scan over confirmed only; usually small).
    confirmed_lows = np.empty(nbars, dtype=np.float64)
    confirmed_highs = np.empty(nbars, dtype=np.float64)
    n_lows = 0; n_highs = 0
    for t in range(n):
        # Advance visible bar pointer
        while visible + 1 < nbars and bl5[visible + 1] < t:
            visible += 1
        # Pivots confirmed at bar c are those with c + CONFIRM_BARS <= visible
        max_confirmed_bar = visible - CONFIRM_BARS
        # Flush newly-confirmed pivots into running lists
        # We'll just re-scan from start each tick (cheap for nbars ~ 300)
        n_lows = 0; n_highs = 0
        for b in range(max_confirmed_bar + 1):
            if pl5[b]:
                confirmed_lows[n_lows] = blo5[b]; n_lows += 1
            if ph5[b]:
                confirmed_highs[n_highs] = bhi5[b]; n_highs += 1
        price = bid[t]
        best_above = -1.0; best_below = -1.0
        for k in range(n_highs):
            v = confirmed_highs[k]
            if v > price:
                if best_above < 0 or v < best_above: best_above = v
        for k in range(n_lows):
            v = confirmed_lows[k]
            if v < price:
                if best_below < 0 or v > best_below: best_below = v
        pa[t] = best_above
        pb[t] = best_below
    return pa, pb


@njit(cache=True)
def scan_day_transitions(ts: np.ndarray, bid: np.ndarray,
                          pivot_above: np.ndarray, pivot_below: np.ndarray,
                          run_len: int, start_idx: int):
    """For each tick >= start_idx, call transition_at and return event arrays
       (event_tick_idx, direction, t1, t2, t3) for all events with direction != 0."""
    n = ts.shape[0]
    cap = n
    ev_idx = np.zeros(cap, dtype=np.int64)
    ev_dir = np.zeros(cap, dtype=np.int64)
    ev_t1  = np.zeros(cap, dtype=np.int64)
    ev_t2  = np.zeros(cap, dtype=np.int64)
    ev_t3  = np.zeros(cap, dtype=np.int64)
    k = 0
    for i in range(start_idx, n):
        direction, conf, t1, t2, t3 = transition_at(
            bid, ts, i, pivot_above[i], pivot_below[i], run_len)
        if direction != 0 and conf >= 0.3:
            ev_idx[k] = i; ev_dir[k] = direction
            ev_t1[k] = t1; ev_t2[k] = t2; ev_t3[k] = t3
            k += 1
    return ev_idx[:k].copy(), ev_dir[:k].copy(), ev_t1[:k].copy(), ev_t2[:k].copy(), ev_t3[:k].copy()


def _load_tight_matches() -> pd.DataFrame:
    """Re-derive tight matches (lag ≤ 30 min, same side) from legs + exp_B_entries."""
    legs = pd.read_csv(RESULTS / "selected_legs.csv")
    causals = pd.read_csv(RESULTS / "exp_B_entries.csv")
    tight = []
    for d in sorted(legs["date"].unique()):
        L = legs[legs["date"] == d].sort_values("entry_ns").reset_index(drop=True)
        C = causals[causals["date"] == d].sort_values("entry_ns").reset_index(drop=True)
        used_l = np.zeros(len(L), dtype=bool)
        for _, c in C.iterrows():
            for li, leg in L.iterrows():
                if used_l[li]: continue
                if int(leg["side"]) != int(c["side"]): continue
                if int(c["entry_ns"]) < int(leg["entry_ns"]): continue
                if int(c["entry_ns"]) > int(leg["entry_ns"]) + 1800 * 1_000_000_000: continue
                used_l[li] = True
                tight.append({
                    "date": d,
                    "leg_entry_ns": int(leg["entry_ns"]),
                    "leg_side": int(leg["side"]),
                    "leg_pnl": float(leg["pnl_pip"]),
                })
                break
    return pd.DataFrame(tight)


def main() -> int:
    t0 = time.time()
    # Warmup
    dummy_ts = np.array([0, 1_000_000_000], dtype=np.int64)
    dummy_bid = np.array([1.0, 1.0001])
    _ = transition_at(dummy_bid, dummy_ts, 1, -1.0, -1.0)
    tight = _load_tight_matches()
    print(f"Tight-matched legs: {len(tight)}")
    # Alternatively we use ALL 1300 oracle legs as targets for early-detection
    legs = pd.read_csv(RESULTS / "selected_legs.csv")
    # Run per-day: at each tick, evaluate transition_at; record events
    rng = np.random.default_rng(42)
    detect_per_leg = []
    fp_per_day = []
    tag_coverage = {"T1": [], "T2": [], "T3": []}
    for di, d in enumerate(sorted(legs["date"].unique())):
        try:
            ts, bid, ask = load_day(d)
        except Exception:
            continue
        _, bl5, blo5, bhi5, _, _ = aggregate_bars(ts, bid, 300)
        pl5, ph5 = identify_pivots(blo5, bhi5, CONFIRM_BARS)
        pa_arr, pb_arr = _pivot_prices_bulk(ts, bid, bl5, blo5, bhi5, pl5, ph5)
        leg_rows = legs[legs["date"] == d]
        n = ts.shape[0]
        ev_idx, ev_dir, ev_t1, ev_t2, ev_t3 = scan_day_transitions(
            ts, bid, pa_arr, pb_arr, RUN_LEN, 60)
        day_events_long = [(int(ev_idx[i]), int(ev_t1[i]), int(ev_t2[i]), int(ev_t3[i]))
                           for i in range(len(ev_idx)) if ev_dir[i] == +1]
        day_events_short = [(int(ev_idx[i]), int(ev_t1[i]), int(ev_t2[i]), int(ev_t3[i]))
                            for i in range(len(ev_idx)) if ev_dir[i] == -1]
        # Match events to legs (within 30s of leg_start)
        matched = 0
        used_events_long = set(); used_events_short = set()
        tags_fired = {"T1": 0, "T2": 0, "T3": 0}
        for _, leg in leg_rows.iterrows():
            entry_ns = int(leg["entry_ns"])
            side = int(leg["side"])
            # leg start tick
            start_idx = _tick_idx_at(ts, entry_ns)
            # window [start_idx - 60s, start_idx + 30s]
            w_lo_ns = ts[start_idx] - np.int64(60 * 1_000_000_000) if start_idx < n else 0
            w_hi_ns = ts[start_idx] + np.int64(30 * 1_000_000_000) if start_idx < n else 0
            events = day_events_long if side == +1 else day_events_short
            found = False
            for ei, (ii, t1, t2, t3) in enumerate(events):
                if ts[ii] < w_lo_ns: continue
                if ts[ii] > w_hi_ns: break
                if side == +1 and ei in used_events_long: continue
                if side == -1 and ei in used_events_short: continue
                found = True
                tags_fired["T1"] += t1
                tags_fired["T2"] += t2
                tags_fired["T3"] += t3
                if side == +1: used_events_long.add(ei)
                else: used_events_short.add(ei)
                break
            detect_per_leg.append({"date": d, "side": side,
                                     "leg_pnl": float(leg["pnl_pip"]),
                                     "detected": found})
        # Count false positives (events not within 5 min of any leg)
        all_events = [(ii, +1) for (ii, *_t) in day_events_long] + \
                     [(ii, -1) for (ii, *_t) in day_events_short]
        fp = 0
        for ii, dr in all_events:
            # Check if within 5 min of any leg entry of SAME side
            near = False
            buf = 300 * 1_000_000_000
            for _, leg in leg_rows[leg_rows["side"] == dr].iterrows():
                if abs(ts[ii] - int(leg["entry_ns"])) <= buf:
                    near = True; break
            if not near:
                fp += 1
        fp_per_day.append({"date": d, "fp_count": fp,
                            "n_events": len(all_events)})
        if (di + 1) % 25 == 0:
            print(f"  [{di+1}] {d} fp={fp} events={len(all_events)}", flush=True)
    det_df = pd.DataFrame(detect_per_leg)
    fp_df = pd.DataFrame(fp_per_day)
    det_df.to_csv(RESULTS / "transition_detection.csv", index=False)
    fp_df.to_csv(RESULTS / "transition_fp_per_day.csv", index=False)
    detection_rate = det_df["detected"].mean()
    mean_fp = fp_df["fp_count"].mean()
    print(f"\n[TransitionRecognizer] detection rate = {detection_rate:.1%}")
    print(f"[TransitionRecognizer] mean FP per day = {mean_fp:.1f}")
    print(f"Done in {time.time()-t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
