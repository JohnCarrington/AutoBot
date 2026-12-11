"""Reproduce previously-profitable standalone results using the ORIGINAL
strategy implementations, then combine under cross-strategy concurrent.

Previously-quoted standalones:
  M     : +269.0p  (part 17)
  SEF   : +204.3p  (part 17)
  LSR   : +368.1p  (part 20)
  CB    : +49.2p was COMBINED contribution; establish true standalone here.

Each strategy runs with PER-STRATEGY single-unit (its signals go through
its own busy_until gate); the strategy's own cooldown is the valid entry
dedup.  For the COMBINED run, trades from each strategy are generated
with per-strategy single-unit and then merged; no cross-strategy
busy_until, so multiple strategies may hold positions concurrently.

Original implementations preserved:
  M    : tf_momentum(30, 60, lock=30) + ratchet_30_10_20 via run_system
  SEF  : session_extreme_fakeout_signals(K=8, W=10, warmup=60, cd=1800,
          hours 7-18, min_room=15) + manage_trade F profile
  CB   : compression_breakout_multi_signals(T=10, R=8, B=3, G=3, cd=600,
          hours 05-07) + manage_trade F profile
  LSR  : local_swing_reversal_signals(C=30, R=15, K=4, W=15, cd=1800,
          hours 7-18) + manage_trade I profile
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
from entries_and_exits import tf_momentum, run_system, exit_fn_from_name
from exp_F_original_ml import manage_trade
from session_extreme_fakeout import session_extreme_fakeout_signals
from compression_breakout_multi import compression_breakout_multi_signals
from local_swing_reversal import local_swing_reversal_signals
from concurrent_engine import compute_concurrency_and_mtm

RESULTS = HERE.parent / "results"

M_EXIT = exit_fn_from_name("ratchet_30_10_20")
# Previously profitable management
F_MGMT = dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)
I_MGMT = dict(init_sl=18, protect_at=20, protect_lock=10, trail_pip=35)
SEF_CFG = dict(retreat_pip=8, watch_min=10, warmup_min=60, cooldown_s=1800,
                session_start_h=7, session_end_h=18, min_room_pip=15)
CB_CFG = dict(compress_min=10, compress_rng_pip=8, break_pip=3, break_gap_min=3,
                cooldown_s=600, hours_start_a=5, hours_end_a=7,
                hours_start_b=5, hours_end_b=5)
LSR_CFG = dict(compress_min=30, compress_rng_pip=15, retreat_pip=4,
                watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
                hours_start=7, hours_end=18)


# --- helpers for per-strategy single-unit admission with manage_trade ---
def run_strategy_single_unit(ts, bid, ask, signals, mgmt, source, dl):
    """Admit signals one-at-a-time within this strategy, each managed with
    manage_trade(**mgmt).  Returns list of trades."""
    trades = []
    busy = -1
    for (si, sd, *_rest) in signals:
        if int(ts[si]) < busy: continue
        tr = manage_trade(ts, bid, ask, si, sd, dl, **mgmt)
        if tr is None: continue
        tr.opened_by = source
        trades.append(tr)
        busy = int(tr.exit_ns)
    return trades


def standalone_m(ts, bid, ask, s_ns, e_ns, dl):
    sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
    return run_system(ts, bid, ask, sigs, M_EXIT, dl, "M")


def standalone_sef(ts, bid, ask, dl):
    sigs = session_extreme_fakeout_signals(bid, ts, **SEF_CFG)
    return run_strategy_single_unit(ts, bid, ask, sigs, F_MGMT, "SEF", dl)


def standalone_cb(ts, bid, ask, dl):
    sigs = compression_breakout_multi_signals(bid, ts, **CB_CFG)
    return run_strategy_single_unit(ts, bid, ask, sigs, F_MGMT, "CB", dl)


def standalone_lsr(ts, bid, ask, dl):
    sigs = local_swing_reversal_signals(bid, ts, **LSR_CFG)
    return run_strategy_single_unit(ts, bid, ask, sigs, I_MGMT, "LSR", dl)


class _Wrap:
    """Lightweight adapter to match ExecutedTrade attribute access for the
    concurrency / MTM helper, without pulling in run_concurrent_engine."""
    def __init__(self, source, trade):
        self.source = source
        self.trade = trade


def main():
    print("=== Standalone reproduction (per-strategy single-unit) ===")
    print(f"{'date':12s}{'sample':8s}{'M_tr':6s}{'M_pips':10s}{'SEF_tr':7s}{'SEF_pips':10s}"
          f"{'CB_tr':6s}{'CB_pips':10s}{'LSR_tr':7s}{'LSR_pips':10s}")
    daily = []; trade_rows = []
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS

        M = standalone_m(ts, bid, ask, s_ns, e_ns, dl)
        SEF = standalone_sef(ts, bid, ask, dl)
        CB = standalone_cb(ts, bid, ask, dl)
        LSR = standalone_lsr(ts, bid, ask, dl)

        m_n = sum(t.pips for t in M); sef_n = sum(t.pips for t in SEF)
        cb_n = sum(t.pips for t in CB); lsr_n = sum(t.pips for t in LSR)
        print(f"{d}  {sample_of(d):6s} {len(M):4d}  {m_n:+8.2f} "
              f" {len(SEF):4d}  {sef_n:+8.2f}  {len(CB):4d}  {cb_n:+8.2f} "
              f" {len(LSR):4d}  {lsr_n:+8.2f}")

        # Combined (per-strategy single-unit, no cross-strategy mutual exclusion)
        combo = list(M) + list(SEF) + list(CB) + list(LSR)
        combo_net = sum(t.pips for t in combo)
        # Concurrency / MTM across the combined book
        wraps = [_Wrap("M", t) for t in M] + [_Wrap("SEF", t) for t in SEF] + \
                [_Wrap("CB", t) for t in CB] + [_Wrap("LSR", t) for t in LSR]
        max_conc, max_mtm_dd, _, _ = compute_concurrency_and_mtm(
            wraps, ts, bid, ask, int(ts[0]), dl, stride_s=60)

        daily.append(dict(
            date=d, sample=sample_of(d),
            M_tr=len(M), M_pips=round(m_n, 2),
            SEF_tr=len(SEF), SEF_pips=round(sef_n, 2),
            CB_tr=len(CB), CB_pips=round(cb_n, 2),
            LSR_tr=len(LSR), LSR_pips=round(lsr_n, 2),
            combined_tr=len(combo),
            combined_net=round(combo_net, 2),
            max_concurrent=max_conc,
            max_mtm_dd_pips=round(max_mtm_dd, 2),
        ))
        for t in M + SEF + CB + LSR:
            trade_rows.append(dict(date=d, sample=sample_of(d),
                                     source=t.opened_by if hasattr(t, 'opened_by') else t.system,
                                     side=t.side,
                                     entry_ns=t.entry_ns, exit_ns=t.exit_ns,
                                     pips=t.pips, reason=t.reason))

    df = pd.DataFrame(daily)
    df.to_csv(RESULTS / "reproduce_daily.csv", index=False)
    pd.DataFrame(trade_rows).to_csv(RESULTS / "reproduce_trades.csv", index=False)

    print("\n=== Totals ===")
    for col in ["M_tr", "M_pips", "SEF_tr", "SEF_pips", "CB_tr", "CB_pips",
                 "LSR_tr", "LSR_pips", "combined_tr", "combined_net"]:
        orig5 = df[df["sample"] == "orig5"][col].sum()
        next5 = df[df["sample"] == "next5"][col].sum()
        print(f"  {col:14s}  orig5={orig5:+9.2f}  next5={next5:+9.2f}  total={orig5+next5:+9.2f}")

    print(f"\n=== Standalone totals vs previously-quoted ===")
    totals = dict(M=df.M_pips.sum(), SEF=df.SEF_pips.sum(),
                   CB=df.CB_pips.sum(), LSR=df.LSR_pips.sum())
    print(f"  M    : actual={totals['M']:+7.2f}  quoted=+269.00  Δ={totals['M']-269.0:+6.2f}")
    print(f"  SEF  : actual={totals['SEF']:+7.2f}  quoted=+204.30  Δ={totals['SEF']-204.3:+6.2f}")
    print(f"  CB   : actual={totals['CB']:+7.2f}  (standalone — was combined contribution +49.20)")
    print(f"  LSR  : actual={totals['LSR']:+7.2f}  quoted=+368.10  Δ={totals['LSR']-368.1:+6.2f}")
    total_quoted_targets = 269.0 + 204.3 + 49.2 + 368.1
    sum_stand = sum(totals.values())
    print(f"\n  Sum of standalones: {sum_stand:+7.2f}  (indicative combined target: +890.6)")
    print(f"  Combined concurrent total: {df.combined_net.sum():+7.2f}")

    print(f"\n=== Concurrency / MTM (combined) ===")
    print(f"  Max concurrent positions (any day): {df.max_concurrent.max()}")
    print(f"  Max MTM drawdown (any day):         {df.max_mtm_dd_pips.max():.2f}")
    print(f"  Mean per-day max MTM drawdown:      {df.max_mtm_dd_pips.mean():.2f}")


if __name__ == "__main__":
    main()
