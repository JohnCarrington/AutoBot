"""Sweep LSR recognition × management in the COMBINED 4-strategy book.

Objective of sweep is combined total P&L, not standalone LSR P&L — the
standalone leader (C30_R15_K4_W15 + I, +368 standalone) displaces too many
M/SEF winners to be the combined leader.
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

RESULTS = HERE.parent / "results"

M_EXIT = exit_fn_from_name("ratchet_30_10_20")
SEF_MGMT = dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)
CBPRE_MGMT = dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)
SEF_CFG = dict(retreat_pip=8, watch_min=10, warmup_min=60, cooldown_s=1800, min_room_pip=15)
CBPRE_CFG = dict(compress_min=10, compress_rng_pip=8, break_pip=3, break_gap_min=3,
                  cooldown_s=600,
                  hours_start_a=5, hours_end_a=7,
                  hours_start_b=5, hours_end_b=5)

RECOG_CELLS = [
    ("C30_R15_K4_W15",     dict(compress_min=30, compress_rng_pip=15, retreat_pip=4,
                                   watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
                                   hours_start=7, hours_end=18)),
    ("C30_R15_K5_W10",     dict(compress_min=30, compress_rng_pip=15, retreat_pip=5,
                                   watch_min=10, touch_tol_pip=0.5, cooldown_s=1800,
                                   hours_start=7, hours_end=18)),
    ("C30_R15_K5_W10_cd2400", dict(compress_min=30, compress_rng_pip=15, retreat_pip=5,
                                       watch_min=10, touch_tol_pip=0.5, cooldown_s=2400,
                                       hours_start=7, hours_end=18)),
    ("C30_R12_K4_W15",     dict(compress_min=30, compress_rng_pip=12, retreat_pip=4,
                                   watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
                                   hours_start=7, hours_end=18)),
    ("C20_R15_K4_W10",     dict(compress_min=20, compress_rng_pip=15, retreat_pip=4,
                                   watch_min=10, touch_tol_pip=0.5, cooldown_s=1800,
                                   hours_start=7, hours_end=18)),
    ("C30_R15_K6_W10",     dict(compress_min=30, compress_rng_pip=15, retreat_pip=6,
                                   watch_min=10, touch_tol_pip=0.5, cooldown_s=1800,
                                   hours_start=7, hours_end=18)),
]
MGMT_PROFILES = [
    ("F",       dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)),
    ("F-slow",  dict(init_sl=15, protect_at=15, protect_lock=10, trail_pip=40)),
    ("G",       dict(init_sl=10, protect_at=12, protect_lock=6,  trail_pip=25)),
    ("H",       dict(init_sl=15, protect_at=25, protect_lock=10, trail_pip=30)),
    ("I",       dict(init_sl=18, protect_at=20, protect_lock=10, trail_pip=35)),
]


def m_exe(ts, bid, ask, idx, side, dl):
    return execute(ts, bid, ask, idx, side, dl, M_EXIT, system="M")


def make_mgmt_exe(mgmt, source):
    def _exe(ts, bid, ask, idx, side, dl):
        tr = manage_trade(ts, bid, ask, idx, side, dl, **mgmt)
        if tr is not None: tr.opened_by = source
        return tr
    return _exe


def main():
    per_day = {}
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        per_day[d] = (ts, bid, ask, s_ns, e_ns, dl)

    # Baseline: 3-strategy M+SEF+CB_pre
    three_total = 0.0
    for d in TEN_DAYS:
        ts, bid, ask, s_ns, e_ns, dl = per_day[d]
        sigs = []
        for (si, sd) in tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30):
            sigs.append((int(ts[si]), int(si), "M", int(sd), m_exe))
        sef_exe = make_mgmt_exe(SEF_MGMT, "SEF")
        for (si, sd, _, _) in session_extreme_fakeout_signals(bid, ts, **SEF_CFG):
            sigs.append((int(ts[si]), int(si), "SEF", int(sd), sef_exe))
        cbpre_exe = make_mgmt_exe(CBPRE_MGMT, "CB_pre")
        for (si, sd, _, _) in compression_breakout_multi_signals(bid, ts, **CBPRE_CFG):
            sigs.append((int(ts[si]), int(si), "CB_pre", int(sd), cbpre_exe))
        ex, _ = run_common_engine_tracked(sigs, ts, bid, ask, dl)
        three_total += sum(e.trade.pips for e in ex)
    print(f"3-strategy baseline: {three_total:+.2f}")

    rows = []
    for (recog_lab, recog_cfg) in RECOG_CELLS:
        for (mgmt_lab, mgmt) in MGMT_PROFILES:
            four_total = 0.0
            lsr_net = 0.0; m_net = 0.0; sef_net = 0.0; cbpre_net = 0.0
            lsr_admits = 0
            orig5_net = 0.0; next5_net = 0.0
            for d in TEN_DAYS:
                ts, bid, ask, s_ns, e_ns, dl = per_day[d]
                lsr_exe = make_mgmt_exe(mgmt, "LSR")
                sigs = []
                for (si, sd) in tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30):
                    sigs.append((int(ts[si]), int(si), "M", int(sd), m_exe))
                sef_exe = make_mgmt_exe(SEF_MGMT, "SEF")
                for (si, sd, _, _) in session_extreme_fakeout_signals(bid, ts, **SEF_CFG):
                    sigs.append((int(ts[si]), int(si), "SEF", int(sd), sef_exe))
                cbpre_exe = make_mgmt_exe(CBPRE_MGMT, "CB_pre")
                for (si, sd, _, _) in compression_breakout_multi_signals(bid, ts, **CBPRE_CFG):
                    sigs.append((int(ts[si]), int(si), "CB_pre", int(sd), cbpre_exe))
                for (si, sd, _, _) in local_swing_reversal_signals(bid, ts, **recog_cfg):
                    sigs.append((int(ts[si]), int(si), "LSR", int(sd), lsr_exe))
                ex, _ = run_common_engine_tracked(sigs, ts, bid, ask, dl)
                day_net = sum(e.trade.pips for e in ex)
                four_total += day_net
                if sample_of(d) == "orig5": orig5_net += day_net
                else: next5_net += day_net
                for e in ex:
                    if e.source == "LSR":
                        lsr_net += e.trade.pips; lsr_admits += 1
                    elif e.source == "M": m_net += e.trade.pips
                    elif e.source == "SEF": sef_net += e.trade.pips
                    elif e.source == "CB_pre": cbpre_net += e.trade.pips
            rows.append(dict(recog=recog_lab, mgmt=mgmt_lab,
                              four_total=round(four_total, 2),
                              delta=round(four_total - three_total, 2),
                              lsr_admits=lsr_admits,
                              lsr=round(lsr_net, 2),
                              m=round(m_net, 2),
                              sef=round(sef_net, 2),
                              cbpre=round(cbpre_net, 2),
                              orig5=round(orig5_net, 2),
                              next5=round(next5_net, 2)))
    df = pd.DataFrame(rows).sort_values("four_total", ascending=False)
    df.to_csv(RESULTS / "lsr_combined_sweep.csv", index=False)
    print("\n=== 4-strategy combined sweep (sorted by total) ===")
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
