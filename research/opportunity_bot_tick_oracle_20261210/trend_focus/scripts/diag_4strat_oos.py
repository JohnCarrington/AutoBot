"""Per-strategy OOS diagnostic for the 4-strategy portfolio (bc24b52).
Computes MFE/MAE per trade + market regime at entry + classification, for
M, SEF, CB and LSR across the 10 dev + 20 OOS days.

Focus:
  SEF/LSR — mean-reversion; should work in ranges, lose in strong trends.
             Check: regime at fire time for winners vs losers.
  M       — trend-follower; should work in trending direction.
  CB      — breakout; what distinguishes successful breakouts from failed ones?
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "experiments_v2" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "v2"))

from common_10d import TEN_DAYS
from common import load_day, uk_window, PIP, NS, execute
from entries_and_exits import tf_momentum, run_system, exit_fn_from_name
from exp_F_original_ml import manage_trade
from session_extreme_fakeout import session_extreme_fakeout_signals
from compression_breakout_multi import compression_breakout_multi_signals
from local_swing_reversal import local_swing_reversal_signals
from market_trend_filter import classify_market_regime

RESULTS = HERE.parent / "results"

M_EXIT = exit_fn_from_name("ratchet_30_10_20")
F_MGMT = dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)
I_MGMT = dict(init_sl=18, protect_at=20, protect_lock=10, trail_pip=35)
SEF_CFG = dict(retreat_pip=8, watch_min=10, warmup_min=60, cooldown_s=1800,
                session_start_h=7, session_end_h=18, min_room_pip=15)
CB_CFG = dict(compress_min=10, compress_rng_pip=8, break_pip=3, break_gap_min=3,
                cooldown_s=600, hours_start_a=5, hours_end_a=7,
                hours_start_b=5, hours_end_b=5)
LSR_CFG = dict(compress_min=30, compress_rng_pip=15, retreat_pip=4,
                watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
                hours_start=7, hours_end=18)


def run_single_unit(ts, bid, ask, signals, mgmt, source, dl):
    trades = []; busy = -1
    for sig in signals:
        si, sd = sig[0], sig[1]
        if int(ts[si]) < busy: continue
        tr = manage_trade(ts, bid, ask, si, sd, dl, **mgmt)
        if tr is None: continue
        tr.opened_by = source
        trades.append(tr); busy = int(tr.exit_ns)
    return trades


def trade_mfe_mae(ts, bid, entry_ns, exit_ns, entry_px, side):
    entry_idx = int(np.searchsorted(ts, entry_ns, side="left"))
    exit_idx = int(np.searchsorted(ts, exit_ns, side="left"))
    exit_idx = min(exit_idx, len(bid) - 1)
    if exit_idx <= entry_idx: return 0.0, 0.0
    sub = bid[entry_idx:exit_idx + 1]
    if side == "LONG":
        return float((sub.max() - entry_px) / PIP), float(max(0, (entry_px - sub.min()) / PIP))
    else:
        return float(max(0, (entry_px - sub.min()) / PIP)), float(max(0, (sub.max() - entry_px) / PIP))


def classify(mfe, mae, pips):
    if pips > 10 and mfe > 20: return "runner"
    if pips > 5 and mfe > 15: return "small_winner"
    if pips > 0 and mfe > 10 and (mfe - pips) >= 8: return "giveback"
    if pips > 0: return "scratch_win"
    if pips < -10 and mfe < 5: return "wrong_direction"
    if pips < -10 and mfe >= 10: return "late_entry"
    if pips < -5: return "small_loss"
    return "flat"


def process_day(d):
    ts, bid, ask = load_day(d)
    s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
    regime = classify_market_regime(ts, bid, pivot_confirm_pip=10)

    m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
    M = run_system(ts, bid, ask, m_sigs, M_EXIT, dl, "M")
    SEF = run_single_unit(ts, bid, ask,
                            session_extreme_fakeout_signals(bid, ts, **SEF_CFG),
                            F_MGMT, "SEF", dl)
    CB = run_single_unit(ts, bid, ask,
                           compression_breakout_multi_signals(bid, ts, **CB_CFG),
                           F_MGMT, "CB", dl)
    LSR = run_single_unit(ts, bid, ask,
                            local_swing_reversal_signals(bid, ts, **LSR_CFG),
                            I_MGMT, "LSR", dl)

    rows = []
    for src, trades in (("M", M), ("SEF", SEF), ("CB", CB), ("LSR", LSR)):
        for t in trades:
            mfe, mae = trade_mfe_mae(ts, bid, t.entry_ns, t.exit_ns, t.entry_px, t.side)
            cl = classify(mfe, mae, t.pips)
            # Regime at entry
            entry_idx = int(np.searchsorted(ts, t.entry_ns, side="left"))
            reg = int(regime[entry_idx]) if entry_idx < len(regime) else 0
            side_sign = +1 if t.side == "LONG" else -1
            # Regime relative to trade direction: +1 aligned, 0 ranging, -1 opposite
            if reg == 0: reg_rel = "RANGE"
            elif reg == side_sign: reg_rel = "ALIGNED"
            else: reg_rel = "OPPOSITE"
            rows.append(dict(date=d, source=src, side=t.side, pips=t.pips,
                               mfe=round(mfe, 1), mae=round(mae, 1),
                               class_=cl, regime=reg, regime_rel=reg_rel,
                               reason=t.reason))
    return rows


def load_oos_dates():
    return (RESULTS / "validation_dates.txt").read_text().strip().split("\n")


def main():
    oos_dates = load_oos_dates()
    all_dates = list(TEN_DAYS) + oos_dates
    sample_map = {d: "dev-10" for d in TEN_DAYS}
    sample_map.update({d: "OOS-20" for d in oos_dates})

    all_rows = []
    for d in all_dates:
        for r in process_day(d):
            r["sample"] = sample_map[d]
            all_rows.append(r)
    df = pd.DataFrame(all_rows)
    df.to_csv(RESULTS / "diag_4strat_trades.csv", index=False)

    print("=" * 80)
    print("PER-STRATEGY × SAMPLE breakdown")
    print("=" * 80)
    for src in ["M", "SEF", "CB", "LSR"]:
        print(f"\n### {src}")
        for samp in ["dev-10", "OOS-20"]:
            sub = df[(df.source == src) & (df["sample"] == samp)]
            if len(sub) == 0: continue
            print(f"  {samp}: trades={len(sub)}  net={sub.pips.sum():+.2f}  "
                  f"wins={(sub.pips > 0).sum()}  losses={(sub.pips < 0).sum()}  "
                  f"wrong_dir={(sub.class_ == 'wrong_direction').sum()}")
            # Class breakdown
            cl = sub.groupby("class_").agg(n=("pips", "count"),
                                                pips=("pips", "sum"),
                                                mfe=("mfe", "mean"),
                                                mae=("mae", "mean")).round(2)
            print(cl.to_string())
            # Regime breakdown
            reg = sub.groupby("regime_rel").agg(n=("pips", "count"),
                                                     pips=("pips", "sum"),
                                                     avg_pips=("pips", "mean")).round(2)
            print(f"  Regime at entry:")
            print(reg.to_string())

    # High-level summary for SEF/LSR: do they really lose in trending regime?
    print("\n" + "=" * 80)
    print("SEF / LSR regime-relative performance (focus of this diagnostic)")
    print("=" * 80)
    for src in ["SEF", "LSR"]:
        sub = df[df.source == src]
        print(f"\n### {src} (combined dev+OOS)")
        for rr in ["RANGE", "ALIGNED", "OPPOSITE"]:
            g = sub[sub.regime_rel == rr]
            if len(g):
                print(f"  {rr:9s}: n={len(g):3d}  net={g.pips.sum():+7.2f}  "
                      f"avg={g.pips.mean():+5.2f}  "
                      f"win_rate={(g.pips > 0).mean():.1%}")

    print("\n" + "=" * 80)
    print("M regime-relative performance (for trend filter test)")
    print("=" * 80)
    sub = df[df.source == "M"]
    for rr in ["RANGE", "ALIGNED", "OPPOSITE"]:
        g = sub[sub.regime_rel == rr]
        if len(g):
            print(f"  {rr:9s}: n={len(g):3d}  net={g.pips.sum():+7.2f}  "
                  f"avg={g.pips.mean():+5.2f}  "
                  f"win_rate={(g.pips > 0).mean():.1%}")

    print("\n" + "=" * 80)
    print("CB regime-relative performance + breakout failures")
    print("=" * 80)
    sub = df[df.source == "CB"]
    for rr in ["RANGE", "ALIGNED", "OPPOSITE"]:
        g = sub[sub.regime_rel == rr]
        if len(g):
            print(f"  {rr:9s}: n={len(g):3d}  net={g.pips.sum():+7.2f}  "
                  f"avg={g.pips.mean():+5.2f}")
    # CB: show every trade since only 28 total
    print("\n  All CB trades:")
    for _, r in sub.iterrows():
        print(f"    {r.date}  {r.side}  pips={r.pips:+.1f}  mfe={r.mfe:.1f}  "
              f"mae={r.mae:.1f}  class={r.class_}  reg={r.regime_rel}")


if __name__ == "__main__":
    main()
