"""10-day evaluation with v3 strategies (restored strategy-specific filters)
running through the concurrent engine.

Strategies and parameters (restored from previously-profitable implementations):
  M       : tf_momentum R=30, K=60, lock_min=30  +  ratchet_30_10_20
  SEF     : K=8, W=10, warmup=60, hours 7-18, min_room=15  +  F mgmt
  CB_pre  : T=10, R=8, B=3, G=3, hours 05-07 UTC  +  F mgmt
  LSR     : T=30, R=15, K=4, W=15, touch_tol=0.5, hours 7-18  +  I mgmt

Event-based re-arm (structural, per-strategy) prevents duplicate signals
for the same opportunity.

No global single-unit admission (concurrent engine).

Reports: individual-strategy standalone results, combined result,
per-day, concurrent exposure, mark-to-market drawdown.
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
from common import load_day, uk_window, NS, execute
from entries_and_exits import exit_fn_from_name
from exp_F_original_ml import manage_trade
from strategies_event_v3 import (
    tf_momentum_event_v3, sef_event_v3_signals,
    cb_event_v3_signals, lsr_event_v3_signals,
)
from concurrent_engine import run_concurrent_engine, compute_concurrency_and_mtm

RESULTS = HERE.parent / "results"

M_EXIT = exit_fn_from_name("ratchet_30_10_20")
F_MGMT = dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)
I_MGMT = dict(init_sl=18, protect_at=20, protect_lock=10, trail_pip=35)
SEF_RECOG = dict(retreat_pip=8, watch_min=10, warmup_min=60,
                  session_start_h=7, session_end_h=18, min_room_pip=15)
CB_RECOG = dict(compress_min=10, compress_rng_pip=8, break_pip=3,
                 break_gap_min=3, hours_start=5, hours_end=7)
LSR_RECOG = dict(compress_min=30, compress_rng_pip=15, retreat_pip=4,
                  watch_min=15, touch_tol_pip=0.5, hours_start=7, hours_end=18)


def m_exe(ts, bid, ask, idx, side, dl):
    return execute(ts, bid, ask, idx, side, dl, M_EXIT, system="M")


def make_mgmt_exe(mgmt, source):
    def _exe(ts, bid, ask, idx, side, dl):
        tr = manage_trade(ts, bid, ask, idx, side, dl, **mgmt)
        if tr is not None: tr.opened_by = source
        return tr
    return _exe


def collect_sigs(ts, bid, ask, s_ns, e_ns, include):
    sigs = []
    if "M" in include:
        for (si, sd) in tf_momentum_event_v3(ts, bid, ask, s_ns, e_ns, 30, 60, 30):
            sigs.append((int(ts[si]), int(si), "M", int(sd), m_exe))
    if "SEF" in include:
        sef_exe = make_mgmt_exe(F_MGMT, "SEF")
        for (si, sd, *_r) in sef_event_v3_signals(bid, ts, **SEF_RECOG):
            sigs.append((int(ts[si]), int(si), "SEF", int(sd), sef_exe))
    if "CB" in include:
        cb_exe = make_mgmt_exe(F_MGMT, "CB")
        for (si, sd, *_r) in cb_event_v3_signals(bid, ts, **CB_RECOG):
            sigs.append((int(ts[si]), int(si), "CB", int(sd), cb_exe))
    if "LSR" in include:
        lsr_exe = make_mgmt_exe(I_MGMT, "LSR")
        for (si, sd, *_r) in lsr_event_v3_signals(bid, ts, **LSR_RECOG):
            sigs.append((int(ts[si]), int(si), "LSR", int(sd), lsr_exe))
    return sigs


def totals_src(ex):
    r = {"M": [0.0, 0], "SEF": [0.0, 0], "CB": [0.0, 0], "LSR": [0.0, 0]}
    for e in ex:
        r[e.source][0] += e.trade.pips
        r[e.source][1] += 1
    return r


def main():
    # Standalone results per strategy (concurrent — only that strategy's signals)
    print("=== Individual strategy standalone (concurrent, no other strategies) ===")
    standalone = {}
    for strat in ("M", "SEF", "CB", "LSR"):
        tot = 0.0; n = 0
        per_day = {}
        for d in TEN_DAYS:
            ts, bid, ask = load_day(d)
            s_ns, e_ns = uk_window(d, 6, 20)
            dl = int(ts[-1])
            sigs = collect_sigs(ts, bid, ask, s_ns, e_ns, {strat})
            ex = run_concurrent_engine(sigs, ts, bid, ask, dl)
            day_net = sum(e.trade.pips for e in ex)
            per_day[d] = (day_net, len(ex))
            tot += day_net; n += len(ex)
        standalone[strat] = (tot, n, per_day)
        print(f"  {strat:4s}: trades={n}  net={tot:+8.2f}  p/day={tot/10:+.2f}")

    # Combined — all four together via concurrent engine
    print("\n=== Combined M + SEF + CB_pre + LSR (concurrent engine, no single-unit) ===")
    rows = []
    trade_rows = []
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20)
        dl = int(ts[-1])
        sigs = collect_sigs(ts, bid, ask, s_ns, e_ns, {"M", "SEF", "CB", "LSR"})
        by_src_evts = {"M": 0, "SEF": 0, "CB": 0, "LSR": 0}
        for s in sigs: by_src_evts[s[2]] += 1
        ex = run_concurrent_engine(sigs, ts, bid, ask, dl)
        src = totals_src(ex)
        total_net = sum(e.trade.pips for e in ex)
        max_conc, max_mtm_dd, _, _ = compute_concurrency_and_mtm(
            ex, ts, bid, ask, int(ts[0]), dl, stride_s=60)
        rows.append(dict(
            date=d, sample=sample_of(d),
            M_evts=by_src_evts["M"], M_tr=src["M"][1], M_pips=round(src["M"][0], 2),
            SEF_evts=by_src_evts["SEF"], SEF_tr=src["SEF"][1], SEF_pips=round(src["SEF"][0], 2),
            CB_evts=by_src_evts["CB"], CB_tr=src["CB"][1], CB_pips=round(src["CB"][0], 2),
            LSR_evts=by_src_evts["LSR"], LSR_tr=src["LSR"][1], LSR_pips=round(src["LSR"][0], 2),
            total_evts=sum(by_src_evts.values()),
            total_tr=len(ex),
            total_net=round(total_net, 2),
            max_concurrent=max_conc,
            max_mtm_dd_pips=round(max_mtm_dd, 2),
        ))
        for e in ex:
            trade_rows.append(dict(date=d, sample=sample_of(d),
                                     source=e.source, side=e.trade.side,
                                     entry_ns=e.trade.entry_ns, exit_ns=e.trade.exit_ns,
                                     entry_px=e.trade.entry_px, exit_px=e.trade.exit_px,
                                     pips=e.trade.pips, reason=e.trade.reason))
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "v3_restored_daily.csv", index=False)
    pd.DataFrame(trade_rows).to_csv(RESULTS / "v3_restored_trades.csv", index=False)

    print(df[["date", "sample", "M_evts", "M_pips", "SEF_evts", "SEF_pips",
               "CB_evts", "CB_pips", "LSR_evts", "LSR_pips",
               "total_evts", "total_net", "max_concurrent", "max_mtm_dd_pips"]].to_string(index=False))

    print("\n=== Totals ===")
    for col in ["M_evts", "M_pips", "SEF_evts", "SEF_pips",
                 "CB_evts", "CB_pips", "LSR_evts", "LSR_pips",
                 "total_evts", "total_tr", "total_net"]:
        orig5 = df[df["sample"] == "orig5"][col].sum()
        next5 = df[df["sample"] == "next5"][col].sum()
        print(f"  {col:12s}  orig5={orig5:+9.2f}  next5={next5:+9.2f}  total={orig5+next5:+9.2f}")

    print("\n=== Concurrency / MTM ===")
    print(f"  Max concurrent positions (any day): {df.max_concurrent.max()}")
    print(f"  Max MTM drawdown (any day):         {df.max_mtm_dd_pips.max():.2f}")
    print(f"  Mean per-day max MTM drawdown:      {df.max_mtm_dd_pips.mean():.2f}")

    # Combined vs sum-of-standalones (do not match — concurrent engine admits all; same)
    sum_standalone = sum(v[0] for v in standalone.values())
    combined_total = df.total_net.sum()
    print(f"\n=== Standalone sum vs combined ===")
    print(f"  Sum of standalones: {sum_standalone:+8.2f}")
    print(f"  Combined concurrent: {combined_total:+8.2f}")
    print(f"  Difference:         {combined_total - sum_standalone:+8.2f} "
          f"(should be ~0 — each trade runs independently in concurrent mode)")


if __name__ == "__main__":
    main()
