"""
Movement persistence — independent of entry selection.

For every tick on every day (sub-sampled), we compute the first-passage
outcome of the bid under a grid of (X, Y) targets in pips. "Up" direction:
  outcome = +1 if bid rises X pips before falling Y pips from current level
  outcome = -1 if bid falls Y pips first
  outcome = 0 if neither within 4 hours

Separately, we compute conditional persistence: given bid has just moved
+D pips in the last 60 seconds, what is the probability of reaching +X
before -Y over the next 4 hours?

Data-driven SL/TP geometry: for each (D, X, Y), the empirical P(hit X
before Y) and expected PnL per fire are reported. We can then back out
what the data actually says about reasonable SL / TP sizes — rather than
assuming 10 / 30 or similar.

Outputs:
  results/persistence_unconditional.csv   P(+X before -Y | random tick)
  results/persistence_conditional_D5.csv  P(+X before -Y | bid up 5p in 60s)
  results/persistence_conditional_D10.csv  (same, D=10)

All experiments run only on COMPLETE sessions to keep comparability.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from numba import njit

CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")

PIP = 1e-4
HORIZON_NS = np.int64(4 * 3600 * 1_000_000_000)   # 4-hour horizon
SAMPLE_EVERY = 60  # 1-per-60-ticks sub-sampling (~ 1-per-30-s typical)
DIRECTIONS = (+1, -1)
X_GRID = (5, 8, 10, 15, 20, 30, 40, 60)   # target in pips (reach +X in direction)
Y_GRID = (3, 5, 8, 10, 15, 20, 30)         # stop in pips (reach -Y before +X)
D_CONDITIONALS = (5, 10, 15)               # pre-move pip thresholds for conditional analysis


@njit(cache=True)
def first_passage_direction(bid: np.ndarray, ask: np.ndarray, ts: np.ndarray,
                            start_idx: int, direction: int,
                            target_pips: float, stop_pips: float,
                            horizon_ns: np.int64) -> int:
    """
    direction = +1: start at ask[start_idx], win if bid goes up target_pips first,
                    lose if bid goes down stop_pips first. 0 if neither within horizon.
    direction = -1: start at bid[start_idx], win if bid goes down target_pips first.
    """
    n = bid.shape[0]
    if start_idx + 1 >= n: return 0
    end_ns = ts[start_idx] + horizon_ns
    if direction == +1:
        entry_px = ask[start_idx]
        win_level  = entry_px + target_pips * PIP
        lose_level = entry_px - stop_pips * PIP
        for t in range(start_idx + 1, n):
            if ts[t] > end_ns: return 0
            if bid[t] >= win_level: return +1
            if bid[t] <= lose_level: return -1
        return 0
    else:
        entry_px = bid[start_idx]
        win_level  = entry_px - target_pips * PIP
        lose_level = entry_px + stop_pips * PIP
        for t in range(start_idx + 1, n):
            if ts[t] > end_ns: return 0
            if bid[t] <= win_level: return +1  # we 'win' the short
            if ask[t] >= lose_level: return -1
        return 0


@njit(cache=True)
def process_day_unconditional(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                              target_pips_arr: np.ndarray, stop_pips_arr: np.ndarray,
                              sample_every: int, horizon_ns: np.int64):
    """For each (target, stop) in the pair-wise grid, count outcomes."""
    n = bid.shape[0]
    nX = target_pips_arr.shape[0]
    nY = stop_pips_arr.shape[0]
    win_up = np.zeros((nX, nY), dtype=np.int64)
    lose_up = np.zeros((nX, nY), dtype=np.int64)
    neither_up = np.zeros((nX, nY), dtype=np.int64)
    win_dn = np.zeros((nX, nY), dtype=np.int64)
    lose_dn = np.zeros((nX, nY), dtype=np.int64)
    neither_dn = np.zeros((nX, nY), dtype=np.int64)
    total_samples = 0
    for s in range(0, n, sample_every):
        if s + 1 >= n: break
        total_samples += 1
        for xi in range(nX):
            for yi in range(nY):
                X = target_pips_arr[xi]; Y = stop_pips_arr[yi]
                o = first_passage_direction(bid, ask, ts, s, +1, X, Y, horizon_ns)
                if o == +1: win_up[xi, yi] += 1
                elif o == -1: lose_up[xi, yi] += 1
                else: neither_up[xi, yi] += 1
                o = first_passage_direction(bid, ask, ts, s, -1, X, Y, horizon_ns)
                if o == +1: win_dn[xi, yi] += 1
                elif o == -1: lose_dn[xi, yi] += 1
                else: neither_dn[xi, yi] += 1
    return win_up, lose_up, neither_up, win_dn, lose_dn, neither_dn, total_samples


@njit(cache=True)
def process_day_conditional(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                            D_pips: float, D_window_s: int,
                            target_pips_arr: np.ndarray, stop_pips_arr: np.ndarray,
                            horizon_ns: np.int64):
    """Same grid, but only fire on ticks where bid moved +D pips in last D_window_s.
       We also fire -D (short conditional).

       The 'detection' tick is where the D-move completes. From THAT tick we measure
       whether price continues in the direction (win) or reverses (lose)."""
    n = bid.shape[0]
    nX = target_pips_arr.shape[0]
    nY = stop_pips_arr.shape[0]
    win_up = np.zeros((nX, nY), dtype=np.int64)
    lose_up = np.zeros((nX, nY), dtype=np.int64)
    neither_up = np.zeros((nX, nY), dtype=np.int64)
    win_dn = np.zeros((nX, nY), dtype=np.int64)
    lose_dn = np.zeros((nX, nY), dtype=np.int64)
    neither_dn = np.zeros((nX, nY), dtype=np.int64)
    fires_up = 0
    fires_dn = 0
    D_thresh = D_pips * PIP
    win_ns = D_window_s * 1_000_000_000
    # Sliding window to find the min/max in last D_window_s
    lo_idx = 0
    cooldown = 0
    for i in range(1, n):
        while lo_idx < i and (ts[i] - ts[lo_idx]) > win_ns:
            lo_idx += 1
        if i - lo_idx < 5:
            continue
        # find min and max of bid[lo_idx..i]
        lo = bid[lo_idx]; hi = bid[lo_idx]
        for k in range(lo_idx + 1, i + 1):
            if bid[k] < lo: lo = bid[k]
            if bid[k] > hi: hi = bid[k]
        # up fire: bid[i] >= lo + D_thresh AND bid[i] is >= previous tick in window (impulse ending now)
        if bid[i] - lo >= D_thresh:
            if cooldown <= 0:
                fires_up += 1
                for xi in range(nX):
                    for yi in range(nY):
                        X = target_pips_arr[xi]; Y = stop_pips_arr[yi]
                        o = first_passage_direction(bid, ask, ts, i, +1, X, Y, horizon_ns)
                        if o == +1: win_up[xi, yi] += 1
                        elif o == -1: lose_up[xi, yi] += 1
                        else: neither_up[xi, yi] += 1
                cooldown = 500  # ticks of silence before next fire
        if hi - bid[i] >= D_thresh:
            if cooldown <= 0:
                fires_dn += 1
                for xi in range(nX):
                    for yi in range(nY):
                        X = target_pips_arr[xi]; Y = stop_pips_arr[yi]
                        o = first_passage_direction(bid, ask, ts, i, -1, X, Y, horizon_ns)
                        if o == +1: win_dn[xi, yi] += 1
                        elif o == -1: lose_dn[xi, yi] += 1
                        else: neither_dn[xi, yi] += 1
                cooldown = 500
        if cooldown > 0:
            cooldown -= 1
    return (win_up, lose_up, neither_up, win_dn, lose_dn, neither_dn,
            fires_up, fires_dn)


def main() -> int:
    sess = pd.read_csv(RESULTS / "session_classes.csv")
    complete_dates = set(sess[sess["session_class"] == "COMPLETE"]["date"].tolist())
    files = sorted(CACHE_DIR.rglob("*.parquet"))
    files = [f for f in files if f.stem in complete_dates]
    print(f"{len(files)} COMPLETE sessions", flush=True)

    tgt = np.array(X_GRID, dtype=np.float64)
    stp = np.array(Y_GRID, dtype=np.float64)
    # Warmup
    _ = first_passage_direction(np.array([1.0, 1.0001]), np.array([1.0001, 1.0002]),
                                np.array([0, 1000000000], dtype=np.int64), 0, +1, 5.0, 3.0,
                                np.int64(1_000_000_000))
    _ = process_day_unconditional(np.array([0, 1000000000], dtype=np.int64),
                                  np.array([1.0, 1.0001]), np.array([1.0001, 1.0002]),
                                  tgt, stp, 1, np.int64(1_000_000_000))
    _ = process_day_conditional(np.array([0, 1000000000], dtype=np.int64),
                                np.array([1.0, 1.0001]), np.array([1.0001, 1.0002]),
                                5.0, 60, tgt, stp, np.int64(1_000_000_000))

    # Unconditional across all complete days
    nX = len(X_GRID); nY = len(Y_GRID)
    acc_win_up = np.zeros((nX, nY), dtype=np.int64)
    acc_lose_up = np.zeros((nX, nY), dtype=np.int64)
    acc_neither_up = np.zeros((nX, nY), dtype=np.int64)
    acc_win_dn = np.zeros((nX, nY), dtype=np.int64)
    acc_lose_dn = np.zeros((nX, nY), dtype=np.int64)
    acc_neither_dn = np.zeros((nX, nY), dtype=np.int64)
    acc_samples = 0

    # Conditional per D
    acc_cond = {}
    for D in D_CONDITIONALS:
        acc_cond[D] = dict(w_up=np.zeros((nX, nY), dtype=np.int64),
                            l_up=np.zeros((nX, nY), dtype=np.int64),
                            n_up=np.zeros((nX, nY), dtype=np.int64),
                            w_dn=np.zeros((nX, nY), dtype=np.int64),
                            l_dn=np.zeros((nX, nY), dtype=np.int64),
                            n_dn=np.zeros((nX, nY), dtype=np.int64),
                            fires_up=0, fires_dn=0)

    for i, p in enumerate(files):
        t = pq.read_table(p, columns=["ts_utc", "bid", "ask"])
        ts = t["ts_utc"].to_numpy().astype("datetime64[ns]").astype(np.int64)
        bid = t["bid"].to_numpy().astype(np.float64)
        ask = t["ask"].to_numpy().astype(np.float64)
        if bid.shape[0] < 1000: continue
        wu, lu, nu, wd, ld, nd, samples = process_day_unconditional(
            ts, bid, ask, tgt, stp, SAMPLE_EVERY, HORIZON_NS)
        acc_win_up += wu; acc_lose_up += lu; acc_neither_up += nu
        acc_win_dn += wd; acc_lose_dn += ld; acc_neither_dn += nd
        acc_samples += samples
        for D in D_CONDITIONALS:
            wu, lu, nu, wd, ld, nd, fu, fd = process_day_conditional(
                ts, bid, ask, float(D), 60, tgt, stp, HORIZON_NS)
            a = acc_cond[D]
            a["w_up"] += wu; a["l_up"] += lu; a["n_up"] += nu
            a["w_dn"] += wd; a["l_dn"] += ld; a["n_dn"] += nd
            a["fires_up"] += fu; a["fires_dn"] += fd
        if (i + 1) % 25 == 0 or i == len(files) - 1:
            print(f"  [{i+1}/{len(files)}] {p.stem}", flush=True)

    # Build output tables
    def build_rows(w, l, n, denom, dir_label):
        rows = []
        for xi, X in enumerate(X_GRID):
            for yi, Y in enumerate(Y_GRID):
                nw = int(w[xi, yi]); nl = int(l[xi, yi]); nn = int(n[xi, yi])
                tot = nw + nl + nn
                if tot == 0: continue
                p_win = nw / tot if tot else 0
                # Expected PnL per fire (in pips), modelling actual SL/TP exits:
                # Winner: +X. Loser: -Y. Neither: +0 (approximation, exits at horizon
                # flat; ignore the fact that mid-of-nowhere pnl is nonzero).
                ev_pips = p_win * X - (nl / tot) * Y if tot else 0
                rows.append({
                    "direction": dir_label,
                    "X_target_pips": X,
                    "Y_stop_pips": Y,
                    "n": tot, "n_win": nw, "n_lose": nl, "n_neither": nn,
                    "p_win": round(p_win, 4),
                    "ev_pips": round(ev_pips, 3),
                })
        return rows

    rows = []
    rows += build_rows(acc_win_up, acc_lose_up, acc_neither_up, acc_samples, "up")
    rows += build_rows(acc_win_dn, acc_lose_dn, acc_neither_dn, acc_samples, "down")
    pd.DataFrame(rows).to_csv(RESULTS / "persistence_unconditional.csv", index=False)

    for D in D_CONDITIONALS:
        a = acc_cond[D]
        rows_D = []
        rows_D += build_rows(a["w_up"], a["l_up"], a["n_up"], a["fires_up"], "up")
        rows_D += build_rows(a["w_dn"], a["l_dn"], a["n_dn"], a["fires_dn"], "down")
        pd.DataFrame(rows_D).to_csv(RESULTS / f"persistence_conditional_D{D}.csv", index=False)
        print(f"\n=== Conditional D={D} pips (fires: up={a['fires_up']}, down={a['fires_dn']}) ===")
        df = pd.DataFrame(rows_D)
        print(df[df["direction"] == "up"].pivot(index="X_target_pips", columns="Y_stop_pips", values="ev_pips").round(2).to_string())

    # Report best (X, Y) per table
    def best_of(path):
        df = pd.read_csv(RESULTS / path)
        best = df.sort_values("ev_pips", ascending=False).head(10)
        return best

    print("\n=== unconditional best 10 ===")
    print(best_of("persistence_unconditional.csv").to_string(index=False))
    for D in D_CONDITIONALS:
        print(f"\n=== conditional D={D} best 10 ===")
        print(best_of(f"persistence_conditional_D{D}.csv").to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
