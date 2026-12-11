"""Per-day audit — for each pre-London LSR config, show which uncovered
legs are admitted vs which existing baseline trades are displaced.

Objective: distinguish days where pre-London LSR pays off (new leg
captured, no existing displacement) from days where it hurts (displaces
existing winners).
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
from entries_and_exits import tf_momentum, exit_fn_from_name
from exp_F_original_ml import manage_trade
from session_extreme_fakeout import session_extreme_fakeout_signals
from compression_breakout_multi import compression_breakout_multi_signals
from local_swing_reversal import local_swing_reversal_signals
from common_execution_engine import run_common_engine_tracked
from eval_lifecycle_v2 import manage_trade_widening_trail

RESULTS = HERE.parent / "results"
M_EXIT = exit_fn_from_name("ratchet_30_10_20")
SEF_CFG = dict(retreat_pip=8, watch_min=10, warmup_min=60, cooldown_s=1800, min_room_pip=15)
CBPRE_CFG = dict(compress_min=10, compress_rng_pip=8, break_pip=3, break_gap_min=3,
                  cooldown_s=600, hours_start_a=5, hours_end_a=7,
                  hours_start_b=5, hours_end_b=5)
LSR_INTRADAY_CFG = dict(compress_min=30, compress_rng_pip=15, retreat_pip=4,
                          watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
                          hours_start=7, hours_end=18)
LSR_MGMT_I = dict(init_sl=18, protect_at=20, protect_lock=10, trail_pip=35)
WIDEN_PARAMS = dict(base_trail=30.0, peak_threshold=50.0, peak_ratio=0.4)


def m_exe(ts, bid, ask, idx, side, dl):
    return execute(ts, bid, ask, idx, side, dl, M_EXIT, system="M")


def make_widen_exe(source):
    def _exe(ts, bid, ask, idx, side, dl):
        tr = manage_trade_widening_trail(ts, bid, ask, idx, side, dl,
                                           init_sl=15.0, protect_at=18.0, protect_lock=10.0,
                                           **WIDEN_PARAMS)
        if tr is not None: tr.opened_by = source
        return tr
    return _exe


def make_lsr_exe():
    def _exe(ts, bid, ask, idx, side, dl):
        tr = manage_trade(ts, bid, ask, idx, side, dl, **LSR_MGMT_I)
        if tr is not None: tr.opened_by = "LSR"
        return tr
    return _exe


def build_sigs(ts, bid, ask, s_ns, e_ns, with_pre_london_lsr=False, lsr_pre_cfg=None):
    sigs = []
    for (si, sd) in tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30):
        sigs.append((int(ts[si]), int(si), "M", int(sd), m_exe))
    sef_exe = make_widen_exe("SEF")
    for (si, sd, _, _) in session_extreme_fakeout_signals(bid, ts, **SEF_CFG):
        sigs.append((int(ts[si]), int(si), "SEF", int(sd), sef_exe))
    cb_exe = make_widen_exe("CB_pre")
    for (si, sd, _, _) in compression_breakout_multi_signals(bid, ts, **CBPRE_CFG):
        sigs.append((int(ts[si]), int(si), "CB_pre", int(sd), cb_exe))
    lsr_exe = make_lsr_exe()
    for (si, sd, _, _) in local_swing_reversal_signals(bid, ts, **LSR_INTRADAY_CFG):
        sigs.append((int(ts[si]), int(si), "LSR", int(sd), lsr_exe))
    if with_pre_london_lsr and lsr_pre_cfg is not None:
        for (si, sd, _, _) in local_swing_reversal_signals(bid, ts, **lsr_pre_cfg):
            sigs.append((int(ts[si]), int(si), "LSR", int(sd), lsr_exe))
    return sigs


def main():
    pre_lsr_cfg = dict(compress_min=30, compress_rng_pip=10, retreat_pip=5,
                        watch_min=10, touch_tol_pip=0.5, cooldown_s=1800,
                        hours_start=5, hours_end=7)
    per_day = {}
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        per_day[d] = (ts, bid, ask, s_ns, e_ns, dl)

    print(f"Pre-London LSR config: {pre_lsr_cfg}\n")
    rows = []
    for d in TEN_DAYS:
        ts, bid, ask, s_ns, e_ns, dl = per_day[d]
        # Baseline
        bl_sigs = build_sigs(ts, bid, ask, s_ns, e_ns, with_pre_london_lsr=False)
        bl_ex, _ = run_common_engine_tracked(bl_sigs, ts, bid, ask, dl)
        # With pre-London LSR
        full_sigs = build_sigs(ts, bid, ask, s_ns, e_ns, with_pre_london_lsr=True,
                                 lsr_pre_cfg=pre_lsr_cfg)
        full_ex, _ = run_common_engine_tracked(full_sigs, ts, bid, ask, dl)

        def nets(ex):
            r = {"M": 0.0, "SEF": 0.0, "CB_pre": 0.0, "LSR": 0.0}
            for e in ex: r[e.source] += e.trade.pips
            return r

        bln, fuln = nets(bl_ex), nets(full_ex)
        bl_tot = sum(e.trade.pips for e in bl_ex)
        full_tot = sum(e.trade.pips for e in full_ex)
        rows.append(dict(
            date=d, sample=sample_of(d),
            bl_M=round(bln["M"], 1), bl_SEF=round(bln["SEF"], 1),
            bl_CBpre=round(bln["CB_pre"], 1), bl_LSR=round(bln["LSR"], 1),
            bl_total=round(bl_tot, 2),
            fu_M=round(fuln["M"], 1), fu_SEF=round(fuln["SEF"], 1),
            fu_CBpre=round(fuln["CB_pre"], 1), fu_LSR=round(fuln["LSR"], 1),
            fu_total=round(full_tot, 2),
            delta=round(full_tot - bl_tot, 2)))

    df = pd.DataFrame(rows)
    print(df.to_string(index=False))
    print("\n=== Totals ===")
    print(f"Baseline cumul: {df.bl_total.sum():+.2f}")
    print(f"With pre-London LSR: {df.fu_total.sum():+.2f}")
    print(f"Delta: {df.fu_total.sum() - df.bl_total.sum():+.2f}")


if __name__ == "__main__":
    main()
