"""Compression-breakout with dual time windows (pre-London + late-NY) as the
third strategy in the common-engine evaluation.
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
from common_execution_engine import run_common_engine

RESULTS = HERE.parent / "results"
M_EXIT = exit_fn_from_name("ratchet_30_10_20")
SEF_MGMT = dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)
CB_MGMT  = dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)
SEF_CFG = dict(retreat_pip=8, watch_min=10, warmup_min=60, cooldown_s=1800, min_room_pip=15)


def m_exe(ts, bid, ask, idx, side, dl):
    return execute(ts, bid, ask, idx, side, dl, M_EXIT, system="M")


def make_mgmt_exe(mgmt, source):
    def _exe(ts, bid, ask, idx, side, dl):
        tr = manage_trade(ts, bid, ask, idx, side, dl, **mgmt)
        if tr is not None:
            tr.opened_by = source
        return tr
    return _exe


def totals(ex):
    out = {"total_net": round(sum(e.trade.pips for e in ex), 2),
           "total_trades": len(ex)}
    per_src = {}
    for e in ex:
        per_src.setdefault(e.source, []).append(e.trade)
    for src, trs in per_src.items():
        out[f"{src}_trades"] = len(trs)
        out[f"{src}_net"] = round(sum(t.pips for t in trs), 2)
    return out


def main():
    per_day = {}
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        per_day[d] = (ts, bid, ask, s_ns, e_ns, dl)

    # Baseline M + SEF
    baseline_daily = {}; baseline_total = 0.0
    for d in TEN_DAYS:
        ts, bid, ask, s_ns, e_ns, dl = per_day[d]
        sigs = []
        for (si, sd) in tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30):
            sigs.append((int(ts[si]), int(si), "M", int(sd), m_exe))
        sef_exe = make_mgmt_exe(SEF_MGMT, "SEF")
        for (si, sd, _, _) in session_extreme_fakeout_signals(bid, ts, **SEF_CFG):
            sigs.append((int(ts[si]), int(si), "SEF", int(sd), sef_exe))
        ex = run_common_engine(sigs, ts, bid, ask, dl)
        baseline_daily[d] = sum(e.trade.pips for e in ex)
        baseline_total += baseline_daily[d]
    print(f"Baseline M+SEF total (common engine): {baseline_total:+.2f}")

    # Multi-window CB sweep
    cells = [
        # Robustness check around I5 (best so far)
        ("I5_preLon_T10_R8_B3",           10, 8,  3, 3, 600,  (5, 7), (5, 5)),
        ("I5_T10_R10_B3",                 10, 10, 3, 3, 600,  (5, 7), (5, 5)),
        ("I5_T10_R6_B3",                  10, 6,  3, 3, 600,  (5, 7), (5, 5)),
        ("I5_T10_R8_B2",                  10, 8,  2, 3, 600,  (5, 7), (5, 5)),
        ("I5_T10_R8_B4",                  10, 8,  4, 3, 600,  (5, 7), (5, 5)),
        ("I5_T10_R8_B3_cd300",            10, 8,  3, 3, 300,  (5, 7), (5, 5)),
        ("I5_T10_R8_B3_cd900",            10, 8,  3, 3, 900,  (5, 7), (5, 5)),
        ("I5_T10_R8_B3_G2",               10, 8,  3, 2, 600,  (5, 7), (5, 5)),
        ("I5_T10_R8_B3_G5",               10, 8,  3, 5, 600,  (5, 7), (5, 5)),
        ("I5_T8_R8_B3",                   8,  8,  3, 3, 600,  (5, 7), (5, 5)),
        ("I5_T12_R8_B3",                  12, 8,  3, 3, 600,  (5, 7), (5, 5)),
        # Wider time window variants
        ("I5+lateNY15-18",                10, 8,  3, 3, 600,  (5, 7), (15, 18)),
        ("I5+lateNY14-17",                10, 8,  3, 3, 600,  (5, 7), (14, 17)),
        ("I5+midday11-13",                10, 8,  3, 3, 600,  (5, 7), (11, 13)),
        ("I5_preLon4-7",                  10, 8,  3, 3, 600,  (4, 7), (4, 4)),
    ]
    sweep = []
    for cell in cells:
        lab, T, R, B, G, cd, (asa, aea), (bsa, bea) = cell
        total = 0.0
        src_net = {"M": 0.0, "SEF": 0.0, "CB": 0.0}
        daily_rows = []
        for d in TEN_DAYS:
            ts, bid, ask, s_ns, e_ns, dl = per_day[d]
            cb_sigs = compression_breakout_multi_signals(
                bid, ts, T, R, B, G, cd, asa, aea, bsa, bea)
            sigs = []
            for (si, sd) in tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30):
                sigs.append((int(ts[si]), int(si), "M", int(sd), m_exe))
            sef_exe = make_mgmt_exe(SEF_MGMT, "SEF")
            for (si, sd, _, _) in session_extreme_fakeout_signals(bid, ts, **SEF_CFG):
                sigs.append((int(ts[si]), int(si), "SEF", int(sd), sef_exe))
            cb_exe = make_mgmt_exe(CB_MGMT, "CB")
            for (si, sd, _, _) in cb_sigs:
                sigs.append((int(ts[si]), int(si), "CB", int(sd), cb_exe))
            ex = run_common_engine(sigs, ts, bid, ask, dl)
            total += sum(e.trade.pips for e in ex)
            for e in ex:
                src_net[e.source] += e.trade.pips
            daily_rows.append(dict(date=d, sample=sample_of(d), total_net=round(sum(e.trade.pips for e in ex), 2)))
        delta = total - baseline_total
        sweep.append(dict(cell=lab, combo_total=round(total, 2),
                            delta=round(delta, 2),
                            m_in_combo=round(src_net["M"], 2),
                            sef_in_combo=round(src_net["SEF"], 2),
                            cb_in_combo=round(src_net["CB"], 2),
                            daily=daily_rows))
    df = pd.DataFrame([{k: v for k, v in r.items() if k != "daily"} for r in sweep])
    df = df.sort_values("combo_total", ascending=False)
    print("\n=== Sweep results ===")
    print(df.to_string(index=False))
    df.to_csv(RESULTS / "cb_multiwindow_sweep.csv", index=False)

    best_row = df.iloc[0]
    best_cell = next(r for r in sweep if r["cell"] == best_row["cell"])
    print(f"\n=== Best cell per-day: {best_row['cell']} ===")
    bd = pd.DataFrame(best_cell["daily"])
    bd["baseline"] = bd.date.map(lambda d: round(baseline_daily[d], 2))
    bd["delta_vs_baseline"] = (bd.total_net - bd.baseline).round(2)
    print(bd.to_string(index=False))


if __name__ == "__main__":
    main()
