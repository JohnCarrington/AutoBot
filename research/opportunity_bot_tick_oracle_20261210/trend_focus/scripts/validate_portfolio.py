"""Validation of the frozen 5-strategy portfolio at commit 0e4192f on 20
out-of-sample dates.  Also re-runs the 10 development dates to confirm
baseline reproducibility.

EXACT implementations from 0e4192f — NO modifications, NO optimisation,
NO added restrictions.
"""
from __future__ import annotations
import sys
from pathlib import Path
import pandas as pd
import numpy as np
from datetime import datetime

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "experiments_v2" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "v2"))

from common_10d import TEN_DAYS, sample_of
from common import load_day, uk_window, NS, execute
from entries_and_exits import tf_momentum, run_system, exit_fn_from_name
from exp_F_original_ml import manage_trade
from session_extreme_fakeout import session_extreme_fakeout_signals
from compression_breakout_multi import compression_breakout_multi_signals
from local_swing_reversal import local_swing_reversal_signals
from structural_trend import structural_trend_signals, manage_structural_trade
from concurrent_engine import compute_concurrency_and_mtm

RESULTS = HERE.parent / "results"

# ============ FROZEN PARAMETERS (bit-for-bit from eval_structural.py @ 0e4192f) ============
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
SG_RECOG = dict(pivot_confirm_pip=5, min_progression_pip=0)
SG_MGMT = dict(init_sl=15, protect_at=14, protect_lock=10,
                structural_buffer=2, pivot_confirm_pip=5, hard_trail_pip=40)


def run_strategy_single_unit(ts, bid, ask, signals, mgmt, source, dl):
    trades = []; busy = -1
    for sig_tuple in signals:
        si, sd = sig_tuple[0], sig_tuple[1]
        if int(ts[si]) < busy: continue
        tr = manage_trade(ts, bid, ask, si, sd, dl, **mgmt)
        if tr is None: continue
        tr.opened_by = source
        trades.append(tr); busy = int(tr.exit_ns)
    return trades


def run_sg_single_unit(ts, bid, ask, signals, dl):
    trades = []; busy = -1
    for (si, sd, pop) in signals:
        if int(ts[si]) < busy: continue
        tr = manage_structural_trade(ts, bid, ask, si, sd, dl,
                                       pivot_opposite_price=pop, **SG_MGMT)
        if tr is None: continue
        tr.opened_by = "SG"
        trades.append(tr); busy = int(tr.exit_ns)
    return trades


def run_day(d):
    ts, bid, ask = load_day(d)
    s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS

    # M
    m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
    M = run_system(ts, bid, ask, m_sigs, M_EXIT, dl, "M")
    # SEF
    sef_sigs = session_extreme_fakeout_signals(bid, ts, **SEF_CFG)
    SEF = run_strategy_single_unit(ts, bid, ask, sef_sigs, F_MGMT, "SEF", dl)
    # CB
    cb_sigs = compression_breakout_multi_signals(bid, ts, **CB_CFG)
    CB = run_strategy_single_unit(ts, bid, ask, cb_sigs, F_MGMT, "CB", dl)
    # LSR
    lsr_sigs = local_swing_reversal_signals(bid, ts, **LSR_CFG)
    LSR = run_strategy_single_unit(ts, bid, ask, lsr_sigs, I_MGMT, "LSR", dl)
    # SG
    sg_sigs = structural_trend_signals(ts, bid, ask, s_ns, e_ns, **SG_RECOG)
    SG = run_sg_single_unit(ts, bid, ask, sg_sigs, dl)

    return ts, bid, ask, s_ns, e_ns, dl, M, SEF, CB, LSR, SG


class _Wrap:
    def __init__(self, source, trade):
        self.source = source; self.trade = trade


def process_dates(dates, label):
    rows = []; trade_rows = []
    for d in dates:
        try:
            ts, bid, ask, s_ns, e_ns, dl, M, SEF, CB, LSR, SG = run_day(d)
        except Exception as e:
            print(f"  {d}: FAILED ({e})")
            continue

        def srn(trades): return sum(t.pips for t in trades)
        def cnt(trades, kind):
            if kind == "win": return sum(1 for t in trades if t.pips > 0)
            if kind == "loss": return sum(1 for t in trades if t.pips < 0)
            if kind == "be": return sum(1 for t in trades if t.pips == 0)
            return len(trades)
        m_n = srn(M); sef_n = srn(SEF); cb_n = srn(CB); lsr_n = srn(LSR); sg_n = srn(SG)
        combined = m_n + sef_n + cb_n + lsr_n + sg_n

        # Concurrency / MTM on the combined book
        wraps = ([_Wrap("M", t) for t in M] + [_Wrap("SEF", t) for t in SEF] +
                 [_Wrap("CB", t) for t in CB] + [_Wrap("LSR", t) for t in LSR] +
                 [_Wrap("SG", t) for t in SG])
        max_conc, max_mtm_dd, _, _ = compute_concurrency_and_mtm(
            wraps, ts, bid, ask, int(ts[0]), dl, stride_s=60)

        total_trades = len(M) + len(SEF) + len(CB) + len(LSR) + len(SG)
        wins = sum(cnt(ts_, "win") for ts_ in (M, SEF, CB, LSR, SG))
        losses = sum(cnt(ts_, "loss") for ts_ in (M, SEF, CB, LSR, SG))
        bes = sum(cnt(ts_, "be") for ts_ in (M, SEF, CB, LSR, SG))

        rows.append(dict(
            date=d,
            M_tr=len(M), M_pips=round(m_n, 2),
            SEF_tr=len(SEF), SEF_pips=round(sef_n, 2),
            CB_tr=len(CB), CB_pips=round(cb_n, 2),
            LSR_tr=len(LSR), LSR_pips=round(lsr_n, 2),
            SG_tr=len(SG), SG_pips=round(sg_n, 2),
            total_trades=total_trades,
            wins=wins, losses=losses, breakeven=bes,
            combined_net=round(combined, 2),
            max_concurrent=max_conc,
            max_mtm_dd_pips=round(max_mtm_dd, 2),
        ))
        for t in M + SEF + CB + LSR + SG:
            trade_rows.append(dict(date=d,
                                     source=t.opened_by if hasattr(t, 'opened_by') else t.system,
                                     side=t.side,
                                     entry_ns=t.entry_ns, exit_ns=t.exit_ns,
                                     pips=t.pips, reason=t.reason))
    return pd.DataFrame(rows), pd.DataFrame(trade_rows)


def aggregate(df, tdf, label):
    print(f"\n=== {label} daily results ({len(df)} days) ===")
    cols = ["date", "M_pips", "SEF_pips", "CB_pips", "LSR_pips", "SG_pips",
            "combined_net", "wins", "losses", "max_concurrent", "max_mtm_dd_pips"]
    print(df[cols].to_string(index=False))

    print(f"\n=== {label} aggregate ===")
    total = df.combined_net.sum()
    nd = len(df)
    print(f"  Total net pips:           {total:+.2f}")
    print(f"  Daily average:            {total/max(nd,1):+.2f}")
    print(f"  Individual contributions:")
    print(f"    M     : {df.M_pips.sum():+8.2f}")
    print(f"    SEF   : {df.SEF_pips.sum():+8.2f}")
    print(f"    CB    : {df.CB_pips.sum():+8.2f}")
    print(f"    LSR   : {df.LSR_pips.sum():+8.2f}")
    print(f"    SG    : {df.SG_pips.sum():+8.2f}")
    tot_tr = df.total_trades.sum()
    tot_win = df.wins.sum(); tot_loss = df.losses.sum(); tot_be = df.breakeven.sum()
    print(f"  Total trades: {tot_tr}  wins: {tot_win}  losses: {tot_loss}  breakeven: {tot_be}")
    win_rate = tot_win / max(tot_tr, 1) * 100
    print(f"  Win rate: {win_rate:.1f}%")
    if len(tdf):
        wins_pips = tdf[tdf.pips > 0].pips.sum()
        losses_pips = tdf[tdf.pips < 0].pips.sum()
        pf = wins_pips / abs(losses_pips) if losses_pips != 0 else None
        print(f"  Profit factor: {pf:.3f}" if pf is not None else "  Profit factor: n/a")
    prof_days = (df.combined_net > 0).sum()
    loss_days = (df.combined_net < 0).sum()
    be_days = (df.combined_net == 0).sum()
    hund_days = (df.combined_net >= 100).sum()
    print(f"  Profitable days: {prof_days}  losing: {loss_days}  flat: {be_days}")
    print(f"  Days >= 100 net pips: {hund_days}")
    if len(df):
        best_idx = df.combined_net.idxmax(); worst_idx = df.combined_net.idxmin()
        print(f"  Best day:  {df.loc[best_idx, 'date']}  {df.loc[best_idx, 'combined_net']:+.2f} pips")
        print(f"  Worst day: {df.loc[worst_idx, 'date']}  {df.loc[worst_idx, 'combined_net']:+.2f} pips")
    print(f"  Max concurrent (any day):          {df.max_concurrent.max()}")
    print(f"  Max intraday MTM drawdown:         {df.max_mtm_dd_pips.max():.2f}")
    # Cumulative MTM drawdown (equity curve of daily net pips)
    df_sorted = df.sort_values("date").reset_index(drop=True)
    cum = df_sorted.combined_net.cumsum()
    peak = cum.cummax()
    cum_dd = (peak - cum).max()
    print(f"  Max cumulative MTM drawdown (day-close basis): {cum_dd:.2f}")


def main():
    # Reproduce the 10-day baseline
    print("=" * 72)
    print("PART 1 — reproducing 10-day baseline")
    print("=" * 72)
    bl_df, bl_tdf = process_dates(TEN_DAYS, "10-day baseline")
    aggregate(bl_df, bl_tdf, "10-day baseline")
    bl_df.to_csv(RESULTS / "validation_baseline_daily.csv", index=False)
    bl_tdf.to_csv(RESULTS / "validation_baseline_trades.csv", index=False)

    # Load pre-registered 20 validation dates
    vdates_path = RESULTS / "validation_dates.txt"
    vdates = vdates_path.read_text().strip().split("\n")
    print("\n" + "=" * 72)
    print("PART 2 — 20-day OOS validation (dates pre-registered via seed 0x0e4192f)")
    print("=" * 72)
    print(f"Pre-registered validation dates ({len(vdates)}):")
    for d in vdates: print(f"  {d}")
    val_df, val_tdf = process_dates(vdates, "20-day OOS validation")
    aggregate(val_df, val_tdf, "20-day OOS validation")
    val_df.to_csv(RESULTS / "validation_oos_daily.csv", index=False)
    val_tdf.to_csv(RESULTS / "validation_oos_trades.csv", index=False)


if __name__ == "__main__":
    main()
