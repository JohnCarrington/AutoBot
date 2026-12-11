"""Rerun 10 research days with:
  - EVENT-based signal generation for M, SEF, CB, LSR (no persistent-condition
    duplicates)
  - NO cooldowns
  - NO strategy-specific hour windows
  - NO warmup periods
  - NO min_room filter
  - NO global single-unit admission (concurrent engine)
  - Deadline = last tick of each day's data (no 5-min buffer, no
    arbitrary trading window)

Management parameters retained AS-IS from prior research but labelled as
RESEARCH CHOICES, not operator-authorised:
  - M: ratchet_trail(initial_R=30, tight_R=10, ratchet_at=20)    (research)
  - SEF, CB: init_sl=15, protect_at=18, protect_lock=10, trail=30 (research)
  - LSR:     init_sl=18, protect_at=20, protect_lock=10, trail=35 (research)

Genuine broker/production requirements preserved:
  - broker_min_stop = 4 pips (IG dealing rule)
  - DELAY = 2 ticks  (execution latency model)
  - SLIP  = 0.3 pips (slippage model; may be under-realistic vs 0.6-1.5 real GBPUSD spread)

Reports: raw entry events per strategy, trades admitted, per-day net pips,
concurrent exposure, mark-to-market drawdown.
"""
from __future__ import annotations
import sys
from pathlib import Path
import pandas as pd
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "experiments_v2" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "v2"))

from common_10d import TEN_DAYS, sample_of
from common import load_day, NS, execute
from entries_and_exits import exit_fn_from_name
from exp_F_original_ml import manage_trade
from strategies_event import (
    tf_momentum_event, sef_event_signals,
    cb_event_signals, lsr_event_signals,
)
from concurrent_engine import run_concurrent_engine, compute_concurrency_and_mtm

RESULTS = HERE.parent / "results"

M_EXIT = exit_fn_from_name("ratchet_30_10_20")
# Research-choice management parameters (NOT operator-authorised values)
F_MGMT = dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)
I_MGMT = dict(init_sl=18, protect_at=20, protect_lock=10, trail_pip=35)

# Recognition-only strategy params (operator-authorised philosophy via brief;
# the specific numbers remain research choices too)
SEF_RECOG = dict(retreat_pip=8, watch_min=10)
CB_RECOG = dict(compress_min=10, compress_rng_pip=8, break_pip=3, break_gap_min=3)
LSR_RECOG = dict(compress_min=30, compress_rng_pip=15, retreat_pip=4,
                  watch_min=15, touch_tol_pip=0.5)


def m_exe(ts, bid, ask, idx, side, dl):
    tr = execute(ts, bid, ask, idx, side, dl, M_EXIT, system="M")
    return tr


def make_mgmt_exe(mgmt, source):
    def _exe(ts, bid, ask, idx, side, dl):
        tr = manage_trade(ts, bid, ask, idx, side, dl, **mgmt)
        if tr is not None:
            tr.opened_by = source
        return tr
    return _exe


def build_signals(ts, bid, ask):
    s_ns = int(ts[0])
    e_ns = int(ts[-1])
    sigs = []
    # M
    for (si, sd) in tf_momentum_event(ts, bid, ask, s_ns, e_ns, 30, 60):
        sigs.append((int(ts[si]), int(si), "M", int(sd), m_exe))
    # SEF
    sef_exe = make_mgmt_exe(F_MGMT, "SEF")
    for (si, sd, *_r) in sef_event_signals(bid, ts, **SEF_RECOG):
        sigs.append((int(ts[si]), int(si), "SEF", int(sd), sef_exe))
    # CB
    cb_exe = make_mgmt_exe(F_MGMT, "CB")
    for (si, sd, *_r) in cb_event_signals(bid, ts, **CB_RECOG):
        sigs.append((int(ts[si]), int(si), "CB", int(sd), cb_exe))
    # LSR
    lsr_exe = make_mgmt_exe(I_MGMT, "LSR")
    for (si, sd, *_r) in lsr_event_signals(bid, ts, **LSR_RECOG):
        sigs.append((int(ts[si]), int(si), "LSR", int(sd), lsr_exe))
    return sigs


def main():
    rows = []; trade_rows = []
    total_events = {"M": 0, "SEF": 0, "CB": 0, "LSR": 0}
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        dl = int(ts[-1])    # deadline = last tick of day
        sigs = build_signals(ts, bid, ask)

        # Per-strategy raw event counts
        by_src = {"M": 0, "SEF": 0, "CB": 0, "LSR": 0}
        for s in sigs:
            by_src[s[2]] += 1
        for k in by_src: total_events[k] += by_src[k]

        # Concurrent engine (no single-unit)
        ex = run_concurrent_engine(sigs, ts, bid, ask, dl)

        # Per-source admitted / pips
        src = {"M": [0.0, 0], "SEF": [0.0, 0], "CB": [0.0, 0], "LSR": [0.0, 0]}
        for e in ex:
            src[e.source][0] += e.trade.pips
            src[e.source][1] += 1

        total_net = sum(e.trade.pips for e in ex)
        # Concurrency / MTM
        max_conc, max_mtm_dd, _, _ = compute_concurrency_and_mtm(
            ex, ts, bid, ask, int(ts[0]), dl, stride_s=60)

        rows.append(dict(
            date=d, sample=sample_of(d),
            M_events=by_src["M"], M_trades=src["M"][1], M_pips=round(src["M"][0], 2),
            SEF_events=by_src["SEF"], SEF_trades=src["SEF"][1], SEF_pips=round(src["SEF"][0], 2),
            CB_events=by_src["CB"], CB_trades=src["CB"][1], CB_pips=round(src["CB"][0], 2),
            LSR_events=by_src["LSR"], LSR_trades=src["LSR"][1], LSR_pips=round(src["LSR"][0], 2),
            total_events=sum(by_src.values()),
            total_trades=len(ex),
            total_net=round(total_net, 2),
            max_concurrent=max_conc,
            max_mtm_dd_pips=round(max_mtm_dd, 2),
        ))
        for e in ex:
            trade_rows.append(dict(
                date=d, sample=sample_of(d),
                source=e.source, side=e.trade.side,
                entry_ns=e.trade.entry_ns, exit_ns=e.trade.exit_ns,
                entry_px=e.trade.entry_px, exit_px=e.trade.exit_px,
                pips=e.trade.pips, reason=e.trade.reason))

    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "corrected_system_daily.csv", index=False)
    pd.DataFrame(trade_rows).to_csv(RESULTS / "corrected_system_trades.csv", index=False)

    # Per-day summary
    print("=== Per-day result (corrected system) ===")
    cols = ["date", "sample",
            "M_events", "M_trades", "M_pips",
            "SEF_events", "SEF_trades", "SEF_pips",
            "CB_events", "CB_trades", "CB_pips",
            "LSR_events", "LSR_trades", "LSR_pips",
            "total_net", "max_concurrent", "max_mtm_dd_pips"]
    print(df[cols].to_string(index=False))

    print("\n=== Totals ===")
    for col in ["M_events", "M_trades", "M_pips",
                 "SEF_events", "SEF_trades", "SEF_pips",
                 "CB_events", "CB_trades", "CB_pips",
                 "LSR_events", "LSR_trades", "LSR_pips",
                 "total_events", "total_trades", "total_net"]:
        orig5 = df[df["sample"] == "orig5"][col].sum()
        next5 = df[df["sample"] == "next5"][col].sum()
        print(f"  {col:16s}  orig5={orig5:+9.2f}  next5={next5:+9.2f}  total={orig5+next5:+9.2f}")

    print("\n=== Concurrency / MTM summary ===")
    print(f"  Max concurrent positions (any day): {df.max_concurrent.max()}")
    print(f"  Max MTM drawdown (any day):         {df.max_mtm_dd_pips.max():.2f}")
    print(f"  Sum per-day max MTM drawdown:       {df.max_mtm_dd_pips.sum():.2f}")
    print(f"  Mean per-day max MTM drawdown:      {df.max_mtm_dd_pips.mean():.2f}")

    print("\n=== Events → trades admitted ratio ===")
    for src in ["M", "SEF", "CB", "LSR"]:
        ev = df[f"{src}_events"].sum()
        tr_ = df[f"{src}_trades"].sum()
        print(f"  {src:4s}: events={ev}  trades admitted={tr_}  admit_ratio={tr_/max(ev,1):.3f}")


if __name__ == "__main__":
    main()
