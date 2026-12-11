"""Concurrent-exposure experiment — side-by-side restricted vs unrestricted
on 10 research days.

Both runs use the SAME recognition and management parameters:
  M     : tf_momentum(30, 60, 30) + ratchet_30_10_20
  SEF   : K=8, W=10, G=60, cd=1800, min_room=15  +  F mgmt
  CB_pre: T=10, R=8, B=3, G=3, cd=600, 05-07h    +  F mgmt
  LSR   : C30_R15_K4_W15, cd=1800, 07-18h        +  I mgmt

Restricted:   common chronological engine with single-unit busy_until gate
Unrestricted: concurrent engine, every signal admits

Reports:
  Daily net pips (both)
  Per-source contributions (both)
  Max concurrent open positions (unrestricted)
  Mark-to-market drawdown (unrestricted, 60s stride)
"""
from __future__ import annotations
import sys
from pathlib import Path
import pandas as pd
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "experiments_v2" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "v2"))

from common_10d import TEN_DAYS, sample_of
from common import load_day, uk_window, NS, execute
from entries_and_exits import tf_momentum, exit_fn_from_name
from exp_F_original_ml import manage_trade
from session_extreme_fakeout import session_extreme_fakeout_signals
from compression_breakout_multi import compression_breakout_multi_signals
from local_swing_reversal import local_swing_reversal_signals
from common_execution_engine import run_common_engine_tracked
from concurrent_engine import run_concurrent_engine, compute_concurrency_and_mtm

RESULTS = HERE.parent / "results"

M_EXIT = exit_fn_from_name("ratchet_30_10_20")
SEF_CFG = dict(retreat_pip=8, watch_min=10, warmup_min=60, cooldown_s=1800, min_room_pip=15)
CBPRE_CFG = dict(compress_min=10, compress_rng_pip=8, break_pip=3, break_gap_min=3,
                  cooldown_s=600, hours_start_a=5, hours_end_a=7,
                  hours_start_b=5, hours_end_b=5)
LSR_CFG = dict(compress_min=30, compress_rng_pip=15, retreat_pip=4,
                watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
                hours_start=7, hours_end=18)
F_MGMT = dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)
I_MGMT = dict(init_sl=18, protect_at=20, protect_lock=10, trail_pip=35)


def m_exe(ts, bid, ask, idx, side, dl):
    return execute(ts, bid, ask, idx, side, dl, M_EXIT, system="M")


def make_f_exe(source):
    def _exe(ts, bid, ask, idx, side, dl):
        tr = manage_trade(ts, bid, ask, idx, side, dl, **F_MGMT)
        if tr is not None: tr.opened_by = source
        return tr
    return _exe


def make_i_exe(source):
    def _exe(ts, bid, ask, idx, side, dl):
        tr = manage_trade(ts, bid, ask, idx, side, dl, **I_MGMT)
        if tr is not None: tr.opened_by = source
        return tr
    return _exe


def collect(ts, bid, ask, s_ns, e_ns):
    sigs = []
    for (si, sd) in tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30):
        sigs.append((int(ts[si]), int(si), "M", int(sd), m_exe))
    sef_exe = make_f_exe("SEF")
    for (si, sd, _, _) in session_extreme_fakeout_signals(bid, ts, **SEF_CFG):
        sigs.append((int(ts[si]), int(si), "SEF", int(sd), sef_exe))
    cb_exe = make_f_exe("CB_pre")
    for (si, sd, _, _) in compression_breakout_multi_signals(bid, ts, **CBPRE_CFG):
        sigs.append((int(ts[si]), int(si), "CB_pre", int(sd), cb_exe))
    lsr_exe = make_i_exe("LSR")
    for (si, sd, _, _) in local_swing_reversal_signals(bid, ts, **LSR_CFG):
        sigs.append((int(ts[si]), int(si), "LSR", int(sd), lsr_exe))
    return sigs


def totals_src(ex):
    r = {"M": [0.0, 0], "SEF": [0.0, 0], "CB_pre": [0.0, 0], "LSR": [0.0, 0]}
    for e in ex:
        r[e.source][0] += e.trade.pips
        r[e.source][1] += 1
    return r


def main():
    rows = []
    trade_rows = []
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        day_start_ns = int(pd.Timestamp(d, tz="UTC").value)
        day_end_ns = day_start_ns + 24 * 3600 * NS

        sigs = collect(ts, bid, ask, s_ns, e_ns)

        # Restricted (strict single-unit)
        r_ex, _ = run_common_engine_tracked(sigs, ts, bid, ask, dl)
        r_src = totals_src(r_ex)
        r_tot = sum(e.trade.pips for e in r_ex)

        # Unrestricted (concurrent)
        u_ex = run_concurrent_engine(sigs, ts, bid, ask, dl)
        u_src = totals_src(u_ex)
        u_tot = sum(e.trade.pips for e in u_ex)
        max_conc, max_mtm_dd, conc_timeline, eq_timeline = compute_concurrency_and_mtm(
            u_ex, ts, bid, ask, s_ns, dl, stride_s=60)

        rows.append(dict(
            date=d, sample=sample_of(d),
            r_total=round(r_tot, 2),
            r_M_pips=round(r_src["M"][0], 2), r_M_n=r_src["M"][1],
            r_SEF_pips=round(r_src["SEF"][0], 2), r_SEF_n=r_src["SEF"][1],
            r_CBpre_pips=round(r_src["CB_pre"][0], 2), r_CBpre_n=r_src["CB_pre"][1],
            r_LSR_pips=round(r_src["LSR"][0], 2), r_LSR_n=r_src["LSR"][1],
            u_total=round(u_tot, 2),
            u_M_pips=round(u_src["M"][0], 2), u_M_n=u_src["M"][1],
            u_SEF_pips=round(u_src["SEF"][0], 2), u_SEF_n=u_src["SEF"][1],
            u_CBpre_pips=round(u_src["CB_pre"][0], 2), u_CBpre_n=u_src["CB_pre"][1],
            u_LSR_pips=round(u_src["LSR"][0], 2), u_LSR_n=u_src["LSR"][1],
            delta=round(u_tot - r_tot, 2),
            max_concurrent=max_conc,
            max_mtm_dd_pips=round(max_mtm_dd, 2),
        ))
        for e in u_ex:
            trade_rows.append(dict(date=d, sample=sample_of(d),
                                     source=e.source, side=e.trade.side,
                                     entry_ns=e.trade.entry_ns,
                                     exit_ns=e.trade.exit_ns,
                                     entry_px=e.trade.entry_px,
                                     exit_px=e.trade.exit_px,
                                     pips=e.trade.pips, reason=e.trade.reason))

    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "concurrent_daily.csv", index=False)
    pd.DataFrame(trade_rows).to_csv(RESULTS / "concurrent_trades.csv", index=False)

    print("=== Per-day result ===")
    print_cols = ["date", "sample",
                   "r_total", "u_total", "delta",
                   "r_M_pips", "u_M_pips",
                   "r_SEF_pips", "u_SEF_pips",
                   "r_CBpre_pips", "u_CBpre_pips",
                   "r_LSR_pips", "u_LSR_pips",
                   "max_concurrent", "max_mtm_dd_pips"]
    print(df[print_cols].to_string(index=False))

    print("\n=== Totals ===")
    for col in ["r_total", "u_total", "delta",
                 "r_M_pips", "u_M_pips", "r_SEF_pips", "u_SEF_pips",
                 "r_CBpre_pips", "u_CBpre_pips", "r_LSR_pips", "u_LSR_pips"]:
        orig5 = df[df["sample"] == "orig5"][col].sum()
        next5 = df[df["sample"] == "next5"][col].sum()
        print(f"  {col:15s}  orig5={orig5:+8.2f}  next5={next5:+8.2f}  total={orig5+next5:+8.2f}")

    print("\n=== Concurrency / drawdown summary ===")
    print(f"  Max concurrent positions (across any day): {df.max_concurrent.max()}")
    print(f"  Max mark-to-market drawdown (across days): {df.max_mtm_dd_pips.max():.2f} pips")
    print(f"  Sum of per-day max MTM drawdowns:          {df.max_mtm_dd_pips.sum():.2f} pips")
    print(f"  Mean per-day max MTM drawdown:             {df.max_mtm_dd_pips.mean():.2f} pips")

    print("\n=== Trade counts summary ===")
    for col in ["r_M_n", "u_M_n", "r_SEF_n", "u_SEF_n",
                 "r_CBpre_n", "u_CBpre_n", "r_LSR_n", "u_LSR_n"]:
        print(f"  {col:10s}: {df[col].sum()}")


if __name__ == "__main__":
    main()
