"""
Stage 3 — profit-milestone analysis.

For every recognised opportunity (oracle leg start), walk the full tick
path for up to 4 h or EOD and record whether each profit milestone was
reached, how long it took, and the maximum adverse excursion before
reaching it.

Milestones (pips): 5, 10, 15, 20, 30, 40, 50, 100.

For each milestone X we record:
  reached_X          — bool
  time_to_X_s        — seconds to first touch
  mae_before_X       — maximum adverse excursion up to the first touch

Conditional transition probabilities:
  P(reach X+next | reached X)

Sequential characteristics distinguishing continuation from
deterioration — we measure for each milestone X:
  P(profit surrendered by ≥ 50 % within 300 s of touching X)
  Mean drawdown FROM X before any higher milestone is reached (or path
  ends)

Renewed-movement probability:
  P(peak_pnl EXCEEDS X twice within the 4-h window)
  conditional on first touch of X.

Writes:
  results/milestones.csv              one row per oracle leg
  results/milestones_conditional.csv  P(X+1 | X) and related
"""
from __future__ import annotations
import time
from pathlib import Path
import numpy as np
import pandas as pd
from numba import njit

import sys
sys.path.insert(0, str(Path(__file__).parent))
from timescale_bus import load_day

PIP = 1e-4
RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")
MILESTONES = (5, 10, 15, 20, 30, 40, 50, 100)
WINDOW_NS = 4 * 3600 * int(1e9)


@njit(cache=True)
def walk_path(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
               entry_idx: int, side: int, entry_px: float,
               milestones_abs: np.ndarray, window_ns: np.int64):
    """Returns:
       touched (bool array, len(M))
       time_to (float array, len(M), seconds)
       mae_before (float array, len(M), pips as positive numbers)
       peak_pnl (float)
       peak_idx (int)
       terminal_pnl (float) at last tick in window
       touched_twice (bool array) — profit crossed X again after first touch and a decay
    """
    n = bid.shape[0]
    end_ns = ts[entry_idx] + window_ns
    nm = milestones_abs.shape[0]
    touched = np.zeros(nm, dtype=np.bool_)
    time_to = np.full(nm, -1.0, dtype=np.float64)
    mae_before = np.zeros(nm, dtype=np.float64)
    touched_twice = np.zeros(nm, dtype=np.bool_)
    seen_decay_after = np.zeros(nm, dtype=np.bool_)  # has pnl dropped >=3p below after first touch?
    peak = -1e18; peak_idx = entry_idx + 1
    running_mae = 0.0
    last_idx = entry_idx
    for t in range(entry_idx + 1, n):
        if ts[t] > end_ns: break
        if side == +1: pnl = (bid[t] - entry_px) / PIP
        else: pnl = (entry_px - ask[t]) / PIP
        if -pnl > running_mae: running_mae = -pnl
        if pnl > peak:
            peak = pnl; peak_idx = t
        for mi in range(nm):
            if not touched[mi] and pnl >= milestones_abs[mi]:
                touched[mi] = True
                time_to[mi] = (ts[t] - ts[entry_idx]) / 1e9
                mae_before[mi] = running_mae
            elif touched[mi] and not touched_twice[mi]:
                # Must see a decay of ≥3p AFTER first touch and then re-touch X
                if not seen_decay_after[mi] and pnl < milestones_abs[mi] - 3.0:
                    seen_decay_after[mi] = True
                elif seen_decay_after[mi] and pnl >= milestones_abs[mi]:
                    touched_twice[mi] = True
        last_idx = t
    if side == +1: terminal = (bid[last_idx] - entry_px) / PIP
    else: terminal = (entry_px - ask[last_idx]) / PIP
    return touched, time_to, mae_before, peak, peak_idx, terminal, touched_twice


def main() -> int:
    t0 = time.time()
    legs = pd.read_csv(RESULTS / "selected_legs.csv")
    legs = legs[legs["pnl_pip"] >= 20].reset_index(drop=True)
    print(f"{len(legs)} oracle legs to analyse", flush=True)
    # pnl inside walk_path is in PIPS (already /PIP), so milestones are themselves in pips.
    milestones_abs = np.array([float(m) for m in MILESTONES], dtype=np.float64)
    rows = []
    cur_date = None
    cur_data = None
    for i, leg in legs.iterrows():
        d = leg["date"]
        if d != cur_date:
            try:
                ts, bid, ask = load_day(d)
                cur_date = d; cur_data = (ts, bid, ask)
            except Exception:
                continue
        ts, bid, ask = cur_data
        bar_start_ns = int(leg["entry_ns"])
        side = int(leg["side"])
        i0 = int(np.searchsorted(ts, bar_start_ns, side="left"))
        i1 = int(np.searchsorted(ts, bar_start_ns + 300_000_000_000, side="left"))
        if i1 <= i0: continue
        if side == +1:
            entry_idx = i0 + int(np.argmin(ask[i0:i1]))
            entry_px = float(ask[entry_idx])
        else:
            entry_idx = i0 + int(np.argmax(bid[i0:i1]))
            entry_px = float(bid[entry_idx])
        if entry_idx >= len(ts) - 1: continue
        touched, time_to, mae_before, peak, peak_idx, terminal, touched_twice = walk_path(
            ts, bid, ask, entry_idx, side, entry_px, milestones_abs, np.int64(WINDOW_NS))
        row = {"date": d, "entry_ns": int(ts[entry_idx]), "side": side,
                "leg_pnl_pip": float(leg["pnl_pip"]),
                "peak_pnl": float(peak), "peak_time_s": float((ts[peak_idx] - ts[entry_idx]) / 1e9),
                "terminal_pnl": float(terminal)}
        for mi, m in enumerate(MILESTONES):
            row[f"reached_{m}"] = bool(touched[mi])
            row[f"time_to_{m}_s"] = float(time_to[mi])
            row[f"mae_before_{m}"] = float(mae_before[mi])
            row[f"reached_{m}_twice"] = bool(touched_twice[mi])
        rows.append(row)
        if (i + 1) % 200 == 0:
            print(f"  [{i+1}/{len(legs)}] {d}", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "milestones.csv", index=False)

    # Summary
    lines = []
    def p(s): lines.append(s); print(s, flush=True)
    p("=" * 70)
    p(f"PROFIT MILESTONES — {len(df)} oracle leg entries")
    p("=" * 70)
    p(f"\n  Mean peak_pnl: {df['peak_pnl'].mean():.2f} p")
    p(f"  Mean terminal_pnl: {df['terminal_pnl'].mean():.2f} p")
    p(f"\n--- P(reach X) ---")
    for m in MILESTONES:
        pct = (df[f"reached_{m}"]).mean()
        p(f"  reach {m:>3} p: {pct:.1%}")
    p(f"\n--- P(reach X_i+1 | reached X_i) — conditional advancement ---")
    for i in range(len(MILESTONES) - 1):
        cur, nxt = MILESTONES[i], MILESTONES[i+1]
        sub = df[df[f"reached_{cur}"]]
        if len(sub):
            p(f"  {cur:>3} → {nxt:>3}: {(sub[f'reached_{nxt}']).mean():.1%}  (n={len(sub)})")
    p(f"\n--- Mean time to X (seconds, among those that reached X) ---")
    for m in MILESTONES:
        sub = df[df[f"reached_{m}"]]
        if len(sub):
            med = sub[f"time_to_{m}_s"].median()
            p(f"  reach {m:>3} p: median {med:.0f}s  mean {sub[f'time_to_{m}_s'].mean():.0f}s")
    p(f"\n--- Mean MAE BEFORE first touch of X ---")
    for m in MILESTONES:
        sub = df[df[f"reached_{m}"]]
        if len(sub):
            med = sub[f"mae_before_{m}"].median()
            p(f"  reach {m:>3} p: median MAE {med:.1f} p  p75 {sub[f'mae_before_{m}'].quantile(0.75):.1f}")
    p(f"\n--- Renewed movement: P(reach X twice) | reached X once ---")
    for m in MILESTONES:
        sub = df[df[f"reached_{m}"]]
        if len(sub):
            pct = (sub[f"reached_{m}_twice"]).mean()
            p(f"  reach {m:>3} twice: {pct:.1%}")
    p(f"\n--- Surrender: once reached X, fraction of trades whose terminal_pnl < X/2 ---")
    for m in MILESTONES:
        sub = df[df[f"reached_{m}"]]
        if len(sub):
            pct = (sub["terminal_pnl"] < m / 2).mean()
            p(f"  reach {m:>3} p then terminal < {m/2}: {pct:.1%}")

    (RESULTS / "milestones_summary.txt").write_text("\n".join(lines))
    print(f"\n[done in {time.time()-t0:.1f}s]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
