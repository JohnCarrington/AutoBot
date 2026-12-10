"""Experiment 1 — V, R, S with fixed 10-pip take-profit.

Trade management rule:
  V, R, S: fire the same signal as frozen L3, but replace the 30-pip trailing
           stop (profit management) with "take profit at +10 net pips". Retain
           the 30-pip trail as a protective fallback (so a trade that moves
           adversely still has an exit).

  M: unchanged (trend strategies allowed to run).

Measurement:
  For every V/R/S OOS-and-in-sample trade under the ORIGINAL trail-30 exit,
  determine whether the trade reached +10 NET pips (entry px to current price,
  minus 0.3p slippage) at any point before the original exit. These are the
  trades the TP-10 rule would have booked as winners.

Report:
  - Per-strategy results under TP-10-or-trail-30.
  - Count of previously-losing trades converted to winners.
  - 5+5 split (orig5 vs next5).

No analyser, no new filters, no consolidation threshold, no restrictions.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common_10d import TEN_DAYS, IN_SAMPLE, OOS, sample_of

sys.path.insert(0, str(HERE.parent.parent / "oos_transfer" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))

from common import load_day, uk_window, PIP, NS, SLIP, Trade, execute
from entries_and_exits import (tf_momentum, run_system, trail_stop, exit_fn_from_name,
                                 fixed_tp_or_trail)
from iter_i_reversal import session_extreme_rejection
from iter_k_session_direction import session_v2
from frozen_l3 import _ml_signals_frozen, M_R, M_K_MIN, M_LOCK_MIN
from day_report import per_day_stats

RESULTS = HERE.parent / "results"


def _tp10_or_trail30():
    return fixed_tp_or_trail(10, 30)


def _ran_originals(ts, bid, ask, s_ns, e_ns, dl, model):
    """Produce V, R, S trades under the FROZEN exits (trail_R30)."""
    v_sigs = _ml_signals_frozen(ts, bid, ask, model)
    r_sigs = session_extreme_rejection(ts, bid, ask, s_ns, e_ns,
                                         proximity_pip=1.0, rejection_pip=3.0,
                                         rejection_window_s=60, cooldown_min=15)
    s_sigs = session_v2(ts, bid, ask, "placeholder-date-overwritten", 5, 0.5, 10)
    # S needs the date for UK-stamping; fetch it from the first tick.
    # We'll compute fresh with correct date below.
    return v_sigs, r_sigs, s_sigs


def _mfe_for_trade(ts, bid, ask, tr) -> float:
    """Max favourable excursion (in net pips, inclusive of 0.3p slippage) between
    entry and exit of a given trade. Positive if the trade ever went into profit."""
    e_idx = int(np.searchsorted(ts, tr.entry_ns, side="left"))
    x_idx = int(np.searchsorted(ts, tr.exit_ns, side="left"))
    side = +1 if tr.side == "LONG" else -1
    sub_bid = bid[e_idx:x_idx + 1]; sub_ask = ask[e_idx:x_idx + 1]
    if side == +1:
        pnl_path = (sub_bid - tr.entry_px) / PIP - SLIP
    else:
        pnl_path = (tr.entry_px - sub_ask) / PIP - SLIP
    return float(pnl_path.max()) if len(pnl_path) else -SLIP


def main():
    import post_entry
    print("Training ML entry model (deterministic)…", flush=True)
    model = post_entry.train_entry_model(offset_s=30)

    rows_per_trade = []
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS

        # M: unchanged
        m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, M_R, M_K_MIN, M_LOCK_MIN)
        M_frozen = run_system(ts, bid, ask, m_sigs,
                               exit_fn_from_name("ratchet_30_10_20"), dl, "M_frozen")

        # V, R, S original exits
        v_sigs = _ml_signals_frozen(ts, bid, ask, model)
        V_frozen = run_system(ts, bid, ask, v_sigs, trail_stop(30), dl, "V_frozen")
        r_sigs = session_extreme_rejection(ts, bid, ask, s_ns, e_ns,
                                             proximity_pip=1.0, rejection_pip=3.0,
                                             rejection_window_s=60, cooldown_min=15)
        R_frozen = run_system(ts, bid, ask, r_sigs, trail_stop(30), dl, "R_frozen")
        s_sigs = session_v2(ts, bid, ask, d, 5, 0.5, 10)
        S_frozen = run_system(ts, bid, ask, s_sigs, trail_stop(30), dl, "S_frozen")

        # V, R, S with TP10 or trail30 protective fallback
        V_tp10 = run_system(ts, bid, ask, v_sigs, _tp10_or_trail30(), dl, "V_tp10")
        R_tp10 = run_system(ts, bid, ask, r_sigs, _tp10_or_trail30(), dl, "R_tp10")
        S_tp10 = run_system(ts, bid, ask, s_sigs, _tp10_or_trail30(), dl, "S_tp10")

        # For each book, count how many originally-losing trades had MFE >= 10p.
        # (Those are the trades the TP-10 rule would have converted.)
        def record(book: str, frozen_tr: list[Trade], tp10_tr: list[Trade]):
            # Match trades by entry_ns (same signal set).
            by_entry_f = {t.entry_ns: t for t in frozen_tr}
            by_entry_t = {t.entry_ns: t for t in tp10_tr}
            entries = sorted(set(by_entry_f) | set(by_entry_t))
            for ens in entries:
                tf = by_entry_f.get(ens); tt = by_entry_t.get(ens)
                # Compute MFE from the TP10 trade's view (it has the entry anyway)
                sample = tf or tt
                mfe = _mfe_for_trade(ts, bid, ask, sample)
                rows_per_trade.append(dict(
                    date=d, sample=sample_of(d), book=book,
                    side=sample.side, entry_ns=int(ens),
                    frozen_pips=tf.pips if tf else None,
                    tp10_pips=tt.pips if tt else None,
                    mfe=round(mfe, 2),
                    frozen_outcome="win" if tf and tf.pips > 0 else ("loss" if tf else "skip"),
                    reached_10p=bool(mfe >= 10.0),
                    converted=bool(tf and tf.pips <= 0 and mfe >= 10.0),
                ))
        record("V", V_frozen, V_tp10)
        record("R", R_frozen, R_tp10)
        record("S", S_frozen, S_tp10)

    df = pd.DataFrame(rows_per_trade)
    df.to_csv(RESULTS / "exp1_trades.csv", index=False)

    # Per-book, per-sample aggregates
    print("\n=== Experiment 1 — V/R/S, TP10-or-trail30 vs trail30 ===")
    print(f"{'book':<5} {'sample':<6} {'trades':>7} {'wins':>5} {'losses':>7} "
           f"{'win_pips':>10} {'loss_pips':>11} {'net':>8} {'prev_loss_converted':>20}")
    agg = []
    for (book, sample), g in df.groupby(["book", "sample"]):
        frozen_net = g["frozen_pips"].sum()
        tp10_net = g["tp10_pips"].sum()
        tp10_wins = (g["tp10_pips"] > 0).sum()
        tp10_losses = (g["tp10_pips"] < 0).sum()
        tp10_win_pips = g.loc[g["tp10_pips"] > 0, "tp10_pips"].sum()
        tp10_loss_pips = g.loc[g["tp10_pips"] < 0, "tp10_pips"].sum()
        prev_conv = int(g["converted"].sum())
        agg.append(dict(book=book, sample=sample, frozen_net=round(frozen_net, 2),
                         tp10_net=round(tp10_net, 2), trades=len(g),
                         wins=int(tp10_wins), losses=int(tp10_losses),
                         tp10_win_pips=round(tp10_win_pips, 2),
                         tp10_loss_pips=round(tp10_loss_pips, 2),
                         prev_losses_converted=prev_conv))
        print(f"{book:<5} {sample:<6} {len(g):>7} {int(tp10_wins):>5} {int(tp10_losses):>7} "
               f"{tp10_win_pips:>10.2f} {tp10_loss_pips:>11.2f} {tp10_net:>8.2f} "
               f"{prev_conv:>20d}")
    pd.DataFrame(agg).to_csv(RESULTS / "exp1_summary.csv", index=False)

    # Totals combined per sample
    print("\n=== Combined totals per sample ===")
    tot = pd.DataFrame(agg).groupby("sample").agg(
        frozen_net=("frozen_net", "sum"),
        tp10_net=("tp10_net", "sum"),
        trades=("trades", "sum"),
        wins=("wins", "sum"),
        losses=("losses", "sum"),
        tp10_win_pips=("tp10_win_pips", "sum"),
        tp10_loss_pips=("tp10_loss_pips", "sum"),
        prev_losses_converted=("prev_losses_converted", "sum"))
    print(tot.to_string())

    # Daily tables
    print("\n=== Daily TP10 results (V+R+S combined, plus M unchanged) ===")
    # Recompute daily totals: M (unchanged) + V_tp10 + R_tp10 + S_tp10
    daily = []
    for d in TEN_DAYS:
        g = df[df.date == d]
        tp10_net_vrs = float(g["tp10_pips"].fillna(0).sum())
        trades = len(g); wins = int((g["tp10_pips"] > 0).sum())
        losses = int((g["tp10_pips"] < 0).sum())
        daily.append(dict(date=d, sample=sample_of(d),
                           vrs_tp10_net=round(tp10_net_vrs, 2),
                           vrs_tp10_trades=trades, vrs_tp10_wins=wins, vrs_tp10_losses=losses))
    dd = pd.DataFrame(daily)
    dd.to_csv(RESULTS / "exp1_daily.csv", index=False)
    print(dd.to_string(index=False))


if __name__ == "__main__":
    main()
