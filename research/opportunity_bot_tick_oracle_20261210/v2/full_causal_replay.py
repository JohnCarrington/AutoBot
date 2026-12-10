"""
End-to-end FULLY CAUSAL tick-level replay.

Entry   = sequential event classifier at τ_entry (default 0.5)
Manage  = TerminationDetector + time cap + hard SL floor
Exit    = first of: TerminationDetector fires at τ_exit, hold-time cap,
          hard SL hit, session end 20:00 UTC, EOD UTC

Execution costs applied on every fill:
  - Entry at ask (long) / bid (short) — natural spread
  - Exit at bid (long) / ask (short) — natural spread
  - 2-tick execution delay on both entry AND exit
  - 0.3 pip slippage round-trip (subtracted from realised pnl)

Metrics reported per day + overall:
  net_pnl_pip                 — realised net pips (after slippage)
  n_fires                     — entries taken
  n_matched                   — fires matched to oracle leg
  frac_profit_captured        — mean realised / mean peak over all fires
  profit_surrendered          — sum(peak - realised) over profitable trades
  premature_exits             — count(exits before peak and before TP target of 2x entry risk)
  unsuccessful_trades         — count(trades ending <= 0)
  reentry_recovered           — pips recovered by re-entry after a loss within the day
  frac_days_ge_100_pips       — % of days with net >= 100
  max_dd_pip                  — max intraday drawdown (consecutive losing streak in pips)

Comparison target: +80.64 p/day hindsight benchmark on identical entries.

Writes:
  results/full_causal_replay.csv            per-day rows
  results/full_causal_replay_summary.txt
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
from event_sequence import extract_features_at, FEATURE_NAMES
from post_entry import extract_decision_point_features, DP_FEATURE_NAMES
from post_entry import train_entry_model

RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")
PIP = 1e-4


def run_day_causal(entry_model: lgb.Booster, term_model: lgb.Booster, date: str,
                    tau_entry: float, tau_exit: float,
                    cooldown_s: int, hold_cap_s: int, hard_sl_pip: float,
                    delay_ticks: int, slippage_pip: float,
                    legs_df: pd.DataFrame,
                    min_profit_for_term: float = 0.0,
                    dd_from_peak_frac: float = 1.0,
                    dd_from_peak_min_peak: float = 0.0) -> dict | None:
    """dd_from_peak_frac = fraction of running peak at which we exit; 1.0 disables.
       E.g. 0.5 means exit when pnl drops below 50% of peak, with peak at least dd_from_peak_min_peak."""
    try:
        ts, bid, ask = load_day(date)
    except Exception:
        return None
    hour_ns = int(3_600 * 1e9); day_ns = int(24 * 3_600 * 1e9)
    sess_start_ns = (int(ts[0]) // day_ns) * day_ns + 7 * hour_ns
    sess_start = int(np.searchsorted(ts, sess_start_ns, side="left"))
    if sess_start >= len(ts): return None
    cum_lo = np.minimum.accumulate(bid[sess_start:])
    cum_hi = np.maximum.accumulate(bid[sess_start:])
    hold_cap_ns = hold_cap_s * int(1e9)
    cd_ns = cooldown_s * int(1e9)
    # Session end: 20:00 UTC
    session_end_ns = (int(ts[0]) // day_ns) * day_ns + 20 * hour_ns

    trades = []
    last_fire_ns = -10**18
    pos_side = 0
    pos_entry_idx = -1
    pos_entry_px = 0.0
    pos_peak = -1e18
    # Walk ticks
    for i in range(sess_start + 100, len(ts) - 1):
        # If in position: update peak + check exits
        if pos_side != 0:
            if pos_side == +1:
                pnl = (bid[i] - pos_entry_px) / PIP
            else:
                pnl = (pos_entry_px - ask[i]) / PIP
            if pnl > pos_peak: pos_peak = pnl
            # Drawdown-from-peak exit (empirical data-driven); dd_from_peak_frac >= 1.0 disables
            if (dd_from_peak_frac < 1.0 and pos_peak >= dd_from_peak_min_peak
                and pnl <= pos_peak * dd_from_peak_frac and pos_peak > 0):
                exit_idx = min(i + delay_ticks, len(ts) - 1)
                if pos_side == +1:
                    realized = (bid[exit_idx] - pos_entry_px) / PIP - slippage_pip
                else:
                    realized = (pos_entry_px - ask[exit_idx]) / PIP - slippage_pip
                trades.append({"entry_ns": int(ts[pos_entry_idx]), "exit_ns": int(ts[exit_idx]),
                                "side": pos_side, "entry_px": pos_entry_px,
                                "exit_px": float(bid[exit_idx]) if pos_side==+1 else float(ask[exit_idx]),
                                "pnl": float(realized), "peak": float(pos_peak),
                                "reason": "DD_FROM_PEAK"})
                pos_side = 0; pos_peak = -1e18
                last_fire_ns = int(ts[i])
                continue
            # Hard SL
            if pnl <= -hard_sl_pip:
                # Exit at bid (long) / ask (short) with 2-tick delay + slip
                exit_idx = min(i + delay_ticks, len(ts) - 1)
                if pos_side == +1:
                    realized = (bid[exit_idx] - pos_entry_px) / PIP - slippage_pip
                else:
                    realized = (pos_entry_px - ask[exit_idx]) / PIP - slippage_pip
                trades.append({"entry_ns": int(ts[pos_entry_idx]), "exit_ns": int(ts[exit_idx]),
                                "side": pos_side, "entry_px": pos_entry_px,
                                "exit_px": float(bid[exit_idx]) if pos_side==+1 else float(ask[exit_idx]),
                                "pnl": float(realized), "peak": float(pos_peak),
                                "reason": "SL"})
                pos_side = 0; pos_peak = -1e18
                last_fire_ns = int(ts[i])
                continue
            # Time cap
            if ts[i] - ts[pos_entry_idx] >= hold_cap_ns:
                exit_idx = min(i + delay_ticks, len(ts) - 1)
                if pos_side == +1:
                    realized = (bid[exit_idx] - pos_entry_px) / PIP - slippage_pip
                else:
                    realized = (pos_entry_px - ask[exit_idx]) / PIP - slippage_pip
                trades.append({"entry_ns": int(ts[pos_entry_idx]), "exit_ns": int(ts[exit_idx]),
                                "side": pos_side, "entry_px": pos_entry_px,
                                "exit_px": float(bid[exit_idx]) if pos_side==+1 else float(ask[exit_idx]),
                                "pnl": float(realized), "peak": float(pos_peak),
                                "reason": "TIME"})
                pos_side = 0; pos_peak = -1e18
                last_fire_ns = int(ts[i])
                continue
            # Session end
            if ts[i] >= session_end_ns:
                exit_idx = min(i + delay_ticks, len(ts) - 1)
                if pos_side == +1:
                    realized = (bid[exit_idx] - pos_entry_px) / PIP - slippage_pip
                else:
                    realized = (pos_entry_px - ask[exit_idx]) / PIP - slippage_pip
                trades.append({"entry_ns": int(ts[pos_entry_idx]), "exit_ns": int(ts[exit_idx]),
                                "side": pos_side, "entry_px": pos_entry_px,
                                "exit_px": float(bid[exit_idx]) if pos_side==+1 else float(ask[exit_idx]),
                                "pnl": float(realized), "peak": float(pos_peak),
                                "reason": "SESSION_END"})
                pos_side = 0; pos_peak = -1e18
                continue
            # Termination classifier (every 10 ticks to save compute)
            # Also only consider termination once we have at least min_profit_for_term pips
            if (i - pos_entry_idx) % 10 == 0 and pnl >= min_profit_for_term:
                dp_feat = extract_decision_point_features(bid, ask, ts, pos_entry_idx,
                                                           pos_side, i, pos_entry_px,
                                                           np.int64(4*3600*int(1e9)))
                if not np.isnan(dp_feat).any():
                    exit_score = float(term_model.predict(dp_feat.reshape(1, -1))[0])
                    if exit_score >= tau_exit:
                        exit_idx = min(i + delay_ticks, len(ts) - 1)
                        if pos_side == +1:
                            realized = (bid[exit_idx] - pos_entry_px) / PIP - slippage_pip
                        else:
                            realized = (pos_entry_px - ask[exit_idx]) / PIP - slippage_pip
                        trades.append({"entry_ns": int(ts[pos_entry_idx]), "exit_ns": int(ts[exit_idx]),
                                        "side": pos_side, "entry_px": pos_entry_px,
                                        "exit_px": float(bid[exit_idx]) if pos_side==+1 else float(ask[exit_idx]),
                                        "pnl": float(realized), "peak": float(pos_peak),
                                        "reason": "TERM"})
                        pos_side = 0; pos_peak = -1e18
                        last_fire_ns = int(ts[i])
                        continue
            continue  # still in position, check next tick

        # Flat: check for entry
        if ts[i] - last_fire_ns < cd_ns: continue
        if ts[i] >= session_end_ns: continue
        price = bid[i]; k = i - sess_start
        at_lo = (price - cum_lo[k]) / PIP <= 1.0
        at_hi = (cum_hi[k] - price) / PIP <= 1.0
        if not (at_lo or at_hi): continue
        feat = extract_features_at(bid, ask, ts, i, 7)
        if np.isnan(feat).any(): continue
        score = float(entry_model.predict(feat.reshape(1, -1))[0])
        if score < tau_entry: continue
        dir_pred = int(feat[30])
        if dir_pred == 0: dir_pred = +1 if at_lo else -1
        # Enter: 2-tick delay; fill at ask (long) / bid (short) at the DELAYED tick
        entry_idx = min(i + delay_ticks, len(ts) - 1)
        pos_side = dir_pred
        pos_entry_idx = entry_idx
        pos_entry_px = ask[entry_idx] if dir_pred == +1 else bid[entry_idx]
        pos_peak = -1e18
    # EOD close if still in position
    if pos_side != 0:
        if pos_side == +1:
            realized = (bid[-1] - pos_entry_px) / PIP - slippage_pip
        else:
            realized = (pos_entry_px - ask[-1]) / PIP - slippage_pip
        trades.append({"entry_ns": int(ts[pos_entry_idx]), "exit_ns": int(ts[-1]),
                        "side": pos_side, "entry_px": pos_entry_px,
                        "exit_px": float(bid[-1]) if pos_side==+1 else float(ask[-1]),
                        "pnl": float(realized), "peak": float(pos_peak), "reason": "EOD"})
    # Oracle match
    day_legs = legs_df[legs_df["date"] == date]
    for tr in trades:
        matched = False
        for _, leg in day_legs.iterrows():
            if int(leg["side"]) == tr["side"] and abs(tr["entry_ns"] - int(leg["entry_ns"])) <= 10 * 60 * int(1e9):
                matched = True; break
        tr["matched"] = matched
    df = pd.DataFrame(trades)
    if df.empty:
        return {"date": date, "n_fires": 0, "net_pnl": 0.0, "n_matched": 0,
                "mean_peak": 0.0, "mean_realized": 0.0, "max_dd": 0.0,
                "frac_profit_captured": 0.0, "profit_surrendered": 0.0,
                "premature_exits": 0, "unsuccessful": 0}
    # Metrics
    pnls = df["pnl"].values
    peaks = df["peak"].values
    cumulative = np.cumsum(pnls)
    running_max = np.maximum.accumulate(cumulative)
    max_dd = float((running_max - cumulative).max())
    captured = pnls[peaks > 0] / np.maximum(1.0, peaks[peaks > 0])
    frac_captured = float(captured.mean()) if len(captured) else 0.0
    surrendered = float(np.maximum(0.0, peaks - pnls).sum())
    premature = int(((pnls < peaks * 0.5) & (peaks > 5)).sum())
    unsuccessful = int((pnls <= 0).sum())
    return {"date": date, "n_fires": len(df), "net_pnl": float(pnls.sum()),
            "n_matched": int(df["matched"].sum()),
            "mean_peak": float(peaks.mean()),
            "mean_realized": float(pnls.mean()),
            "max_dd": max_dd,
            "frac_profit_captured": frac_captured,
            "profit_surrendered": surrendered,
            "premature_exits": premature,
            "unsuccessful": unsuccessful}


def main() -> int:
    t0 = time.time()
    print("Training entry model…", flush=True)
    entry_model = train_entry_model(offset_s=30)
    print("Loading termination model…", flush=True)
    term_model = lgb.Booster(model_file=str(RESULTS / "termination_model.txt"))
    legs = pd.read_csv(RESULTS / "selected_legs.csv")
    sess = pd.read_csv(RESULTS / "session_classes.csv")
    complete_dates = sess[sess["session_class"] == "COMPLETE"]["date"].tolist()
    # Post-2025-07-01 test period
    CUT = "2025-07-01"
    test_dates = [d for d in complete_dates if d >= CUT]
    print(f"Running causal replay on {len(test_dates)} days", flush=True)
    rows = []
    configs = [
        # (tau_exit, hold_s, sl_pip, min_profit_term, dd_frac, dd_min_peak, label)
        (0.5, 3600, 30, 0.0, 1.0, 0.0, "A_base"),
        (0.9, 14400, 200, 0.0, 1.0, 0.0, "C_hindsight_like"),
        # Data-driven exits: lock in near peak after move develops
        (0.9, 14400, 50, 0.0, 0.5, 10.0, "E_dd50p_minpk10"),
        (0.9, 14400, 50, 0.0, 0.7, 10.0, "F_dd70p_minpk10"),
        (0.9, 14400, 50, 0.0, 0.6, 15.0, "G_dd60p_minpk15"),
        # Combined: termination AND dd floor
        (0.5, 14400, 50, 5.0, 0.6, 10.0, "H_combined"),
    ]
    all_results = {}
    for tau_exit, hold_s, sl, mp, dd_frac, dd_min_pk, label in configs:
        print(f"\n==== CONFIG {label}: tau_exit={tau_exit}, hold={hold_s}s, SL={sl}p "
              f"min_prof_term={mp}, dd_frac={dd_frac}, dd_min_peak={dd_min_pk} ====", flush=True)
        rows = []
        for di, d in enumerate(test_dates):
            r = run_day_causal(entry_model, term_model, d,
                                tau_entry=0.5, tau_exit=tau_exit,
                                cooldown_s=300, hold_cap_s=hold_s, hard_sl_pip=sl,
                                delay_ticks=2, slippage_pip=0.3,
                                legs_df=legs,
                                min_profit_for_term=mp,
                                dd_from_peak_frac=dd_frac,
                                dd_from_peak_min_peak=dd_min_pk)
            if r is None: continue
            rows.append(r)
            if (di + 1) % 40 == 0:
                cum = sum(x["net_pnl"] for x in rows)
                print(f"  [{di+1}/{len(test_dates)}] {d} cum={cum:+.0f}", flush=True)
        df_cfg = pd.DataFrame(rows)
        all_results[label] = df_cfg
        df_cfg.to_csv(RESULTS / f"full_causal_replay_{label}.csv", index=False)
    df = all_results["A_base"]
    df = pd.DataFrame(rows)
    # Summary across all configs
    lines = []
    def p(s): lines.append(s); print(s, flush=True)
    p("=" * 70)
    p("FULL CAUSAL REPLAY — all metrics, multiple exit configurations")
    p("=" * 70)
    for label, df in all_results.items():
        p(f"\n--- {label} ---")
        p(f"  Days: {len(df)}  Total: {df['net_pnl'].sum():+.0f}")
        p(f"  Mean pnl/day: {df['net_pnl'].mean():+.2f}  Median: {df['net_pnl'].median():+.2f}")
        p(f"  >=100 pips: {(df['net_pnl'] >= 100).sum()} ({(df['net_pnl'] >= 100).mean():.1%})  "
          f">=50 pips: {(df['net_pnl'] >= 50).sum()}")
        p(f"  Fires/day: {df['n_fires'].mean():.2f}  Matched/day: {df['n_matched'].mean():.2f}")
        p(f"  Mean peak: {df['mean_peak'].mean():.2f}  Mean realized: {df['mean_realized'].mean():.2f}")
        p(f"  Frac captured: {df['frac_profit_captured'].mean():.1%}  "
          f"Surrendered: {df['profit_surrendered'].sum():.0f}")
        p(f"  Premature exits: {df['premature_exits'].sum()}  Unsuccessful: {df['unsuccessful'].sum()}")
        p(f"  Mean intraday DD: {df['max_dd'].mean():.1f}  "
          f"Worst day: {df['net_pnl'].min():+.1f}  Best day: {df['net_pnl'].max():+.1f}")
    # Comparison to +80.64 benchmark
    bench = 80.64
    p(f"\nHindsight benchmark (same entries, 4h exit): +{bench:.2f} pips/day")
    for label, df in all_results.items():
        gap = df['net_pnl'].mean() - bench
        p(f"  Gap vs benchmark for {label}: {gap:+.2f} pips/day")
    (RESULTS / "full_causal_replay_summary.txt").write_text("\n".join(lines))
    print(f"\n[done in {time.time()-t0:.1f}s]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
