"""Experiment E — single-unit-exposure trend lifecycle + range investigation.

Comparisons (all 10 days, orig5+next5):
  1. M alone (frozen baseline, one-position-at-a-time within M)
  2. Single-unit trend lifecycle (E -> M -> A entry; C re-entry; X exhaustion)
  3. Range trades alone (V/R/S with TP10/SL15, single-unit, no overlap)
  4. Combined trend + range single-unit (range only when no trend state)

Metrics per configuration: daily net, trade count, PF, win/loss pips, aggregate
MTM drawdown.

Also: 7-weak-days investigation (days outside the top 3 trend days). Report
what was missed vs the corrected multi-swing oracle (DP at cost=2p).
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
sys.path.insert(0, str(HERE.parent.parent / "oos_transfer" / "scripts"))

from common_10d import TEN_DAYS, IN_SAMPLE, OOS, sample_of
from common import load_day, uk_window, PIP, NS, SLIP
from entries_and_exits import tf_momentum, run_system, exit_fn_from_name, trail_stop
from iter_i_reversal import session_extreme_rejection
from iter_k_session_direction import session_v2
from experiment2_lifecycle import emergence_signals, _stop_or_trail
from frozen_l3 import _ml_signals_frozen
from exp_B2_accel_fix import acc_higher_threshold

from single_unit_engine import (run_single_unit_combined, range_trades_single_unit,
                                  combined_single_unit, Trade)
from baselines_and_ceiling import dp_ceiling

RESULTS = HERE.parent / "results"


def stats(trades: list[Trade]) -> dict:
    if not trades:
        return dict(trades=0, wins=0, losses=0, winning_pips=0.0, losing_pips=0.0,
                     net=0.0, profit_factor=None, max_mtm_dd=0.0)
    wins = [t for t in trades if t.pips > 0]; losses = [t for t in trades if t.pips < 0]
    cum = 0.0; peak = 0.0; dd = 0.0
    for t in sorted(trades, key=lambda x: x.entry_ns):
        cum += t.pips; peak = max(peak, cum); dd = max(dd, peak - cum)
    return dict(trades=len(trades), wins=len(wins), losses=len(losses),
                 winning_pips=round(sum(t.pips for t in wins), 2),
                 losing_pips=round(sum(t.pips for t in losses), 2),
                 net=round(sum(t.pips for t in trades), 2),
                 profit_factor=round(sum(t.pips for t in wins) / -sum(t.pips for t in losses), 3)
                 if losses else None,
                 max_mtm_dd=round(dd, 2))


def main():
    import post_entry
    print("Training ML entry model (deterministic)…", flush=True)
    model = post_entry.train_entry_model(offset_s=30)

    daily_rows = []
    trades_by_config = {k: {d: [] for d in TEN_DAYS}
                         for k in ("M_alone", "trend_lifecycle_1U", "range_1U",
                                    "combined_1U")}
    oracle_per_day = {}

    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS

        # Available oracle (DP at cost 2p)
        avail, _ = dp_ceiling(bid, ask, ts, s_ns, e_ns, 2.0)
        oracle_per_day[d] = round(avail, 1)

        # --- Signals ---
        e_sigs = emergence_signals(ts, bid, ask, s_ns, e_ns)
        m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
        a_sigs = acc_higher_threshold(ts, bid, ask, s_ns, e_ns, 60)
        v_sigs = _ml_signals_frozen(ts, bid, ask, model)
        r_sigs = session_extreme_rejection(ts, bid, ask, s_ns, e_ns, 1.0, 3.0, 60, cooldown_min=15)
        ss_sigs = session_v2(ts, bid, ask, d, 5, 0.5, 10)

        # 1. M alone (frozen ratchet)
        M_frozen = run_system(ts, bid, ask, m_sigs, exit_fn_from_name("ratchet_30_10_20"),
                                dl, "M_frozen")
        # Convert to our Trade schema for consistent stats
        def convert(trs, label):
            out = []
            for t in trs:
                side = +1 if t.side == "LONG" else -1
                out.append(Trade(opened_by=label, reinforcements=[], side=t.side,
                                   entry_ns=t.entry_ns, entry_px=t.entry_px,
                                   exit_ns=t.exit_ns, exit_px=t.exit_px,
                                   pips=t.pips, reason=t.reason))
            return out
        M_ts = convert(M_frozen, "M")
        trades_by_config["M_alone"][d] = M_ts

        # 2. Trend lifecycle single-unit (E/M/A entries + C re-entry + X exhaustion)
        trend_tr, state = run_single_unit_combined(
            ts, bid, ask, s_ns, e_ns, e_sigs, m_sigs, a_sigs,
            init_sl=15, protect_at=25, protect_lock=10, trail_pip=30,
            exhaust_bars=15, trend_persist_min=20, broker_min_stop=4)
        trades_by_config["trend_lifecycle_1U"][d] = trend_tr

        # 3. Range alone (V+R+S, TP10/SL15, single-unit, no trend state)
        #    For "range alone" we run as if there is no trend state (all signals admitted).
        no_trend_state = {"state_at": lambda ns: (0, 0, False), "log": []}
        range_alone = range_trades_single_unit(ts, bid, ask, s_ns, e_ns,
                                                 v_sigs, r_sigs, ss_sigs,
                                                 no_trend_state, tp=10, sl=15)
        trades_by_config["range_1U"][d] = range_alone

        # 4. Combined trend + range single-unit
        combined_tr, _, _ = combined_single_unit(
            ts, bid, ask, s_ns, e_ns, e_sigs, m_sigs, a_sigs,
            v_sigs, r_sigs, ss_sigs,
            range_tp=10, range_sl=15,
            init_sl=15, protect_at=25, protect_lock=10, trail_pip=30,
            exhaust_bars=15, trend_persist_min=20, broker_min_stop=4)
        trades_by_config["combined_1U"][d] = combined_tr

        # Per-day row
        row = dict(date=d, sample=sample_of(d), available_pips=oracle_per_day[d])
        for cfg in ("M_alone", "trend_lifecycle_1U", "range_1U", "combined_1U"):
            s = stats(trades_by_config[cfg][d])
            row[f"{cfg}_net"] = s["net"]
            row[f"{cfg}_trades"] = s["trades"]
            row[f"{cfg}_win_pips"] = s["winning_pips"]
            row[f"{cfg}_loss_pips"] = s["losing_pips"]
            row[f"{cfg}_dd"] = s["max_mtm_dd"]
        daily_rows.append(row)

    df = pd.DataFrame(daily_rows)
    df.to_csv(RESULTS / "exp_E_single_unit_daily.csv", index=False)

    # Config totals
    print("\n=== EXPERIMENT E — SINGLE-UNIT-EXPOSURE COMPARISON ===\n")
    cfg_rows = []
    for cfg in ("M_alone", "trend_lifecycle_1U", "range_1U", "combined_1U"):
        all_tr = sum([trades_by_config[cfg][d] for d in TEN_DAYS], [])
        s = stats(all_tr)
        # Per-sample
        orig_tr = sum([trades_by_config[cfg][d] for d in IN_SAMPLE], [])
        next_tr = sum([trades_by_config[cfg][d] for d in OOS], [])
        orig_s = stats(orig_tr); next_s = stats(next_tr)
        cfg_rows.append(dict(cfg=cfg,
                              trades=s["trades"], wins=s["wins"], losses=s["losses"],
                              winning_pips=s["winning_pips"], losing_pips=s["losing_pips"],
                              net=s["net"], PF=s["profit_factor"],
                              max_dd=s["max_mtm_dd"],
                              orig5_net=orig_s["net"], orig5_trades=orig_s["trades"],
                              next5_net=next_s["net"], next5_trades=next_s["trades"]))
    cdf = pd.DataFrame(cfg_rows)
    cdf.to_csv(RESULTS / "exp_E_config_totals.csv", index=False)
    print(cdf.to_string(index=False))

    # Daily table (compact)
    print("\n=== Daily net by configuration ===")
    compact = df[["date", "sample", "available_pips",
                   "M_alone_net", "trend_lifecycle_1U_net", "range_1U_net", "combined_1U_net"]].copy()
    compact.columns = ["date", "sample", "avail", "M_alone", "trend_1U", "range_1U", "combined_1U"]
    print(compact.to_string(index=False))

    # 7-weak-days investigation (sorted by the best-config net)
    print("\n=== 7-weak-days investigation (sort by combined_1U net; exclude top 3) ===")
    df_sorted = df.sort_values("combined_1U_net", ascending=False)
    weak = df_sorted.iloc[3:]
    print(f"Top 3 combined net: {df_sorted.iloc[:3].combined_1U_net.sum():.2f}")
    print(f"Weak 7 combined net: {weak.combined_1U_net.sum():.2f}")
    print(f"Weak 7 aggregate available: {weak.available_pips.sum():.1f}")
    for _, row in weak.iterrows():
        print(f"  {row.date} ({row['sample']}): avail={row.available_pips:7.1f}  "
               f"M_alone={row.M_alone_net:+7.1f}  trend_1U={row.trend_lifecycle_1U_net:+7.1f}  "
               f"range_1U={row.range_1U_net:+7.1f}  combined_1U={row.combined_1U_net:+7.1f}")

    # Trade-level log for combined
    combined_log = []
    for d in TEN_DAYS:
        for t in trades_by_config["combined_1U"][d]:
            combined_log.append(dict(date=d, opened_by=t.opened_by,
                                       reinforcements=len(t.reinforcements),
                                       side=t.side, entry_ns=t.entry_ns,
                                       exit_ns=t.exit_ns, pips=t.pips, reason=t.reason))
    pd.DataFrame(combined_log).to_csv(RESULTS / "exp_E_combined_trades.csv", index=False)


if __name__ == "__main__":
    main()
