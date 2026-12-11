"""Lifecycle v3 — widening-trail + wrong-direction gate.

Builds on v2: wideningtrail mgmt (confirmed +28.4) plus a NEW gate that
blocks same-direction entries for N seconds after an initial_stop loss
(which indicates the side was fighting the actual move).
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
from common_execution_engine import run_common_engine_tracked
from common_engine_lifecycle import run_lifecycle_engine
from eval_lifecycle_v2 import manage_trade_widening_trail

RESULTS = HERE.parent / "results"
M_EXIT = exit_fn_from_name("ratchet_30_10_20")
SEF_CFG = dict(retreat_pip=8, watch_min=10, warmup_min=60, cooldown_s=1800, min_room_pip=15)
CBPRE_CFG = dict(compress_min=10, compress_rng_pip=8, break_pip=3, break_gap_min=3,
                  cooldown_s=600, hours_start_a=5, hours_end_a=7,
                  hours_start_b=5, hours_end_b=5)
F_MGMT = dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)
WIDEN_PARAMS = dict(base_trail=30.0, peak_threshold=50.0, peak_ratio=0.4)


def m_exe(ts, bid, ask, idx, side, dl):
    tr = execute(ts, bid, ask, idx, side, dl, M_EXIT, system="M")
    # M's execute uses "ratchet_trail" reason; also "SL" could be classed.
    # Only re-tag if we want gate on M losses: let's NOT re-tag here (M loses
    # often early on direction mismatches; gating same-direction would hurt).
    return tr


def make_widen_exe(source):
    def _exe(ts, bid, ask, idx, side, dl):
        tr = manage_trade_widening_trail(ts, bid, ask, idx, side, dl,
                                           init_sl=15.0, protect_at=18.0, protect_lock=10.0,
                                           **WIDEN_PARAMS)
        if tr is not None: tr.opened_by = source
        return tr
    return _exe


def collect(ts, bid, ask, s_ns, e_ns):
    sigs = []
    for (si, sd) in tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30):
        sigs.append((int(ts[si]), int(si), "M", int(sd), m_exe))
    sef_exe = make_widen_exe("SEF")
    for (si, sd, _, _) in session_extreme_fakeout_signals(bid, ts, **SEF_CFG):
        sigs.append((int(ts[si]), int(si), "SEF", int(sd), sef_exe))
    cb_exe = make_widen_exe("CB_pre")
    for (si, sd, _, _) in compression_breakout_multi_signals(bid, ts, **CBPRE_CFG):
        sigs.append((int(ts[si]), int(si), "CB_pre", int(sd), cb_exe))
    return sigs


def main():
    per_day = {}
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        per_day[d] = (ts, bid, ask, s_ns, e_ns, dl)

    # Baseline total (widening-trail, no gate)
    base_tot = 0.0
    for d in TEN_DAYS:
        ts, bid, ask, s_ns, e_ns, dl = per_day[d]
        ex, _ = run_common_engine_tracked(collect(ts, bid, ask, s_ns, e_ns), ts, bid, ask, dl)
        base_tot += sum(e.trade.pips for e in ex)
    print(f"Widening-trail no-gate baseline: {base_tot:+.2f}")

    # Wrong-direction gate sweep
    print("\n=== Wrong-direction gate sweep (initial_stop blocks same-direction re-entry) ===")
    for wd_cd in (0, 60, 180, 300, 600, 900, 1200, 1800, 2400):
        tot = 0.0; blocks_total = 0
        for d in TEN_DAYS:
            ts, bid, ask, s_ns, e_ns, dl = per_day[d]
            sigs = collect(ts, bid, ask, s_ns, e_ns)
            ex, _, exh = run_lifecycle_engine(sigs, ts, bid, ask, dl,
                                                 exhaustion_cooldown_s=0,
                                                 wrong_direction_cooldown_s=wd_cd)
            tot += sum(e.trade.pips for e in ex)
            blocks_total += len(exh)
        print(f"  wd_cd={wd_cd:4d}s  total={tot:+.2f}  Δ vs widen-no-gate={tot - base_tot:+.2f}  blocks={blocks_total}")


if __name__ == "__main__":
    main()
