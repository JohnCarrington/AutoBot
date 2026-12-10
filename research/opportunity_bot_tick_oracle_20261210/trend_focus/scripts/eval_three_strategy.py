"""Evaluate the three-strategy book (M + SEF + CB) through a COMMON
chronological execution engine.

Each strategy contributes RAW SIGNALS (not completed trades). The engine walks
signals by fire time and admits one at a time under strict single-unit; each
admitted signal runs under its own strategy's management policy:
  M   : execute(..., ratchet_30_10_20)   (unchanged)
  SEF : manage_trade(..., init_sl=15, protect_at=18, protect_lock=10, trail=30)
  CB  : manage_trade(..., init_sl=15, protect_at=18, protect_lock=10, trail=30)

Step 1 — CB-only sweep to pick the best cell.
Step 2 — Three-strategy combined evaluation at the best CB cell.
Step 3 — Per-day decomposition and per-source attribution.

Writes:
  results/cb_sweep.csv
  results/three_strategy_daily.csv
  results/three_strategy_trades.csv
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

from common_10d import TEN_DAYS, sample_of
from common import load_day, uk_window, PIP, NS, execute
from entries_and_exits import tf_momentum, exit_fn_from_name
from exp_F_original_ml import manage_trade
from session_extreme_fakeout import session_extreme_fakeout_signals
from compression_breakout import compression_breakout_signals
from common_execution_engine import run_common_engine

RESULTS = HERE.parent / "results"

# M management: unchanged (ratchet_30_10_20)
M_EXIT = exit_fn_from_name("ratchet_30_10_20")

# SEF management F (best in part 17)
SEF_MGMT = dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)
# CB management: same philosophy; will sweep later if needed
CB_MGMT  = dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)

# SEF best cell (part 17)
SEF_CFG = dict(retreat_pip=8, watch_min=10, warmup_min=60, cooldown_s=1800, min_room_pip=15)


def make_m_executor():
    def exe(ts, bid, ask, idx, side, dl):
        return execute(ts, bid, ask, idx, side, dl, M_EXIT, system="M")
    return exe


def make_mgmt_executor(mgmt: dict, source: str):
    def exe(ts, bid, ask, idx, side, dl):
        tr = manage_trade(ts, bid, ask, idx, side, dl, **mgmt)
        if tr is not None:
            # tag source for attribution; `opened_by` is set by manage_trade
            tr.opened_by = source
        return tr
    return exe


def collect_signals(ts, bid, ask, s_ns, e_ns, cb_cfg):
    """Return the merged signal list (sig_ns, sig_idx, source, side, executor)."""
    sigs = []
    # --- M signals ---
    m_exe = make_m_executor()
    for (sig_idx, side) in tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30):
        sigs.append((int(ts[sig_idx]), int(sig_idx), "M", int(side), m_exe))
    # --- SEF signals ---
    sef_exe = make_mgmt_executor(SEF_MGMT, "SEF")
    for (sig_idx, side, _, _) in session_extreme_fakeout_signals(bid, ts, **SEF_CFG):
        sigs.append((int(ts[sig_idx]), int(sig_idx), "SEF", int(side), sef_exe))
    # --- CB signals ---
    cb_exe = make_mgmt_executor(CB_MGMT, "CB")
    for (sig_idx, side, _, _) in compression_breakout_signals(bid, ts, **cb_cfg):
        sigs.append((int(ts[sig_idx]), int(sig_idx), "CB", int(side), cb_exe))
    return sigs


def totals(executed):
    t_per_src = {}
    for ex in executed:
        t_per_src.setdefault(ex.source, []).append(ex.trade)
    out = {"total_net": round(sum(ex.trade.pips for ex in executed), 2),
           "total_trades": len(executed)}
    for src, trs in t_per_src.items():
        out[f"{src}_trades"] = len(trs)
        out[f"{src}_net"] = round(sum(t.pips for t in trs), 2)
    return out


def main():
    # Pre-load tick data for each day
    per_day = {}
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        per_day[d] = (ts, bid, ask, s_ns, e_ns, dl)

    # Baseline M + SEF (via common engine, no CB) for reference
    print("=== Baseline M + SEF via COMMON engine ===")
    baseline_daily = []
    baseline_total = 0.0
    for d in TEN_DAYS:
        ts, bid, ask, s_ns, e_ns, dl = per_day[d]
        sigs = []
        m_exe = make_m_executor()
        for (si, sd) in tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30):
            sigs.append((int(ts[si]), int(si), "M", int(sd), m_exe))
        sef_exe = make_mgmt_executor(SEF_MGMT, "SEF")
        for (si, sd, _, _) in session_extreme_fakeout_signals(bid, ts, **SEF_CFG):
            sigs.append((int(ts[si]), int(si), "SEF", int(sd), sef_exe))
        ex = run_common_engine(sigs, ts, bid, ask, dl)
        t = totals(ex)
        baseline_daily.append(dict(date=d, sample=sample_of(d), **t))
        baseline_total += t["total_net"]
    print(f"  Baseline M+SEF total: {baseline_total:+.2f}")
    print(pd.DataFrame(baseline_daily).to_string(index=False))

    # === Step 1 — CB-only parameter sweep ===
    cb_cells = [
        # Stricter breakout (B=6-10), longer cooldown, bigger compression — fire rarely
        ("T30_R12_B6_G5_cd1800",  dict(compress_min=30, compress_rng_pip=12, break_pip=6,  break_gap_min=5,
                                           cooldown_s=1800, warmup_min=30, entry_start_h=5, entry_end_h=18)),
        ("T30_R12_B8_G5_cd2400",  dict(compress_min=30, compress_rng_pip=12, break_pip=8,  break_gap_min=5,
                                           cooldown_s=2400, warmup_min=30, entry_start_h=5, entry_end_h=18)),
        ("T45_R15_B8_G5_cd2400",  dict(compress_min=45, compress_rng_pip=15, break_pip=8,  break_gap_min=5,
                                           cooldown_s=2400, warmup_min=30, entry_start_h=5, entry_end_h=18)),
        ("T30_R15_B6_G10_cd1800", dict(compress_min=30, compress_rng_pip=15, break_pip=6,  break_gap_min=10,
                                           cooldown_s=1800, warmup_min=30, entry_start_h=5, entry_end_h=18)),
        ("T45_R15_B6_G10_cd2400", dict(compress_min=45, compress_rng_pip=15, break_pip=6,  break_gap_min=10,
                                           cooldown_s=2400, warmup_min=30, entry_start_h=5, entry_end_h=18)),
        ("T60_R18_B8_G10_cd2400", dict(compress_min=60, compress_rng_pip=18, break_pip=8,  break_gap_min=10,
                                           cooldown_s=2400, warmup_min=30, entry_start_h=5, entry_end_h=18)),
        # Time-restricted: pre-London only (05-07h) + late NY (15-18h)
        ("T20_R10_B4_preLon", dict(compress_min=20, compress_rng_pip=10, break_pip=4, break_gap_min=5,
                                        cooldown_s=1200, warmup_min=30, entry_start_h=5, entry_end_h=7)),
        ("T20_R10_B4_lateNY", dict(compress_min=20, compress_rng_pip=10, break_pip=4, break_gap_min=5,
                                        cooldown_s=1200, warmup_min=30, entry_start_h=14, entry_end_h=18)),
        # Keep original best for comparison
        ("T20_R10_B3_G3",  dict(compress_min=20, compress_rng_pip=10, break_pip=3, break_gap_min=3,
                                   cooldown_s=900,  warmup_min=30, entry_start_h=5, entry_end_h=18)),
    ]
    sweep_rows = []
    best_label = None; best_combo = -10**9
    for (lab, cfg) in cb_cells:
        standalone_net = 0.0
        combo_net = 0.0
        tot_fires = 0; tot_trades_sa = 0
        cb_source_net = 0.0
        for d in TEN_DAYS:
            ts, bid, ask, s_ns, e_ns, dl = per_day[d]
            # Standalone CB — just CB signals through common engine
            cb_sigs = compression_breakout_signals(bid, ts, **cfg)
            tot_fires += len(cb_sigs)
            cb_exe = make_mgmt_executor(CB_MGMT, "CB")
            sa_sigs = [(int(ts[si]), int(si), "CB", int(sd), cb_exe)
                        for (si, sd, _, _) in cb_sigs]
            sa_ex = run_common_engine(sa_sigs, ts, bid, ask, dl)
            tot_trades_sa += len(sa_ex)
            standalone_net += sum(ex.trade.pips for ex in sa_ex)
            # Combined M+SEF+CB
            all_sigs = collect_signals(ts, bid, ask, s_ns, e_ns, cfg)
            all_ex = run_common_engine(all_sigs, ts, bid, ask, dl)
            combo_net += sum(ex.trade.pips for ex in all_ex)
            cb_source_net += sum(ex.trade.pips for ex in all_ex if ex.source == "CB")
        sweep_rows.append(dict(cell=lab, fires=tot_fires,
                                 sa_trades=tot_trades_sa,
                                 sa_net=round(standalone_net, 2),
                                 combo_total=round(combo_net, 2),
                                 cb_in_combo_net=round(cb_source_net, 2),
                                 delta_vs_baseline=round(combo_net - baseline_total, 2)))
        if combo_net > best_combo:
            best_combo = combo_net; best_label = lab
    sweep_df = pd.DataFrame(sweep_rows).sort_values("combo_total", ascending=False)
    sweep_df.to_csv(RESULTS / "cb_sweep.csv", index=False)
    print("\n=== CB sweep (combined M+SEF+CB via common engine) ===")
    print(sweep_df.to_string(index=False))
    best_cfg = dict(cb_cells)[best_label]
    print(f"\nBest CB cell: {best_label}  cfg={best_cfg}")
    print(f"Baseline M+SEF: {baseline_total:+.2f}  ->  M+SEF+CB: {best_combo:+.2f}  "
          f"(Δ {best_combo - baseline_total:+.2f})")

    # === Step 2 — per-day decomposition for the best cell ===
    print(f"\n=== Per-day — M+SEF+CB with best cell {best_label} ===")
    daily = []; trade_rows = []
    for d in TEN_DAYS:
        ts, bid, ask, s_ns, e_ns, dl = per_day[d]
        all_sigs = collect_signals(ts, bid, ask, s_ns, e_ns, best_cfg)
        ex = run_common_engine(all_sigs, ts, bid, ask, dl)
        t = totals(ex)
        # Per-source nets
        m_net = t.get("M_net", 0.0); sef_net = t.get("SEF_net", 0.0); cb_net = t.get("CB_net", 0.0)
        m_tr = t.get("M_trades", 0); sef_tr = t.get("SEF_trades", 0); cb_tr = t.get("CB_trades", 0)
        # Baseline for this day (M+SEF only)
        bl = next(x for x in baseline_daily if x["date"] == d)
        daily.append(dict(date=d, sample=sample_of(d),
                           M_tr=m_tr, M_net=m_net,
                           SEF_tr=sef_tr, SEF_net=sef_net,
                           CB_tr=cb_tr, CB_net=cb_net,
                           total_net=t["total_net"],
                           baseline_MsSEF=bl["total_net"],
                           delta=round(t["total_net"] - bl["total_net"], 2)))
        for e in ex:
            trade_rows.append(dict(date=d, sample=sample_of(d),
                                     source=e.source,
                                     side=e.trade.side,
                                     entry_ns=e.trade.entry_ns,
                                     exit_ns=e.trade.exit_ns,
                                     pips=e.trade.pips,
                                     reason=e.trade.reason))
    ddf = pd.DataFrame(daily)
    tdf = pd.DataFrame(trade_rows)
    ddf.to_csv(RESULTS / "three_strategy_daily.csv", index=False)
    tdf.to_csv(RESULTS / "three_strategy_trades.csv", index=False)
    print(ddf.to_string(index=False))
    print("\n=== Totals ===")
    for col in ["M_net", "SEF_net", "CB_net", "total_net", "baseline_MsSEF", "delta"]:
        orig5 = ddf[ddf["sample"] == "orig5"][col].sum()
        next5 = ddf[ddf["sample"] == "next5"][col].sum()
        print(f"  {col:16s}  orig5={orig5:+7.2f}  next5={next5:+7.2f}  total={orig5+next5:+7.2f}")


if __name__ == "__main__":
    main()
