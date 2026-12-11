"""Test whether extending LSR's hour window into the pre-London period
captures the 10 uncovered ≥20p legs.

Cumulative baseline = M + SEF + CB_pre + LSR(hours 07-18) + widening trail
on SEF/CB_pre (part-21 confirmed +429.1).

Experiment = same but LSR hours_start lowered (05 or 06), keeping all other
LSR params unchanged, and compression range potentially loosened to cover
the 3 legs where rng_30m exceeds 15.

Common chronological engine + strict single-unit throughout.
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
# LSR management: profile I (part 20)
LSR_MGMT_I = dict(init_sl=18, protect_at=20, protect_lock=10, trail_pip=35)
# Widening-trail params (part 21)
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


def make_lsr_exe(mgmt):
    def _exe(ts, bid, ask, idx, side, dl):
        tr = manage_trade(ts, bid, ask, idx, side, dl, **mgmt)
        if tr is not None: tr.opened_by = "LSR"
        return tr
    return _exe


def collect(ts, bid, ask, s_ns, e_ns, lsr_cfg, add_intraday_lsr=True):
    """Collect signals. If lsr_cfg has hours restricted to pre-London
    (end_h <= 7) and add_intraday_lsr=True, ALSO add intraday LSR 07-18
    with original params (so we keep intraday coverage)."""
    sigs = []
    for (si, sd) in tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30):
        sigs.append((int(ts[si]), int(si), "M", int(sd), m_exe))
    sef_exe = make_widen_exe("SEF")
    for (si, sd, _, _) in session_extreme_fakeout_signals(bid, ts, **SEF_CFG):
        sigs.append((int(ts[si]), int(si), "SEF", int(sd), sef_exe))
    cb_exe = make_widen_exe("CB_pre")
    for (si, sd, _, _) in compression_breakout_multi_signals(bid, ts, **CBPRE_CFG):
        sigs.append((int(ts[si]), int(si), "CB_pre", int(sd), cb_exe))
    lsr_exe = make_lsr_exe(LSR_MGMT_I)
    for (si, sd, _, _) in local_swing_reversal_signals(bid, ts, **lsr_cfg):
        sigs.append((int(ts[si]), int(si), "LSR", int(sd), lsr_exe))
    # If lsr_cfg is pre-London only, also add intraday LSR 07-18
    if add_intraday_lsr and lsr_cfg.get("hours_end", 18) <= 7:
        intraday_cfg = dict(compress_min=30, compress_rng_pip=15, retreat_pip=4,
                             watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
                             hours_start=7, hours_end=18)
        for (si, sd, _, _) in local_swing_reversal_signals(bid, ts, **intraday_cfg):
            sigs.append((int(ts[si]), int(si), "LSR", int(sd), lsr_exe))
    return sigs


def main():
    per_day = {}
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        per_day[d] = (ts, bid, ask, s_ns, e_ns, dl)

    # LSR configurations to test
    lsr_configs = [
        # Original part-20 config (cumulative baseline)
        ("LSR_07-18_C30_R15",   dict(compress_min=30, compress_rng_pip=15, retreat_pip=4,
                                          watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
                                          hours_start=7, hours_end=18)),
        # LSR confined to pre-London ONLY (05-07), disable intraday LSR
        ("LSR_05-07_ONLY_C30_R15", dict(compress_min=30, compress_rng_pip=15, retreat_pip=4,
                                             watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
                                             hours_start=5, hours_end=7)),
        ("LSR_05-07_ONLY_C20_R10", dict(compress_min=20, compress_rng_pip=10, retreat_pip=4,
                                             watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
                                             hours_start=5, hours_end=7)),
        ("LSR_05-07_ONLY_C30_R10", dict(compress_min=30, compress_rng_pip=10, retreat_pip=4,
                                             watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
                                             hours_start=5, hours_end=7)),
        # Strict: pre-London only + tight compression + K=5
        ("LSR_05-07_strict",       dict(compress_min=30, compress_rng_pip=8, retreat_pip=3,
                                             watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
                                             hours_start=5, hours_end=7)),
        # Very strict with bigger retreat
        ("LSR_05-07_K5_R10",       dict(compress_min=30, compress_rng_pip=10, retreat_pip=5,
                                             watch_min=10, touch_tol_pip=0.5, cooldown_s=1800,
                                             hours_start=5, hours_end=7)),
        # Keep intraday LSR but also add a pre-London LSR window
        # (we'll handle by concatenating signals from two LSR calls)
    ]

    # Uncovered legs (identified in characterisation step)
    uncovered = {
        "2025-07-07": [("05:04:55", "SHORT"), ("07:30:06", "LONG")],
        "2026-01-23": [("07:43:30", "SHORT")],
        "2025-10-09": [("06:09:49", "SHORT")],
        "2026-03-04": [("06:04:36", "LONG")],
        "2025-08-14": [("06:28:01", "LONG"), ("07:33:09", "SHORT")],
        "2026-01-12": [("06:10:01", "LONG")],
        "2025-09-29": [("05:04:58", "LONG"), ("11:19:21", "LONG")],
    }

    def leg_covered_by_fire(leg_time_str, leg_side, fire_ts_list, day_ns_start):
        # Convert leg_time_str to ns
        h, m, s = map(int, leg_time_str.split(":"))
        leg_ns = day_ns_start + (h * 3600 + m * 60 + s) * NS
        win_ns = 15 * 60 * NS
        for (ft, fs) in fire_ts_list:
            if fs == leg_side and abs(ft - leg_ns) <= win_ns:
                return True
        return False

    rows = []
    for (lab, lsr_cfg) in lsr_configs:
        total = 0.0
        uncov_captured = 0; uncov_total = sum(len(v) for v in uncovered.values())
        src_nets = {"M": 0.0, "SEF": 0.0, "CB_pre": 0.0, "LSR": 0.0}
        per_day_nets = {}
        lsr_raw_total = 0; lsr_admitted_total = 0
        for d in TEN_DAYS:
            ts, bid, ask, s_ns, e_ns, dl = per_day[d]
            sigs = collect(ts, bid, ask, s_ns, e_ns, lsr_cfg)
            ex, skip = run_common_engine_tracked(sigs, ts, bid, ask, dl)
            total += sum(e.trade.pips for e in ex)
            per_day_nets[d] = sum(e.trade.pips for e in ex)
            for e in ex:
                src_nets[e.source] += e.trade.pips
            # Coverage of uncovered legs — check LSR raw fires (not just admitted)
            day_ns_start = int(pd.Timestamp(d, tz="UTC").value)
            lsr_raw = local_swing_reversal_signals(bid, ts, **lsr_cfg)
            lsr_raw_total += len(lsr_raw)
            lsr_admitted_total += sum(1 for e in ex if e.source == "LSR")
            fires_ts = [(int(ts[si]), int(sd)) for (si, sd, _, _) in lsr_raw]
            for (leg_time_str, leg_side) in uncovered.get(d, []):
                side_num = +1 if leg_side == "LONG" else -1
                if leg_covered_by_fire(leg_time_str, side_num, fires_ts, day_ns_start):
                    uncov_captured += 1
        rows.append(dict(cell=lab,
                           total=round(total, 2),
                           delta_vs_429=round(total - 429.1, 2),
                           uncov_captured=f"{uncov_captured}/{uncov_total}",
                           lsr_raw=lsr_raw_total,
                           lsr_admitted=lsr_admitted_total,
                           M_net=round(src_nets["M"], 2),
                           SEF_net=round(src_nets["SEF"], 2),
                           CBpre_net=round(src_nets["CB_pre"], 2),
                           LSR_net=round(src_nets["LSR"], 2)))

    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "lsr_extended_sweep.csv", index=False)
    print("\n=== LSR extension sweep ===")
    print("Cumulative baseline (M + SEF-widen + CB_pre-widen + LSR_07-18 + I-mgmt): the FIRST row")
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
