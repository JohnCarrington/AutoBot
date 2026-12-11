"""Final lifecycle evaluation: M + SEF + CB_pre with widening-trail mgmt.

Canonical config: SEF/CB_pre use widening-trail (base=30, peak_threshold=50,
peak_ratio=0.4); M keeps ratchet_30_10_20 (unchanged). Compare per-day to
baseline F mgmt.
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
    return execute(ts, bid, ask, idx, side, dl, M_EXIT, system="M")


def make_f_exe(source):
    def _exe(ts, bid, ask, idx, side, dl):
        tr = manage_trade(ts, bid, ask, idx, side, dl, **F_MGMT)
        if tr is not None: tr.opened_by = source
        return tr
    return _exe


def make_widen_exe(source):
    def _exe(ts, bid, ask, idx, side, dl):
        tr = manage_trade_widening_trail(ts, bid, ask, idx, side, dl,
                                           init_sl=15.0, protect_at=18.0, protect_lock=10.0,
                                           **WIDEN_PARAMS)
        if tr is not None: tr.opened_by = source
        return tr
    return _exe


def collect(ts, bid, ask, s_ns, e_ns, sef_exe_fn, cb_exe_fn):
    sigs = []
    for (si, sd) in tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30):
        sigs.append((int(ts[si]), int(si), "M", int(sd), m_exe))
    for (si, sd, _, _) in session_extreme_fakeout_signals(bid, ts, **SEF_CFG):
        sigs.append((int(ts[si]), int(si), "SEF", int(sd), sef_exe_fn))
    for (si, sd, _, _) in compression_breakout_multi_signals(bid, ts, **CBPRE_CFG):
        sigs.append((int(ts[si]), int(si), "CB_pre", int(sd), cb_exe_fn))
    return sigs


def main():
    rows = []; trade_rows = []
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS

        # Baseline (F)
        bl_sigs = collect(ts, bid, ask, s_ns, e_ns, make_f_exe("SEF"), make_f_exe("CB_pre"))
        bl_ex, _ = run_common_engine_tracked(bl_sigs, ts, bid, ask, dl)

        # Widening trail
        w_sigs = collect(ts, bid, ask, s_ns, e_ns, make_widen_exe("SEF"), make_widen_exe("CB_pre"))
        w_ex, _ = run_common_engine_tracked(w_sigs, ts, bid, ask, dl)

        def src_nets(ex):
            r = {"M": 0.0, "SEF": 0.0, "CB_pre": 0.0}
            for e in ex: r[e.source] += e.trade.pips
            return r

        bl_n = src_nets(bl_ex); w_n = src_nets(w_ex)
        bl_tot = sum(e.trade.pips for e in bl_ex)
        w_tot = sum(e.trade.pips for e in w_ex)
        rows.append(dict(
            date=d, sample=sample_of(d),
            bl_M=round(bl_n["M"], 2), bl_SEF=round(bl_n["SEF"], 2),
            bl_CBpre=round(bl_n["CB_pre"], 2), bl_total=round(bl_tot, 2),
            w_M=round(w_n["M"], 2), w_SEF=round(w_n["SEF"], 2),
            w_CBpre=round(w_n["CB_pre"], 2), w_total=round(w_tot, 2),
            delta=round(w_tot - bl_tot, 2),
            w_trades=len(w_ex), bl_trades=len(bl_ex),
        ))
        for e in w_ex:
            trade_rows.append(dict(
                date=d, sample=sample_of(d),
                source=e.source, side=e.trade.side,
                entry_ns=e.trade.entry_ns, exit_ns=e.trade.exit_ns,
                pips=e.trade.pips, reason=e.trade.reason,
                peak_pips=getattr(e.trade, "peak_pips", None)))

    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "lifecycle_final_daily.csv", index=False)
    pd.DataFrame(trade_rows).to_csv(RESULTS / "lifecycle_final_trades.csv", index=False)

    print(df.to_string(index=False))
    print("\n=== Totals ===")
    for col in ["bl_M", "bl_SEF", "bl_CBpre", "bl_total",
                 "w_M", "w_SEF", "w_CBpre", "w_total", "delta"]:
        orig5 = df[df["sample"] == "orig5"][col].sum()
        next5 = df[df["sample"] == "next5"][col].sum()
        print(f"  {col:10s}  orig5={orig5:+8.2f}  next5={next5:+8.2f}  total={orig5+next5:+8.2f}")

    # Per-source lift
    print("\n=== Per-source lift (widening - baseline) ===")
    for src in ["M", "SEF", "CB_pre"]:
        bl_sum = df[f"bl_{src if src != 'CB_pre' else 'CBpre'}"].sum()
        w_sum = df[f"w_{src if src != 'CB_pre' else 'CBpre'}"].sum()
        print(f"  {src:7s}: baseline={bl_sum:+6.2f}  widening={w_sum:+6.2f}  Δ={w_sum - bl_sum:+6.2f}")

    # Peak pips distribution
    tdf = pd.DataFrame(trade_rows)
    print("\n=== Widening-trail trade log (peak vs captured pips) ===")
    print(tdf[tdf.pips > 0][["date", "source", "pips", "peak_pips", "reason"]].to_string(index=False))


if __name__ == "__main__":
    main()
