"""Evaluate structural slow-grind strategy (SG) standalone and incremental
contribution to the 4-strategy baseline.

Baseline (bc24b52): M +269, SEF +203.8, CB +49.2, LSR +367.5 = +889.5p.
Target additional: >=+110.5p.
"""
from __future__ import annotations
import sys
from pathlib import Path
import pandas as pd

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
from structural_trend import (
    structural_trend_signals, manage_structural_trade
)
from concurrent_engine import compute_concurrency_and_mtm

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


def standalone_m(ts, bid, ask, s_ns, e_ns, dl):
    sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
    return run_system(ts, bid, ask, sigs, M_EXIT, dl, "M")


def standalone_sef(ts, bid, ask, dl):
    sigs = session_extreme_fakeout_signals(bid, ts, **SEF_CFG)
    return run_strategy_single_unit(ts, bid, ask, sigs, F_MGMT, "SEF", dl)


def standalone_cb(ts, bid, ask, dl):
    sigs = compression_breakout_multi_signals(bid, ts, **CB_CFG)
    return run_strategy_single_unit(ts, bid, ask, sigs, F_MGMT, "CB", dl)


def standalone_lsr(ts, bid, ask, dl):
    sigs = local_swing_reversal_signals(bid, ts, **LSR_CFG)
    return run_strategy_single_unit(ts, bid, ask, sigs, I_MGMT, "LSR", dl)


def standalone_sg(ts, bid, ask, s_ns, e_ns, dl):
    sigs = structural_trend_signals(ts, bid, ask, s_ns, e_ns, **SG_RECOG)
    return run_sg_single_unit(ts, bid, ask, sigs, dl)


class _Wrap:
    def __init__(self, source, trade):
        self.source = source; self.trade = trade


def main():
    print("=== Per-day result ===")
    daily = []; trade_rows = []
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        M = standalone_m(ts, bid, ask, s_ns, e_ns, dl)
        SEF = standalone_sef(ts, bid, ask, dl)
        CB = standalone_cb(ts, bid, ask, dl)
        LSR = standalone_lsr(ts, bid, ask, dl)
        SG = standalone_sg(ts, bid, ask, s_ns, e_ns, dl)

        m_n = sum(t.pips for t in M); sef_n = sum(t.pips for t in SEF)
        cb_n = sum(t.pips for t in CB); lsr_n = sum(t.pips for t in LSR)
        sg_n = sum(t.pips for t in SG)
        baseline4 = m_n + sef_n + cb_n + lsr_n
        five_total = baseline4 + sg_n

        wraps = ([_Wrap("M", t) for t in M] + [_Wrap("SEF", t) for t in SEF] +
                 [_Wrap("CB", t) for t in CB] + [_Wrap("LSR", t) for t in LSR] +
                 [_Wrap("SG", t) for t in SG])
        max_conc, max_mtm_dd, _, _ = compute_concurrency_and_mtm(
            wraps, ts, bid, ask, int(ts[0]), dl, stride_s=60)

        daily.append(dict(
            date=d, sample=sample_of(d),
            M_tr=len(M), M_pips=round(m_n, 2),
            SEF_tr=len(SEF), SEF_pips=round(sef_n, 2),
            CB_tr=len(CB), CB_pips=round(cb_n, 2),
            LSR_tr=len(LSR), LSR_pips=round(lsr_n, 2),
            SG_tr=len(SG), SG_pips=round(sg_n, 2),
            baseline4=round(baseline4, 2),
            five_total=round(five_total, 2),
            max_concurrent=max_conc,
            max_mtm_dd_pips=round(max_mtm_dd, 2),
        ))
        for t in M + SEF + CB + LSR + SG:
            trade_rows.append(dict(date=d, sample=sample_of(d),
                                     source=t.opened_by if hasattr(t, 'opened_by') else t.system,
                                     side=t.side,
                                     entry_ns=t.entry_ns, exit_ns=t.exit_ns,
                                     pips=t.pips, reason=t.reason))

    df = pd.DataFrame(daily)
    df.to_csv(RESULTS / "structural_daily.csv", index=False)
    pd.DataFrame(trade_rows).to_csv(RESULTS / "structural_trades.csv", index=False)
    cols = ["date", "sample", "M_pips", "SEF_pips", "CB_pips", "LSR_pips",
            "SG_pips", "baseline4", "five_total", "SG_tr",
            "max_concurrent", "max_mtm_dd_pips"]
    print(df[cols].to_string(index=False))

    print("\n=== Totals ===")
    for col in ["M_pips", "SEF_pips", "CB_pips", "LSR_pips", "SG_pips",
                 "SG_tr", "baseline4", "five_total"]:
        orig5 = df[df["sample"] == "orig5"][col].sum()
        next5 = df[df["sample"] == "next5"][col].sum()
        print(f"  {col:12s}  orig5={orig5:+9.2f}  next5={next5:+9.2f}  total={orig5+next5:+9.2f}")

    sg_total = df.SG_pips.sum()
    sg_tr = df.SG_tr.sum()
    print(f"\n=== SG summary ===")
    print(f"  Standalone SG: {sg_tr} trades, {sg_total:+.2f} pips ({sg_total/10:.2f} p/day)")
    print(f"  Per-trade avg: {sg_total/max(sg_tr,1):+.2f} p/trade")
    print(f"  Baseline 4-strategy: {df.baseline4.sum():+.2f}")
    print(f"  5-strategy total:    {df.five_total.sum():+.2f}")
    print(f"  SG incremental:      {sg_total:+.2f} (target +110.5, delta {sg_total-110.5:+.2f})")
    print(f"\n  Max concurrent: {df.max_concurrent.max()}  Max MTM dd: {df.max_mtm_dd_pips.max():.2f}")


if __name__ == "__main__":
    main()
