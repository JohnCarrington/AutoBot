"""Phase D — evaluate lifecycle improvements over +400.7 baseline.

Three configurations, same entry set (M + SEF + CB_pre):

  A. Baseline (F management, no gate)           — reproduces +400.7
  B. Adaptive management (A1), no gate          — management delta
  C. Adaptive management + exhaustion gate      — gate delta

For each config, report daily P&L, per-source contributions, exit-reason
distribution, and (for B, C) delta vs baseline. Also sweep adaptive
parameters (stall_min, max_trail, exhaustion_cooldown) to find a plateau.

Writes:
  results/lifecycle_sweep.csv
  results/lifecycle_best_daily.csv
  results/lifecycle_best_trades.csv
  results/lifecycle_exh_blocks.csv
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
from adaptive_management import manage_trade_adaptive

RESULTS = HERE.parent / "results"
M_EXIT = exit_fn_from_name("ratchet_30_10_20")
SEF_CFG = dict(retreat_pip=8, watch_min=10, warmup_min=60, cooldown_s=1800, min_room_pip=15)
CBPRE_CFG = dict(compress_min=10, compress_rng_pip=8, break_pip=3, break_gap_min=3,
                  cooldown_s=600, hours_start_a=5, hours_end_a=7,
                  hours_start_b=5, hours_end_b=5)
# Baseline (F) management for all three strategies
F_MGMT = dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)


def m_exe_baseline(ts, bid, ask, idx, side, dl):
    return execute(ts, bid, ask, idx, side, dl, M_EXIT, system="M")


def make_fixed_exe(source):
    def _exe(ts, bid, ask, idx, side, dl):
        tr = manage_trade(ts, bid, ask, idx, side, dl, **F_MGMT)
        if tr is not None: tr.opened_by = source
        return tr
    return _exe


def make_adaptive_exe(source, adaptive_params):
    def _exe(ts, bid, ask, idx, side, dl):
        tr = manage_trade_adaptive(ts, bid, ask, idx, side, dl, **adaptive_params)
        if tr is not None: tr.opened_by = source
        return tr
    return _exe


def collect_baseline_signals(ts, bid, ask, s_ns, e_ns):
    sigs = []
    for (si, sd) in tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30):
        sigs.append((int(ts[si]), int(si), "M", int(sd), m_exe_baseline))
    sef_exe = make_fixed_exe("SEF")
    for (si, sd, _, _) in session_extreme_fakeout_signals(bid, ts, **SEF_CFG):
        sigs.append((int(ts[si]), int(si), "SEF", int(sd), sef_exe))
    cb_exe = make_fixed_exe("CB_pre")
    for (si, sd, _, _) in compression_breakout_multi_signals(bid, ts, **CBPRE_CFG):
        sigs.append((int(ts[si]), int(si), "CB_pre", int(sd), cb_exe))
    return sigs


def collect_adaptive_signals(ts, bid, ask, s_ns, e_ns, adaptive_params):
    """Use adaptive management for all three strategies (including M)."""
    sigs = []
    m_exe = make_adaptive_exe("M", adaptive_params)
    for (si, sd) in tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30):
        sigs.append((int(ts[si]), int(si), "M", int(sd), m_exe))
    sef_exe = make_adaptive_exe("SEF", adaptive_params)
    for (si, sd, _, _) in session_extreme_fakeout_signals(bid, ts, **SEF_CFG):
        sigs.append((int(ts[si]), int(si), "SEF", int(sd), sef_exe))
    cb_exe = make_adaptive_exe("CB_pre", adaptive_params)
    for (si, sd, _, _) in compression_breakout_multi_signals(bid, ts, **CBPRE_CFG):
        sigs.append((int(ts[si]), int(si), "CB_pre", int(sd), cb_exe))
    return sigs


def main():
    per_day = {}
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        per_day[d] = (ts, bid, ask, s_ns, e_ns, dl)

    # A. Baseline reproduce
    baseline_daily = {}; baseline_total = 0.0
    for d in TEN_DAYS:
        ts, bid, ask, s_ns, e_ns, dl = per_day[d]
        sigs = collect_baseline_signals(ts, bid, ask, s_ns, e_ns)
        ex, _ = run_common_engine_tracked(sigs, ts, bid, ask, dl)
        baseline_daily[d] = sum(e.trade.pips for e in ex)
        baseline_total += baseline_daily[d]
    print(f"A. Baseline (F mgmt, no gate): {baseline_total:+.2f}")

    # B. Adaptive sweep
    adaptive_cells = [
        # Structure disabled (very large threshold = no structure exits)
        ("A8_stall30_trail50_NOstruct", dict(init_sl=15, protect_at=20, protect_lock=10,
                                                   stall_min=30, max_trail_pip=50,
                                                   structure_lookback_min=5,
                                                   structure_min_retreat_pip=99)),
        ("A9_stall40_trail60_NOstruct", dict(init_sl=15, protect_at=20, protect_lock=10,
                                                   stall_min=40, max_trail_pip=60,
                                                   structure_lookback_min=5,
                                                   structure_min_retreat_pip=99)),
        ("A10_stall20_trail40_NOstruct", dict(init_sl=15, protect_at=20, protect_lock=10,
                                                    stall_min=20, max_trail_pip=40,
                                                    structure_lookback_min=5,
                                                    structure_min_retreat_pip=99)),
        ("A11_stall60_trail60_NOstruct", dict(init_sl=15, protect_at=20, protect_lock=10,
                                                    stall_min=60, max_trail_pip=60,
                                                    structure_lookback_min=5,
                                                    structure_min_retreat_pip=99)),
        # Loose structure (big retreats only)
        ("A12_stall30_trail50_struct15", dict(init_sl=15, protect_at=20, protect_lock=10,
                                                    stall_min=30, max_trail_pip=50,
                                                    structure_lookback_min=5,
                                                    structure_min_retreat_pip=15)),
        ("A13_stall30_trail50_struct20", dict(init_sl=15, protect_at=20, protect_lock=10,
                                                    stall_min=30, max_trail_pip=50,
                                                    structure_lookback_min=5,
                                                    structure_min_retreat_pip=20)),
        # Tight stall but no structure
        ("A14_stall15_trail30_NOstruct", dict(init_sl=15, protect_at=20, protect_lock=10,
                                                    stall_min=15, max_trail_pip=30,
                                                    structure_lookback_min=5,
                                                    structure_min_retreat_pip=99)),
        # Baseline-like: structure off, standard F values
        ("A15_stall45_trail30_NOstruct", dict(init_sl=15, protect_at=18, protect_lock=10,
                                                    stall_min=45, max_trail_pip=30,
                                                    structure_lookback_min=5,
                                                    structure_min_retreat_pip=99)),
    ]

    sweep_rows = []
    for (lab, aparams) in adaptive_cells:
        # Without gate
        wo_total = 0.0
        exit_reasons_wo = {}
        wo_daily = {}
        for d in TEN_DAYS:
            ts, bid, ask, s_ns, e_ns, dl = per_day[d]
            sigs = collect_adaptive_signals(ts, bid, ask, s_ns, e_ns, aparams)
            ex, _ = run_common_engine_tracked(sigs, ts, bid, ask, dl)
            wo_total += sum(e.trade.pips for e in ex)
            wo_daily[d] = sum(e.trade.pips for e in ex)
            for e in ex:
                exit_reasons_wo[e.trade.reason] = exit_reasons_wo.get(e.trade.reason, 0) + 1
        # With exhaustion gate
        for cd_s in (900, 1200, 1800, 2400):
            w_total = 0.0
            w_daily = {}; exh_blocks_total = 0; m_blocks = 0; sef_blocks = 0
            exit_reasons_w = {}
            for d in TEN_DAYS:
                ts, bid, ask, s_ns, e_ns, dl = per_day[d]
                sigs = collect_adaptive_signals(ts, bid, ask, s_ns, e_ns, aparams)
                ex, skip, exh = run_lifecycle_engine(sigs, ts, bid, ask, dl,
                                                      exhaustion_cooldown_s=cd_s)
                w_total += sum(e.trade.pips for e in ex)
                w_daily[d] = sum(e.trade.pips for e in ex)
                exh_blocks_total += len(exh)
                for e in exh:
                    if e["source"] == "M": m_blocks += 1
                    elif e["source"] == "SEF": sef_blocks += 1
                for e in ex:
                    exit_reasons_w[e.trade.reason] = exit_reasons_w.get(e.trade.reason, 0) + 1
            sweep_rows.append(dict(
                mgmt=lab, exh_cd_s=cd_s,
                total=round(w_total, 2),
                delta_vs_baseline=round(w_total - baseline_total, 2),
                total_nogate=round(wo_total, 2),
                nogate_delta=round(wo_total - baseline_total, 2),
                gate_only_delta=round(w_total - wo_total, 2),
                exh_blocks=exh_blocks_total,
                m_blocks=m_blocks, sef_blocks=sef_blocks))
        # Also record the no-gate case
    sweep_df = pd.DataFrame(sweep_rows).sort_values("total", ascending=False)
    sweep_df.to_csv(RESULTS / "lifecycle_sweep.csv", index=False)
    print("\n=== Adaptive mgmt × exhaustion-gate sweep (sorted by total) ===")
    print(sweep_df.to_string(index=False))

    # Per-day for best cell
    best = sweep_df.iloc[0]
    best_mgmt_lab = best["mgmt"]; best_cd = int(best["exh_cd_s"])
    best_params = dict(adaptive_cells)[best_mgmt_lab]
    print(f"\n=== Best: mgmt={best_mgmt_lab}  exh_cd={best_cd}s "
          f"total={best['total']:.2f}  Δ vs baseline={best['delta_vs_baseline']:.2f} ===")

    daily_rows = []; trade_rows = []; exh_block_rows = []
    for d in TEN_DAYS:
        ts, bid, ask, s_ns, e_ns, dl = per_day[d]
        # Baseline
        bl_sigs = collect_baseline_signals(ts, bid, ask, s_ns, e_ns)
        bl_ex, _ = run_common_engine_tracked(bl_sigs, ts, bid, ask, dl)
        bl_m = sum(e.trade.pips for e in bl_ex if e.source == "M")
        bl_s = sum(e.trade.pips for e in bl_ex if e.source == "SEF")
        bl_c = sum(e.trade.pips for e in bl_ex if e.source == "CB_pre")
        bl_tot = sum(e.trade.pips for e in bl_ex)

        # Adaptive + gate
        a_sigs = collect_adaptive_signals(ts, bid, ask, s_ns, e_ns, best_params)
        a_ex, a_skip, a_exh = run_lifecycle_engine(a_sigs, ts, bid, ask, dl,
                                                      exhaustion_cooldown_s=best_cd)
        a_m = sum(e.trade.pips for e in a_ex if e.source == "M")
        a_s = sum(e.trade.pips for e in a_ex if e.source == "SEF")
        a_c = sum(e.trade.pips for e in a_ex if e.source == "CB_pre")
        a_tot = sum(e.trade.pips for e in a_ex)

        daily_rows.append(dict(
            date=d, sample=sample_of(d),
            bl_M=round(bl_m, 2), bl_SEF=round(bl_s, 2), bl_CBpre=round(bl_c, 2),
            bl_total=round(bl_tot, 2),
            adp_M=round(a_m, 2), adp_SEF=round(a_s, 2), adp_CBpre=round(a_c, 2),
            adp_total=round(a_tot, 2),
            delta=round(a_tot - bl_tot, 2),
            adm=len(a_ex), exh_blocks=len(a_exh)))
        for e in a_ex:
            trade_rows.append(dict(
                date=d, sample=sample_of(d),
                source=e.source, side=e.trade.side,
                entry_ns=e.trade.entry_ns, exit_ns=e.trade.exit_ns,
                pips=e.trade.pips, reason=e.trade.reason,
                peak_pips=getattr(e.trade, "peak_pips", None)))
        for eb in a_exh:
            exh_block_rows.append(dict(date=d, sample=sample_of(d), **eb))

    ddf = pd.DataFrame(daily_rows)
    ddf.to_csv(RESULTS / "lifecycle_best_daily.csv", index=False)
    pd.DataFrame(trade_rows).to_csv(RESULTS / "lifecycle_best_trades.csv", index=False)
    pd.DataFrame(exh_block_rows).to_csv(RESULTS / "lifecycle_exh_blocks.csv", index=False)
    print(ddf.to_string(index=False))

    print("\n=== Totals ===")
    for col in ["bl_M", "bl_SEF", "bl_CBpre", "bl_total",
                 "adp_M", "adp_SEF", "adp_CBpre", "adp_total", "delta"]:
        orig5 = ddf[ddf["sample"] == "orig5"][col].sum()
        next5 = ddf[ddf["sample"] == "next5"][col].sum()
        print(f"  {col:12s}  orig5={orig5:+8.2f}  next5={next5:+8.2f}  total={orig5+next5:+8.2f}")

    # Exit-reason distribution
    tdf = pd.DataFrame(trade_rows)
    print("\n=== Exit-reason distribution (adaptive) ===")
    print(tdf.reason.value_counts().to_string())
    print("\n=== Reason × source ===")
    print(pd.crosstab(tdf.reason, tdf.source, margins=True).to_string())


if __name__ == "__main__":
    main()
