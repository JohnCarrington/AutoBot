"""
Attribution: isolate where available profit is lost.

Four experiments on the same days, one row per (entry, day, variant):
  A  hindsight entry  +  hindsight exit    — oracle ceiling
  B  causal entry     +  hindsight exit    — exit is best achievable from a given entry
  C  hindsight entry  +  causal exit       — SL/TP/trail from the oracle's entry
  D  causal entry     +  causal exit       — the live-strategy result

For B, every causal entry (including false positives) incurs the full
hindsight-exit result (which can be negative if the evaluation window
contains no favourable path).

Causal machinery under evaluation: V1 D=8 SL=12 TP=60 trail(arm=25 step=15)
session 07-20 UTC, max 3 trades/day, rolling anchor 1000 ticks, 2-tick confirm.
This was the best-performing V1 config (+0.76 / −0.88 / +1.45 pips/day).

Evaluation window per entry: from entry_ns to min(entry_ns + 4h, EOD UTC).

Outputs:
  results/exp_A_B_C_D_per_day.csv   per-day totals
  results/exp_B_entries.csv         every causal entry + hindsight-exit result
  results/exp_C_entries.csv         every oracle entry + causal-exit result
  results/exp_entry_match.csv       causal→oracle matching for breakdown
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from numba import njit

sys.path.insert(0, str(Path(__file__).parent))

CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")

PIP = 1e-4
EVAL_WINDOW_S = 4 * 3600
DAY_END_H_UTC = 24       # EOD boundary (use the end of the UTC day)

# Causal machinery config (V1, best)
CAUSAL_CFG = dict(
    anchor_ticks=1000, confirm_ticks=2, D_pips=8,
    sl_pips=12.0, tp_pips=60.0,
    trail_arm_pips=25.0, trail_step_pips=15.0,
    session_start_h=7, session_end_h=20,
    max_trades_per_day=3,
)


# ---------------------------------------------------------------------
# Numba kernels
# ---------------------------------------------------------------------

@njit(cache=True)
def causal_entries_v1(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                      anchor_ticks: int, confirm_ticks: int, D_pips: float,
                      session_start_h: int, session_end_h: int,
                      max_trades_per_day: int) -> tuple[np.ndarray, np.ndarray, int]:
    """
    Return (entry_idx, side) for every machinery signal that WOULD fire, no exit logic.
    Max N per day; still gated by session.

    We also enforce: only one entry at a time (we can't fire a new one while a hypothetical
    open position is still active). For attribution we assume each entry starts a NEW
    position (ignore prior ones). So this is a 'best-case entry-only' rendering.
    """
    n = bid.shape[0]
    idx_buf = np.zeros(n, dtype=np.int64)
    side_buf = np.zeros(n, dtype=np.int64)
    k = 0
    trades_today = 0
    day_ns = np.int64(24 * 3_600 * 1_000_000_000)
    hour_ns = np.int64(3_600 * 1_000_000_000)
    cur_day = ts[0] // day_ns
    long_streak = 0
    short_streak = 0
    last_entry_idx = -10**9
    min_gap_ticks = 500  # ensure non-degenerate re-entry
    for i in range(anchor_ticks, n):
        d = ts[i] // day_ns
        if d != cur_day:
            cur_day = d
            trades_today = 0
            long_streak = 0
            short_streak = 0
            last_entry_idx = -10**9
        hour = (ts[i] // hour_ns) % 24
        in_session = (hour >= session_start_h) and (hour < session_end_h)
        if not in_session: continue
        if trades_today >= max_trades_per_day: continue
        if i - last_entry_idx < min_gap_ticks: continue
        lo = 1e18; hi = -1e18
        for j in range(i - anchor_ticks, i):
            if bid[j] < lo: lo = bid[j]
            if bid[j] > hi: hi = bid[j]
        d_abs = D_pips * PIP
        if bid[i] > lo + d_abs:
            long_streak += 1; short_streak = 0
        elif bid[i] < hi - d_abs:
            short_streak += 1; long_streak = 0
        else:
            long_streak = 0; short_streak = 0
        if long_streak >= confirm_ticks:
            idx_buf[k] = i; side_buf[k] = +1; k += 1
            trades_today += 1
            long_streak = short_streak = 0
            last_entry_idx = i
        elif short_streak >= confirm_ticks:
            idx_buf[k] = i; side_buf[k] = -1; k += 1
            trades_today += 1
            long_streak = short_streak = 0
            last_entry_idx = i
    return idx_buf[:k].copy(), side_buf[:k].copy(), k


@njit(cache=True)
def hindsight_exit_pnl_pip(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                           entry_idx: int, side: int,
                           eval_window_ns: np.int64) -> tuple[float, int]:
    """Best exit within the evaluation window. Returns (pnl_pip, exit_tick_idx)."""
    n = bid.shape[0]
    entry_ns = ts[entry_idx]
    if side == +1:
        entry_px = ask[entry_idx]
    else:
        entry_px = bid[entry_idx]
    # Window bound
    end_ns = entry_ns + eval_window_ns
    # Also bound to end of UTC day
    day_ns = np.int64(24 * 3_600 * 1_000_000_000)
    day_end_ns = (ts[entry_idx] // day_ns + 1) * day_ns
    if day_end_ns < end_ns:
        end_ns = day_end_ns
    best_pnl = -1e18
    best_idx = entry_idx + 1
    for t in range(entry_idx + 1, n):
        if ts[t] > end_ns:
            break
        if side == +1:
            pnl = (bid[t] - entry_px) / PIP
        else:
            pnl = (entry_px - ask[t]) / PIP
        if pnl > best_pnl:
            best_pnl = pnl
            best_idx = t
    # If the window saw zero later ticks, exit immediately at entry (-spread)
    if best_pnl < -1e17:
        if side == +1:
            best_pnl = (bid[entry_idx] - entry_px) / PIP
        else:
            best_pnl = (entry_px - ask[entry_idx]) / PIP
    return best_pnl, best_idx


@njit(cache=True)
def causal_exit_pnl_pip(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                        entry_idx: int, side: int,
                        sl_pips: float, tp_pips: float,
                        trail_arm_pips: float, trail_step_pips: float,
                        session_end_h: int) -> tuple[float, int, int]:
    """Run machinery SL/TP/trail from entry_idx. Returns (pnl_pip, exit_idx, exit_reason).
       exit_reason: 0 tp, 1 sl, 2 eod, 4 session_end."""
    n = bid.shape[0]
    entry_ns = ts[entry_idx]
    if side == +1:
        entry_px = ask[entry_idx]
        sl_px = entry_px - sl_pips * PIP
        tp_px = entry_px + tp_pips * PIP
    else:
        entry_px = bid[entry_idx]
        sl_px = entry_px + sl_pips * PIP
        tp_px = entry_px - tp_pips * PIP
    peak_fav = 0.0
    hour_ns = np.int64(3_600 * 1_000_000_000)
    day_ns = np.int64(24 * 3_600 * 1_000_000_000)
    for i in range(entry_idx + 1, n):
        hour = (ts[i] // hour_ns) % 24
        same_day = (ts[i] // day_ns) == (entry_ns // day_ns)
        if side == +1:
            fav = bid[i] - entry_px
            if fav > peak_fav:
                peak_fav = fav
                if fav >= trail_arm_pips * PIP:
                    new_sl = entry_px + peak_fav - trail_step_pips * PIP
                    if new_sl > sl_px: sl_px = new_sl
            if bid[i] <= sl_px:
                return (bid[i] - entry_px) / PIP, i, 1
            if bid[i] >= tp_px:
                return (bid[i] - entry_px) / PIP, i, 0
            if (hour >= session_end_h) and same_day:
                return (bid[i] - entry_px) / PIP, i, 4
            if not same_day:
                return (bid[i] - entry_px) / PIP, i, 2
        else:
            fav = entry_px - ask[i]
            if fav > peak_fav:
                peak_fav = fav
                if fav >= trail_arm_pips * PIP:
                    new_sl = entry_px - peak_fav + trail_step_pips * PIP
                    if new_sl < sl_px: sl_px = new_sl
            if ask[i] >= sl_px:
                return (entry_px - ask[i]) / PIP, i, 1
            if ask[i] <= tp_px:
                return (entry_px - ask[i]) / PIP, i, 0
            if (hour >= session_end_h) and same_day:
                return (entry_px - ask[i]) / PIP, i, 4
            if not same_day:
                return (entry_px - ask[i]) / PIP, i, 2
    # End of day
    if side == +1:
        return (bid[-1] - entry_px) / PIP, n - 1, 2
    return (entry_px - ask[-1]) / PIP, n - 1, 2


# ---------------------------------------------------------------------
# Day-level driver
# ---------------------------------------------------------------------

def leg_start_tick_idx(ts, bid, ask, entry_ns, side):
    """Oracle convention: for long, leg_start = argmin(ask) in the first 5-min bar
       containing entry_ns. For short, argmax(bid)."""
    i0 = int(np.searchsorted(ts, entry_ns, side="left"))
    bar_ns = int(300 * 1e9)
    i1 = int(np.searchsorted(ts, entry_ns + bar_ns, side="left"))
    if i1 <= i0:
        return i0 if i0 < len(bid) else -1
    if side == +1:
        return i0 + int(np.argmin(ask[i0:i1]))
    return i0 + int(np.argmax(bid[i0:i1]))


def leg_hindsight_pnl(ts, bid, ask, leg_row):
    """Replay oracle entry + oracle exit for one leg to get its hindsight pnl (==leg_pnl_pip).
       Here we recompute from tick data for verification and to locate the exit tick."""
    side = int(leg_row["side"])
    entry_idx = leg_start_tick_idx(ts, bid, ask, int(leg_row["entry_ns"]), side)
    # For A, exit = leg_end bar's best bid (long) or ask (short)
    exit_ns = int(leg_row["exit_ns"])
    x0 = int(np.searchsorted(ts, exit_ns - 299 * int(1e9), side="left"))
    x1 = int(np.searchsorted(ts, exit_ns + int(1e9), side="right"))
    x0 = max(x0, entry_idx + 1); x1 = max(x1, x0 + 1)
    x1 = min(x1, len(bid))
    if side == +1:
        entry_px = ask[entry_idx]
        exit_idx = x0 + int(np.argmax(bid[x0:x1]))
        pnl = (bid[exit_idx] - entry_px) / PIP
    else:
        entry_px = bid[entry_idx]
        exit_idx = x0 + int(np.argmin(ask[x0:x1]))
        pnl = (entry_px - ask[exit_idx]) / PIP
    return pnl, entry_idx, exit_idx


def process_day(date: str, legs_df: pd.DataFrame, cfg: dict) -> dict:
    yr = date[:4]
    path = CACHE_DIR / yr / f"{date}.parquet"
    if not path.exists():
        return None
    t = pq.read_table(path, columns=["ts_utc", "bid", "ask"])
    ts  = t["ts_utc"].to_numpy().astype("datetime64[ns]").astype(np.int64)
    bid = t["bid"].to_numpy().astype(np.float64)
    ask = t["ask"].to_numpy().astype(np.float64)
    eval_window_ns = np.int64(EVAL_WINDOW_S * 1_000_000_000)
    legs_today = legs_df[legs_df["date"] == date]
    # ---- Experiment A: hindsight entry + hindsight exit (per leg) ----
    A_total = 0.0
    oracle_legs: list[dict] = []
    for _, leg in legs_today.iterrows():
        pnl, e_idx, x_idx = leg_hindsight_pnl(ts, bid, ask, leg)
        A_total += pnl
        oracle_legs.append({
            "entry_idx": e_idx, "exit_idx": x_idx,
            "entry_ns": int(ts[e_idx]), "exit_ns": int(ts[x_idx]),
            "side": int(leg["side"]), "A_pnl": pnl,
        })
    # ---- Causal entries ----
    entry_idxs, sides, n_entries = causal_entries_v1(
        ts, bid, ask,
        cfg["anchor_ticks"], cfg["confirm_ticks"], cfg["D_pips"],
        cfg["session_start_h"], cfg["session_end_h"], cfg["max_trades_per_day"],
    )
    # ---- Experiments B and D per causal entry ----
    B_total = 0.0
    D_total = 0.0
    causal_rows = []
    for k in range(n_entries):
        e_idx = int(entry_idxs[k])
        s = int(sides[k])
        B_pnl, B_exit_idx = hindsight_exit_pnl_pip(ts, bid, ask, e_idx, s, eval_window_ns)
        D_pnl, D_exit_idx, D_reason = causal_exit_pnl_pip(
            ts, bid, ask, e_idx, s,
            cfg["sl_pips"], cfg["tp_pips"],
            cfg["trail_arm_pips"], cfg["trail_step_pips"],
            cfg["session_end_h"],
        )
        B_total += B_pnl
        D_total += D_pnl
        causal_rows.append({
            "date": date,
            "entry_idx": e_idx, "side": s,
            "entry_ns": int(ts[e_idx]),
            "B_pnl": B_pnl, "B_exit_idx": int(B_exit_idx),
            "D_pnl": D_pnl, "D_exit_idx": int(D_exit_idx),
            "D_reason": int(D_reason),
        })
    # ---- Experiment C: oracle entry + causal exit (per leg) ----
    C_total = 0.0
    c_rows = []
    for ol in oracle_legs:
        C_pnl, C_exit_idx, C_reason = causal_exit_pnl_pip(
            ts, bid, ask, ol["entry_idx"], ol["side"],
            cfg["sl_pips"], cfg["tp_pips"],
            cfg["trail_arm_pips"], cfg["trail_step_pips"],
            cfg["session_end_h"],
        )
        C_total += C_pnl
        c_rows.append({
            "date": date,
            "entry_idx": ol["entry_idx"], "side": ol["side"],
            "entry_ns": ol["entry_ns"],
            "A_pnl": ol["A_pnl"],
            "C_pnl": C_pnl, "C_exit_idx": int(C_exit_idx),
            "C_reason": int(C_reason),
        })
    return {
        "date": date,
        "A_total": A_total,
        "B_total": B_total,
        "C_total": C_total,
        "D_total": D_total,
        "n_oracle_legs": len(oracle_legs),
        "n_causal_entries": int(n_entries),
        "oracle_legs": oracle_legs,
        "causal_rows": causal_rows,
        "c_rows": c_rows,
    }


def main() -> int:
    legs_df = pd.read_csv(RESULTS / "selected_legs.csv")
    all_dates = sorted({p.stem for p in CACHE_DIR.rglob("*.parquet")})
    print(f"{len(all_dates)} days, {len(legs_df)} legs", flush=True)
    # Warmup JIT
    dummy = np.array([0, 1], dtype=np.int64)
    _ = causal_entries_v1(dummy, np.array([1.0, 1.0001]), np.array([1.0001, 1.0002]),
                          1, 1, 1.0, 0, 24, 1)
    _ = hindsight_exit_pnl_pip(dummy, np.array([1.0, 1.0001]), np.array([1.0001, 1.0002]),
                               0, 1, np.int64(1_000_000_000))
    _ = causal_exit_pnl_pip(dummy, np.array([1.0, 1.0001]), np.array([1.0001, 1.0002]),
                            0, 1, 10, 20, 15, 10, 24)
    day_rows = []
    causal_entries_all = []
    oracle_entries_all = []
    for i, d in enumerate(all_dates):
        r = process_day(d, legs_df, CAUSAL_CFG)
        if r is None: continue
        day_rows.append({k: r[k] for k in ("date", "A_total", "B_total", "C_total", "D_total",
                                              "n_oracle_legs", "n_causal_entries")})
        for cr in r["causal_rows"]:
            causal_entries_all.append(cr)
        for cr in r["c_rows"]:
            oracle_entries_all.append(cr)
        if (i + 1) % 50 == 0 or i == len(all_dates) - 1:
            print(f"  [{i+1}/{len(all_dates)}] {d}  A={r['A_total']:.0f} "
                  f"B={r['B_total']:.0f} C={r['C_total']:.0f} D={r['D_total']:.0f}",
                  flush=True)
    day_df = pd.DataFrame(day_rows)
    day_df.to_csv(RESULTS / "exp_A_B_C_D_per_day.csv", index=False)
    pd.DataFrame(causal_entries_all).to_csv(RESULTS / "exp_B_entries.csv", index=False)
    pd.DataFrame(oracle_entries_all).to_csv(RESULTS / "exp_C_entries.csv", index=False)
    # Summary (mean pips/day) per year
    day_df["year"] = day_df["date"].str.slice(0, 4)
    print("\n=== mean pips/day by year ===")
    print(day_df.groupby("year")[["A_total", "B_total", "C_total", "D_total"]].mean().round(2).to_string())
    print("\n=== total pips by year ===")
    print(day_df.groupby("year")[["A_total", "B_total", "C_total", "D_total"]].sum().round(0).to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
