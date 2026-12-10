"""Final three-strategy evaluation — M + SEF + CB through common engine.

CB canonical config: T=10, R=8, B=3, G=3, cd=600s, pre-London 5-7h.

Writes:
  results/three_strategy_final_daily.csv  — per day per source breakdown
  results/three_strategy_final_trades.csv — every admitted trade
  results/three_strategy_final_signals.csv — every raw signal (admitted or blocked)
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
CB_CFG  = dict(compress_min=10, compress_rng_pip=8, break_pip=3, break_gap_min=3,
                cooldown_s=600, hours_start_a=5, hours_end_a=7,
                hours_start_b=5, hours_end_b=5)  # no second window


def m_exe(ts, bid, ask, idx, side, dl):
    return execute(ts, bid, ask, idx, side, dl, M_EXIT, system="M")


def make_mgmt_exe(mgmt, source):
    def _exe(ts, bid, ask, idx, side, dl):
        tr = manage_trade(ts, bid, ask, idx, side, dl, **mgmt)
        if tr is not None:
            tr.opened_by = source
        return tr
    return _exe


def main():
    rows = []; trade_rows = []; signal_rows = []
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        # Collect raw signals from each source
        raw = {"M": [], "SEF": [], "CB": []}
        sigs = []
        for (si, sd) in tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30):
            sigs.append((int(ts[si]), int(si), "M", int(sd), m_exe))
            raw["M"].append((int(ts[si]), int(si), int(sd)))
        sef_exe = make_mgmt_exe(SEF_MGMT, "SEF")
        for (si, sd, _, _) in session_extreme_fakeout_signals(bid, ts, **SEF_CFG):
            sigs.append((int(ts[si]), int(si), "SEF", int(sd), sef_exe))
            raw["SEF"].append((int(ts[si]), int(si), int(sd)))
        cb_exe = make_mgmt_exe(CB_MGMT, "CB")
        for (si, sd, _, _) in compression_breakout_multi_signals(bid, ts, **CB_CFG):
            sigs.append((int(ts[si]), int(si), "CB", int(sd), cb_exe))
            raw["CB"].append((int(ts[si]), int(si), int(sd)))

        # Run baseline M+SEF only (for delta attribution)
        bl_sigs = [s for s in sigs if s[2] != "CB"]
        bl_ex = run_common_engine(bl_sigs, ts, bid, ask, dl)
        bl_net = sum(e.trade.pips for e in bl_ex)
        # Run full three-strategy
        ex = run_common_engine(sigs, ts, bid, ask, dl)

        # Totals per source in each run
        def net_by(ex, src):
            return round(sum(e.trade.pips for e in ex if e.source == src), 2)

        row = dict(date=d, sample=sample_of(d),
                    baseline_M_sigs=len(raw["M"]),
                    baseline_SEF_sigs=len(raw["SEF"]),
                    baseline_CB_sigs=len(raw["CB"]),
                    bl_M_trades=sum(1 for e in bl_ex if e.source == "M"),
                    bl_M_net=net_by(bl_ex, "M"),
                    bl_SEF_trades=sum(1 for e in bl_ex if e.source == "SEF"),
                    bl_SEF_net=net_by(bl_ex, "SEF"),
                    bl_total_net=round(bl_net, 2),
                    full_M_trades=sum(1 for e in ex if e.source == "M"),
                    full_M_net=net_by(ex, "M"),
                    full_SEF_trades=sum(1 for e in ex if e.source == "SEF"),
                    full_SEF_net=net_by(ex, "SEF"),
                    full_CB_trades=sum(1 for e in ex if e.source == "CB"),
                    full_CB_net=net_by(ex, "CB"),
                    full_total_net=round(sum(e.trade.pips for e in ex), 2),
                    delta=round(sum(e.trade.pips for e in ex) - bl_net, 2))
        rows.append(row)

        # Trade log
        for e in ex:
            trade_rows.append(dict(date=d, sample=sample_of(d),
                                     source=e.source, side=e.trade.side,
                                     entry_ns=e.trade.entry_ns, exit_ns=e.trade.exit_ns,
                                     entry_px=e.trade.entry_px,
                                     exit_px=e.trade.exit_px,
                                     pips=e.trade.pips, reason=e.trade.reason))
        # Raw signal log (all, with admitted flag)
        admitted_ts = {int(e.trade.entry_ns) for e in ex}
        for src in raw:
            for (sig_ns, sig_idx, side) in raw[src]:
                # Admitted when the trade's entry_ns is near this signal
                # (execute delays by DELAY=2 ticks; enough to just flag by
                # search within 5s of sig_ns +/-)
                admitted = any(abs(at - sig_ns) <= 10**9 for at in admitted_ts) and \
                            any(e.source == src and abs(e.trade.entry_ns - sig_ns) <= 5 * 10**9 for e in ex)
                signal_rows.append(dict(date=d, sample=sample_of(d),
                                         source=src, sig_ns=sig_ns, side=side,
                                         admitted_full=admitted))

    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "three_strategy_final_daily.csv", index=False)
    pd.DataFrame(trade_rows).to_csv(RESULTS / "three_strategy_final_trades.csv", index=False)
    pd.DataFrame(signal_rows).to_csv(RESULTS / "three_strategy_final_signals.csv", index=False)

    print("\n=== Per-day result (common engine) ===")
    print_cols = ["date", "sample",
                   "bl_M_net", "bl_SEF_net", "bl_total_net",
                   "full_M_net", "full_SEF_net", "full_CB_net", "full_total_net",
                   "delta"]
    print(df[print_cols].to_string(index=False))

    print("\n=== Totals ===")
    for col in ["bl_M_net", "bl_SEF_net", "bl_total_net",
                 "full_M_net", "full_SEF_net", "full_CB_net", "full_total_net",
                 "delta"]:
        orig5 = df[df["sample"] == "orig5"][col].sum()
        next5 = df[df["sample"] == "next5"][col].sum()
        print(f"  {col:20s}  orig5={orig5:+7.2f}  next5={next5:+7.2f}  total={orig5+next5:+7.2f}")

    # Avg pips/day
    print(f"\nAvg per-day (baseline): {df.bl_total_net.sum() / 10:.1f} p/day")
    print(f"Avg per-day (full):     {df.full_total_net.sum() / 10:.1f} p/day")

    print("\n=== CB raw signal summary ===")
    sig_df = pd.DataFrame(signal_rows)
    cb_only = sig_df[sig_df.source == "CB"]
    print(f"CB raw fires across 10 days: {len(cb_only)}")
    cb_admit = cb_only[cb_only.admitted_full]
    print(f"CB admitted to full combined book: {len(cb_admit)}")


if __name__ == "__main__":
    main()
