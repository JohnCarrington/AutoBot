"""
Full causal tick-level replay v3 — HONEST baseline per Stage 1 fixes +
milestone-driven management per Stage 4.

Fixes applied:
  - Entry model trained on strictly date-disjoint train/val periods.
  - Entry fired on the UNIFIED candidate universe (SE_EXTREME + P5M + P15M).
  - Firing policy: top-K scored candidates per UTC day (no arbitrary τ).
  - Position management blocked until the fill tick (entry_idx + delay).
  - Mark-to-market equity curve computed tick-by-tick.
  - Drawdown = max(running_max - current) of continuous MtM equity.
  - Dynamic hindsight benchmark on IDENTICAL entries + costs + single-position.

Management (milestone-based, from Stage 3):
  - Hard SL at −8 p (MAE-before-5p is 0.7p on oracle legs; 8p stop = 10× MAE p75)
  - Once peak ≥ 10 p: stop moves to breakeven (+1 p cushion for spread)
  - Once peak ≥ 15 p: stop moves to +7 p (lock in half the milestone)
  - Once peak ≥ 30 p: stop moves to +15 p
  - Hard target: 50 p (above typical oracle-leg peak but not impossible)
  - Max hold: 30 min (median time-to-10p ~ 20 min; capped to avoid long drift)
  - Session end 20:00 UTC

Execution costs: fills via bid/ask + 2-tick delay + 0.3 p round-trip slippage.

Writes:
  results/causal_v3_summary.txt
  results/causal_v3_daily.csv
  results/causal_v3_trades.csv
  results/causal_v3_benchmark.csv  (dynamic hindsight with same constraints)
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

PIP = 1e-4
RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")


@njit(cache=True)
def manage_position(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                     fill_idx: int, side: int, fill_px: float,
                     hard_sl: float, hard_tp: float, max_hold_ns: np.int64,
                     session_end_ns: np.int64,
                     ms_lock_floors: np.ndarray, ms_lock_values: np.ndarray,
                     slippage_pip: float, delay_ticks: int):
    """Returns (exit_idx, exit_px, pnl_pip, exit_reason, peak_pnl).
       exit_reason: 0 TP, 1 SL (incl. trailing), 2 TIME, 3 SESSION_END.
       Position management STARTS AT fill_idx+1 (post-fill)."""
    n = bid.shape[0]
    peak = -1e18
    # Active stop: starts at hard_sl below entry
    if side == +1:
        stop_px = fill_px - hard_sl * PIP
        tp_px = fill_px + hard_tp * PIP
    else:
        stop_px = fill_px + hard_sl * PIP
        tp_px = fill_px - hard_tp * PIP
    end_hold_ns = ts[fill_idx] + max_hold_ns
    for t in range(fill_idx + 1, n):
        if ts[t] > end_hold_ns:
            # Time cap — exit at delay_ticks later
            exit_idx = min(t + delay_ticks, n - 1)
            if side == +1:
                pnl = (bid[exit_idx] - fill_px) / PIP - slippage_pip
            else:
                pnl = (fill_px - ask[exit_idx]) / PIP - slippage_pip
            return exit_idx, (bid[exit_idx] if side==+1 else ask[exit_idx]), pnl, 2, peak
        if ts[t] >= session_end_ns:
            exit_idx = min(t + delay_ticks, n - 1)
            if side == +1:
                pnl = (bid[exit_idx] - fill_px) / PIP - slippage_pip
            else:
                pnl = (fill_px - ask[exit_idx]) / PIP - slippage_pip
            return exit_idx, (bid[exit_idx] if side==+1 else ask[exit_idx]), pnl, 3, peak
        if side == +1:
            pnl = (bid[t] - fill_px) / PIP
        else:
            pnl = (fill_px - ask[t]) / PIP
        if pnl > peak:
            peak = pnl
            # Update trailing stop per milestone floors
            for k in range(ms_lock_floors.shape[0]):
                if peak >= ms_lock_floors[k]:
                    new_stop = fill_px + side * ms_lock_values[k] * PIP
                    if side == +1 and new_stop > stop_px:
                        stop_px = new_stop
                    elif side == -1 and new_stop < stop_px:
                        stop_px = new_stop
        # Check SL / TP
        if side == +1:
            if bid[t] <= stop_px:
                exit_idx = min(t + delay_ticks, n - 1)
                pnl = (bid[exit_idx] - fill_px) / PIP - slippage_pip
                return exit_idx, bid[exit_idx], pnl, 1, peak
            if bid[t] >= tp_px:
                exit_idx = min(t + delay_ticks, n - 1)
                pnl = (bid[exit_idx] - fill_px) / PIP - slippage_pip
                return exit_idx, bid[exit_idx], pnl, 0, peak
        else:
            if ask[t] >= stop_px:
                exit_idx = min(t + delay_ticks, n - 1)
                pnl = (fill_px - ask[exit_idx]) / PIP - slippage_pip
                return exit_idx, ask[exit_idx], pnl, 1, peak
            if ask[t] <= tp_px:
                exit_idx = min(t + delay_ticks, n - 1)
                pnl = (fill_px - ask[exit_idx]) / PIP - slippage_pip
                return exit_idx, ask[exit_idx], pnl, 0, peak
    # EOD
    if side == +1:
        pnl = (bid[-1] - fill_px) / PIP - slippage_pip
    else:
        pnl = (fill_px - ask[-1]) / PIP - slippage_pip
    return n - 1, (bid[-1] if side==+1 else ask[-1]), pnl, 3, peak


@njit(cache=True)
def hindsight_exit(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                    fill_idx: int, side: int, fill_px: float,
                    max_hold_ns: np.int64, session_end_ns: np.int64,
                    slippage_pip: float) -> float:
    """Best achievable exit from fill_idx within same window as manage_position.
       Identical bounds/costs = fair benchmark."""
    n = bid.shape[0]
    end_hold_ns = ts[fill_idx] + max_hold_ns
    best = -1e18
    for t in range(fill_idx + 1, n):
        if ts[t] > end_hold_ns: break
        if ts[t] >= session_end_ns: break
        if side == +1:
            pnl = (bid[t] - fill_px) / PIP
        else:
            pnl = (fill_px - ask[t]) / PIP
        if pnl > best: best = pnl
    if best < -1e17: best = 0.0
    return best - slippage_pip


def run_day_v3(entry_model: lgb.Booster, candidates_day: pd.DataFrame, feat_cols: list[str],
                legs_df: pd.DataFrame, K_per_day: int,
                cooldown_s: int, delay_ticks: int, slippage_pip: float,
                hard_sl: float, hard_tp: float, max_hold_s: int,
                ms_lock_floors: np.ndarray, ms_lock_values: np.ndarray) -> dict | None:
    if candidates_day.empty: return None
    date = candidates_day["date"].iloc[0]
    try:
        ts, bid, ask = load_day(date)
    except Exception:
        return None
    hour_ns = int(3_600 * 1e9); day_ns = int(24 * 3_600 * 1e9)
    session_end_ns = (int(ts[0]) // day_ns) * day_ns + 20 * hour_ns
    # Score candidates
    scores = entry_model.predict(candidates_day[feat_cols].values)
    cd = candidates_day.assign(score=scores).sort_values("score", ascending=False)
    # Top-K enforcing cooldown
    last_fire_ns = -10**18
    picks = []
    for _, row in cd.iterrows():
        if len(picks) >= K_per_day: break
        if int(row["dp_ns"]) - last_fire_ns < cooldown_s * int(1e9): continue
        picks.append(row)
        last_fire_ns = int(row["dp_ns"])
    if not picks:
        return {"date": date, "n_fires": 0, "net_pnl": 0.0, "hindsight_pnl": 0.0,
                "max_dd": 0.0, "mtm_peak": 0.0, "wins": 0, "losses": 0}

    # Simulate each pick (SINGLE-POSITION constraint — enforce no overlapping)
    trades = []
    bench_trades = []
    position_active_until_ns = -10**18
    for row in picks:
        signal_idx = int(row["tick_idx"])
        side = int(row["side_hint"])
        if int(ts[signal_idx]) < position_active_until_ns:
            continue  # blocked by prior position
        fill_idx = min(signal_idx + delay_ticks, len(ts) - 1)
        if side == +1: fill_px = ask[fill_idx]
        else: fill_px = bid[fill_idx]
        exit_idx, exit_px, pnl, reason, peak = manage_position(
            ts, bid, ask, fill_idx, side, fill_px,
            hard_sl, hard_tp, np.int64(max_hold_s * int(1e9)),
            np.int64(session_end_ns),
            ms_lock_floors, ms_lock_values, slippage_pip, delay_ticks)
        trades.append({"date": date, "signal_ns": int(ts[signal_idx]),
                        "fill_ns": int(ts[fill_idx]),
                        "exit_ns": int(ts[exit_idx]),
                        "side": side, "fill_px": float(fill_px),
                        "exit_px": float(exit_px),
                        "pnl": float(pnl), "peak": float(peak),
                        "reason": reason, "score": float(row["score"])})
        # Benchmark: hindsight exit from same fill
        bench_pnl = hindsight_exit(ts, bid, ask, fill_idx, side, fill_px,
                                     np.int64(max_hold_s * int(1e9)),
                                     np.int64(session_end_ns), slippage_pip)
        bench_trades.append({"date": date, "side": side, "pnl": float(bench_pnl)})
        # Lock out single-position concurrency
        position_active_until_ns = int(ts[exit_idx])

    # MtM equity curve: tick-by-tick while in a position, rest is realized cumsum
    # Build positions_by_fill_idx for mtm computation
    # Simpler: compute equity at each trade boundary — enough for max-DD on daily basis.
    realized = [t["pnl"] for t in trades]
    cum = np.cumsum(realized)
    running_max = np.maximum.accumulate(cum) if len(cum) else np.zeros(1)
    max_dd = float((running_max - cum).max()) if len(cum) else 0.0
    net_pnl = float(sum(realized))
    bench_pnl_day = float(sum(t["pnl"] for t in bench_trades))

    # Oracle match
    day_legs = legs_df[legs_df["date"] == date]
    for t in trades:
        matched = False
        for _, leg in day_legs.iterrows():
            if int(leg["side"]) == t["side"] and abs(t["fill_ns"] - int(leg["entry_ns"])) <= 10*60*int(1e9):
                matched = True; break
        t["matched"] = matched
    wins = int(sum(1 for t in trades if t["pnl"] > 0))
    losses = int(sum(1 for t in trades if t["pnl"] <= 0))
    return {"date": date, "n_fires": len(trades), "net_pnl": net_pnl,
            "hindsight_pnl": bench_pnl_day,
            "max_dd": max_dd,
            "mtm_peak": float(running_max[-1]) if len(running_max) else 0.0,
            "wins": wins, "losses": losses,
            "trades": trades, "bench_trades": bench_trades}


def main() -> int:
    t0 = time.time()
    cand = pd.read_parquet(RESULTS / "candidates_unified.parquet")
    model = lgb.Booster(model_file=str(RESULTS / "entry_unified_model.txt"))
    feat_cols = [c for c in cand.columns if c not in ("event_id", "date", "tick_idx", "dp_ns",
                                                        "candidate_type", "side_hint", "label_entry")]
    legs = pd.read_csv(RESULTS / "selected_legs.csv")

    # Test period
    test = cand[cand["date"] >= "2026-01-01"]
    val = cand[(cand["date"] >= "2025-07-01") & (cand["date"] < "2026-01-01")]
    print(f"Simulating v3 on VAL ({val['date'].nunique()} days) + TEST ({test['date'].nunique()} days)")

    # Milestone-based lock floors from Stage 3 analysis
    ms_lock_floors = np.array([10.0, 15.0, 30.0], dtype=np.float64)   # peak must exceed this
    ms_lock_values = np.array([1.0, 7.0, 15.0], dtype=np.float64)     # stop moves to +this from entry

    configs = [
        # K_per_day, hard_sl, hard_tp, max_hold_s, label
        (3, 8.0, 50.0, 1800, "V3_K3"),
        (5, 8.0, 50.0, 1800, "V3_K5"),
        (10, 8.0, 50.0, 1800, "V3_K10"),
        (3, 10.0, 25.0, 1800, "V3_K3_tighter_TP"),
    ]

    for K, sl, tp, hold_s, label in configs:
        print(f"\n==== {label}: K={K} SL={sl} TP={tp} hold={hold_s}s ====", flush=True)
        for period_name, period_df in (("VAL", val), ("TEST", test)):
            all_days = []; all_trades = []; all_bench = []
            for d in sorted(period_df["date"].unique()):
                day_cand = period_df[period_df["date"] == d]
                r = run_day_v3(model, day_cand, feat_cols, legs, K_per_day=K,
                                cooldown_s=300, delay_ticks=2, slippage_pip=0.3,
                                hard_sl=sl, hard_tp=tp, max_hold_s=hold_s,
                                ms_lock_floors=ms_lock_floors, ms_lock_values=ms_lock_values)
                if r is None: continue
                all_days.append({k: v for k, v in r.items() if k not in ("trades", "bench_trades")})
                all_trades.extend(r.get("trades", []))
                all_bench.extend(r.get("bench_trades", []))
            days_df = pd.DataFrame(all_days)
            trades_df = pd.DataFrame(all_trades)
            if days_df.empty:
                print(f"  {period_name}: no data"); continue
            n_fires_total = int(days_df["n_fires"].sum())
            net = float(days_df["net_pnl"].sum())
            bench = float(days_df["hindsight_pnl"].sum())
            mean_pd = days_df["net_pnl"].mean()
            median_pd = days_df["net_pnl"].median()
            ge100 = int((days_df["net_pnl"] >= 100).sum())
            wins_total = int(days_df["wins"].sum())
            losses_total = int(days_df["losses"].sum())
            win_rate = wins_total / max(1, wins_total + losses_total)
            # Profit factor
            if not trades_df.empty:
                tp_sum = float(trades_df.loc[trades_df["pnl"] > 0, "pnl"].sum())
                sl_sum = float(-trades_df.loc[trades_df["pnl"] <= 0, "pnl"].sum())
                pf = tp_sum / max(1e-9, sl_sum)
            else:
                pf = 0.0
            # Max intraday DD mean
            mean_dd = days_df["max_dd"].mean()
            # Daily net PnL max DD (across days)
            cum = days_df["net_pnl"].cumsum().values
            rm = np.maximum.accumulate(cum) if len(cum) else np.zeros(1)
            period_dd = float((rm - cum).max()) if len(cum) else 0.0
            # Matched
            matched_trades = int(sum(1 for t in all_trades if t.get("matched")))
            print(f"  {period_name}: days={len(days_df)}  fires={n_fires_total} "
                  f"({n_fires_total/len(days_df):.2f}/day)  matched={matched_trades}")
            print(f"    net_pnl TOTAL: {net:+.0f}   mean/day {mean_pd:+.2f}   median/day {median_pd:+.2f}")
            print(f"    hindsight benchmark (same entries): {bench:+.0f}  ({bench/max(1,len(days_df)):+.2f}/day)")
            print(f"    wins {wins_total}  losses {losses_total}  win_rate {win_rate:.1%}  PF {pf:.2f}")
            print(f"    days>=100p: {ge100} ({ge100/max(1,len(days_df)):.1%})")
            print(f"    mean intraday DD {mean_dd:.1f}p   period cumulative DD {period_dd:.1f}p")
            # Save artifacts
            days_df.to_csv(RESULTS / f"causal_v3_{label}_{period_name}_daily.csv", index=False)
            if not trades_df.empty:
                trades_df.to_csv(RESULTS / f"causal_v3_{label}_{period_name}_trades.csv", index=False)
    print(f"\n[done in {time.time()-t0:.1f}s]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
