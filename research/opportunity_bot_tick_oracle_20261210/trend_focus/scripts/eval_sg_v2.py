"""Compare SG v1 (original) vs SG v2 (position-in-range filter) across the
30 research days (10 dev + 20 OOS).

Preserves the other four strategies unchanged.  Reports:
  - Standalone SG v1 and v2 pips per sample, per day
  - Wrong-direction / late-entry / small_loss / runner counts
  - Capture ratio: SG v2 pips / (SG v1 winners' pips) — how much of the
    profitable legs are retained
  - Combined 5-strategy totals for both versions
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
from entries_and_exits import tf_momentum, run_system, exit_fn_from_name
from exp_F_original_ml import manage_trade
from session_extreme_fakeout import session_extreme_fakeout_signals
from compression_breakout_multi import compression_breakout_multi_signals
from local_swing_reversal import local_swing_reversal_signals
from structural_trend import structural_trend_signals, manage_structural_trade
from structural_trend_v2 import structural_trend_v2_signals
from concurrent_engine import compute_concurrency_and_mtm

RESULTS = HERE.parent / "results"

M_EXIT = exit_fn_from_name("ratchet_30_10_20")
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
SG_V1_RECOG = dict(pivot_confirm_pip=5, min_progression_pip=0)
SG_V2_RECOG = dict(pivot_confirm_pip=5, min_progression_pip=0,
                     upper_frac=0.75, range_window_min=60)
SG_MGMT = dict(init_sl=15, protect_at=14, protect_lock=10,
                structural_buffer=2, pivot_confirm_pip=5, hard_trail_pip=40)


def run_strategy_single_unit(ts, bid, ask, signals, mgmt, source, dl):
    trades = []; busy = -1
    for sig in signals:
        si, sd = sig[0], sig[1]
        if int(ts[si]) < busy: continue
        tr = manage_trade(ts, bid, ask, si, sd, dl, **mgmt)
        if tr is None: continue
        tr.opened_by = source
        trades.append(tr); busy = int(tr.exit_ns)
    return trades


def run_sg(signals, ts, bid, ask, dl):
    trades = []; busy = -1
    for (si, sd, pop) in signals:
        if int(ts[si]) < busy: continue
        tr = manage_structural_trade(ts, bid, ask, si, sd, dl,
                                       pivot_opposite_price=pop, **SG_MGMT)
        if tr is None: continue
        tr.opened_by = "SG"
        trades.append(tr); busy = int(tr.exit_ns)
    return trades


def trade_mfe_mae(d, trade):
    ts, bid, ask = load_day(d)
    entry_idx = int(np.searchsorted(ts, trade.entry_ns, side="left"))
    exit_idx = int(np.searchsorted(ts, trade.exit_ns, side="left"))
    exit_idx = min(exit_idx, len(bid) - 1)
    if exit_idx <= entry_idx: return 0.0, 0.0
    sub = bid[entry_idx:exit_idx + 1]
    if trade.side == "LONG":
        mfe = (sub.max() - trade.entry_px) / PIP
        mae = max(0, (trade.entry_px - sub.min()) / PIP)
    else:
        mfe = max(0, (trade.entry_px - sub.min()) / PIP)
        mae = max(0, (sub.max() - trade.entry_px) / PIP)
    return float(mfe), float(mae)


def classify(mfe, mae, pips):
    if pips > 10 and mfe > 20: return "runner"
    if pips > 5 and mfe > 15: return "small_winner"
    if pips > 0 and mfe > 10 and (mfe - pips) >= 8: return "giveback"
    if pips > 0: return "scratch_win"
    if pips < -10 and mfe < 5: return "wrong_direction"
    if pips < -10 and mfe >= 10: return "late_entry"
    if pips < -5: return "small_loss"
    return "flat"


def process_day(d, sg_signal_fn, sg_recog):
    ts, bid, ask = load_day(d)
    s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS

    m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
    M = run_system(ts, bid, ask, m_sigs, M_EXIT, dl, "M")
    SEF = run_strategy_single_unit(ts, bid, ask,
                                     session_extreme_fakeout_signals(bid, ts, **SEF_CFG),
                                     F_MGMT, "SEF", dl)
    CB = run_strategy_single_unit(ts, bid, ask,
                                    compression_breakout_multi_signals(bid, ts, **CB_CFG),
                                    F_MGMT, "CB", dl)
    LSR = run_strategy_single_unit(ts, bid, ask,
                                     local_swing_reversal_signals(bid, ts, **LSR_CFG),
                                     I_MGMT, "LSR", dl)
    sg_sigs = sg_signal_fn(ts, bid, ask, s_ns, e_ns, **sg_recog)
    SG = run_sg(sg_sigs, ts, bid, ask, dl)
    return ts, bid, ask, s_ns, e_ns, dl, M, SEF, CB, LSR, SG


class _W:
    def __init__(self, src, tr): self.source = src; self.trade = tr


def aggregate(dates, sample_label, sg_fn, sg_recog, version_label):
    rows = []; trade_rows = []
    for d in dates:
        try:
            ts, bid, ask, s_ns, e_ns, dl, M, SEF, CB, LSR, SG = process_day(d, sg_fn, sg_recog)
        except Exception as e:
            print(f"  {d}: FAILED: {e}")
            continue
        def srn(trs): return sum(t.pips for t in trs)
        m_n = srn(M); s_n = srn(SEF); c_n = srn(CB); l_n = srn(LSR); g_n = srn(SG)
        combined = m_n + s_n + c_n + l_n + g_n

        # Classify SG trades for breakdown
        sg_class_rows = []
        for t in SG:
            mfe, mae = trade_mfe_mae(d, t)
            cl = classify(mfe, mae, t.pips)
            sg_class_rows.append(dict(class_=cl, pips=t.pips, mfe=mfe, mae=mae,
                                         entry_ns=t.entry_ns))
        sg_cl_df = pd.DataFrame(sg_class_rows)

        # Concurrency / MTM
        wraps = ([_W("M", t) for t in M] + [_W("SEF", t) for t in SEF] +
                 [_W("CB", t) for t in CB] + [_W("LSR", t) for t in LSR] +
                 [_W("SG", t) for t in SG])
        max_conc, max_mtm_dd, _, _ = compute_concurrency_and_mtm(
            wraps, ts, bid, ask, int(ts[0]), dl, stride_s=60)

        row = dict(version=version_label, sample=sample_label, date=d,
                    M_pips=round(m_n, 2), SEF_pips=round(s_n, 2),
                    CB_pips=round(c_n, 2), LSR_pips=round(l_n, 2),
                    SG_pips=round(g_n, 2), SG_tr=len(SG),
                    combined=round(combined, 2),
                    max_concurrent=max_conc,
                    max_mtm_dd=round(max_mtm_dd, 2))
        # SG class counts
        if len(sg_cl_df):
            for cl in ["runner", "small_winner", "scratch_win", "giveback",
                       "late_entry", "small_loss", "wrong_direction", "flat"]:
                sub = sg_cl_df[sg_cl_df.class_ == cl]
                row[f"SG_{cl}_n"] = len(sub)
                row[f"SG_{cl}_pips"] = round(sub.pips.sum(), 2)
        else:
            for cl in ["runner", "small_winner", "scratch_win", "giveback",
                       "late_entry", "small_loss", "wrong_direction", "flat"]:
                row[f"SG_{cl}_n"] = 0
                row[f"SG_{cl}_pips"] = 0.0
        rows.append(row)

        for t in M + SEF + CB + LSR + SG:
            trade_rows.append(dict(version=version_label, sample=sample_label,
                                     date=d, source=t.opened_by if hasattr(t, 'opened_by') else t.system,
                                     side=t.side, entry_ns=t.entry_ns,
                                     exit_ns=t.exit_ns, pips=t.pips,
                                     reason=t.reason))
    return pd.DataFrame(rows), pd.DataFrame(trade_rows)


def main():
    oos_dates = (RESULTS / "validation_dates.txt").read_text().strip().split("\n")

    # SG v1 (original) — dev + OOS
    v1_dev, v1_dev_tr = aggregate(TEN_DAYS, "dev", structural_trend_signals,
                                     SG_V1_RECOG, "v1")
    v1_oos, v1_oos_tr = aggregate(oos_dates, "oos", structural_trend_signals,
                                     SG_V1_RECOG, "v1")
    # SG v2 (position filter) — dev + OOS
    v2_dev, v2_dev_tr = aggregate(TEN_DAYS, "dev", structural_trend_v2_signals,
                                     SG_V2_RECOG, "v2")
    v2_oos, v2_oos_tr = aggregate(oos_dates, "oos", structural_trend_v2_signals,
                                     SG_V2_RECOG, "v2")

    all_days = pd.concat([v1_dev, v1_oos, v2_dev, v2_oos], ignore_index=True)
    all_trades = pd.concat([v1_dev_tr, v1_oos_tr, v2_dev_tr, v2_oos_tr],
                              ignore_index=True)
    all_days.to_csv(RESULTS / "sg_v2_comparison_daily.csv", index=False)
    all_trades.to_csv(RESULTS / "sg_v2_comparison_trades.csv", index=False)

    print("=" * 72)
    print("STANDALONE SG COMPARISON")
    print("=" * 72)
    for (version, dev_df, oos_df) in [("v1 (original)", v1_dev, v1_oos),
                                          ("v2 (pos filter)", v2_dev, v2_oos)]:
        dev_total = dev_df.SG_pips.sum(); oos_total = oos_df.SG_pips.sum()
        dev_tr = dev_df.SG_tr.sum(); oos_tr = oos_df.SG_tr.sum()
        print(f"\n{version}:")
        print(f"  dev-10:  {dev_tr} trades  {dev_total:+.2f} pips  "
              f"({dev_total/10:+.2f} p/day)")
        print(f"  OOS-20:  {oos_tr} trades  {oos_total:+.2f} pips  "
              f"({oos_total/20:+.2f} p/day)")
        print(f"  TOTAL:   {dev_tr + oos_tr} trades  "
              f"{dev_total + oos_total:+.2f} pips")

    print("\n" + "=" * 72)
    print("SG CLASS COUNTS by version (dev + OOS)")
    print("=" * 72)
    cls = ["runner", "small_winner", "scratch_win", "giveback",
           "late_entry", "small_loss", "wrong_direction", "flat"]
    for ver in ("v1", "v2"):
        sub = all_days[all_days.version == ver]
        print(f"\n{ver} (dev + OOS combined):")
        for cl in cls:
            n = sub[f"SG_{cl}_n"].sum()
            p = sub[f"SG_{cl}_pips"].sum()
            if n: print(f"  {cl:16s}  n={int(n):3d}  pips={p:+8.2f}")

    print("\n" + "=" * 72)
    print("COMBINED 5-STRATEGY (SG v1 vs v2)")
    print("=" * 72)
    for (ver, dev_df, oos_df) in [("v1", v1_dev, v1_oos), ("v2", v2_dev, v2_oos)]:
        dev_tot = dev_df.combined.sum(); oos_tot = oos_df.combined.sum()
        print(f"\n{ver}:")
        print(f"  dev-10 combined:  {dev_tot:+.2f} pips  ({dev_tot/10:+.2f} p/day)")
        print(f"  OOS-20 combined:  {oos_tot:+.2f} pips  ({oos_tot/20:+.2f} p/day)")
        print(f"  TOTAL:            {dev_tot + oos_tot:+.2f} pips across 30 days  "
              f"({(dev_tot + oos_tot)/30:+.2f} p/day)")
        print(f"  Max concurrent (any day): {max(dev_df.max_concurrent.max(), oos_df.max_concurrent.max())}")
        all_days_df = pd.concat([dev_df, oos_df])
        all_days_df = all_days_df.sort_values("date").reset_index(drop=True)
        cum = all_days_df.combined.cumsum()
        peak = cum.cummax()
        cum_dd = (peak - cum).max()
        print(f"  Max intraday MTM dd: {all_days_df.max_mtm_dd.max():.2f} pips")
        print(f"  Max cumulative MTM dd (day-close): {cum_dd:.2f} pips")


if __name__ == "__main__":
    main()
