"""Iter L2 — refine R (reversal book) within the 5-day sample.

Observation: in Iter L, R produced -24.5p on 2025-08-15 (chop) and -19.0p on 2025-07-01
(reversal). Both days lack strong directional context; the reversal fire was premature.

Refinements tested (strictly in-sample tuning on these 5 days):
  R_v2  session-extreme rejection with tighter stop (SL 10p instead of relying on trail 30p).
  R_v3  R_v2 + require the day's range so far >= 20p before firing.
  R_v4  R_v3 but with +40p target (reversal is expected to carry at least 40p).

Combined books L3_v2..v4 using the refined R. Report per-day.

Clearly marked as IN-SAMPLE TUNING on these 5 days.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import (DAYS, load_day, uk_window, PIP, NS, SLIP, Trade,
                     execute, fixed_tp_or_trail, trail_stop)
from entries_and_exits import tf_momentum, run_system, exit_fn_from_name
from day_report import per_day_stats
from iter_i_reversal import session_extreme_rejection
from iter_k_session_direction import session_v2
from iter_l_combined import (_ml_signals_existing, cross_book_overlap_sec, combine)

ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "v2"))

RESULTS = HERE.parent / "results"


def _fixed_stop(stop_pip: float):
    """Pure stop-only exit (no trail)."""
    def fn(i, bid_i, ask_i, ts_i, state):
        if state["running_pnl_pip"] <= -stop_pip:
            px = bid_i if state["side"] == +1 else ask_i
            return ("stop", px)
        return None
    return fn


def _tp_or_stop(tp: float, sl: float):
    def fn(i, bid_i, ask_i, ts_i, state):
        p = state["running_pnl_pip"]
        if p >= tp:
            return ("tp", bid_i if state["side"] == +1 else ask_i)
        if p <= -sl:
            return ("sl", bid_i if state["side"] == +1 else ask_i)
        return None
    return fn


def rejection_with_prior_range(ts, bid, ask, s_ns, e_ns, day_range_min=20.0):
    """session_extreme_rejection + "day so far must have moved >= day_range_min pips"."""
    base = session_extreme_rejection(ts, bid, ask, s_ns, e_ns,
                                      proximity_pip=1.0, rejection_pip=3.0,
                                      rejection_window_s=60)
    day_ns = int(24 * 3_600 * 1e9); hour_ns = int(3_600 * 1e9)
    sess_start_ns = (int(ts[0]) // day_ns) * day_ns + 7 * hour_ns
    sess_i = int(np.searchsorted(ts, sess_start_ns, side="left"))
    out = []
    for (i, side) in base:
        running_hi = float(bid[sess_i:i].max()) if i > sess_i else float(bid[sess_i])
        running_lo = float(bid[sess_i:i].min()) if i > sess_i else float(bid[sess_i])
        day_range = (running_hi - running_lo) / PIP
        if day_range >= day_range_min:
            out.append((i, side))
    return out


def _run_signals_exit(ts, bid, ask, signals, exit_fn, dl, name):
    return run_system(ts, bid, ask, signals, exit_fn, dl, name)


def main():
    import post_entry
    model = post_entry.train_entry_model(offset_s=30)

    all_rows = []
    for d in DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS

        m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60)
        v_sigs = _ml_signals_existing(ts, bid, ask, model)
        r_sigs = session_extreme_rejection(ts, bid, ask, s_ns, e_ns,
                                            proximity_pip=1.0, rejection_pip=3.0,
                                            rejection_window_s=60)
        r_sigs_rng = rejection_with_prior_range(ts, bid, ask, s_ns, e_ns, 20.0)
        s_sigs = session_v2(ts, bid, ask, d, net_thresh=5, pe_min=0.5, prior_h_range_min=10)

        M = _run_signals_exit(ts, bid, ask, m_sigs, exit_fn_from_name("ratchet_30_10_20"), dl, "M")
        V = _run_signals_exit(ts, bid, ask, v_sigs, exit_fn_from_name("trail_R30"), dl, "V")
        # R variants
        R_v1 = _run_signals_exit(ts, bid, ask, r_sigs, exit_fn_from_name("trail_R30"), dl, "R_v1")
        R_v2 = _run_signals_exit(ts, bid, ask, r_sigs, _tp_or_stop(40, 10), dl, "R_v2")
        R_v3 = _run_signals_exit(ts, bid, ask, r_sigs_rng, _tp_or_stop(40, 10), dl, "R_v3")
        R_v4 = _run_signals_exit(ts, bid, ask, r_sigs_rng, _tp_or_stop(40, 15), dl, "R_v4")
        S = _run_signals_exit(ts, bid, ask, s_sigs, exit_fn_from_name("trail_R30"), dl, "S")

        for name, tr in [("R_v1_prior", R_v1), ("R_v2_tpsl40_10", R_v2),
                          ("R_v3_rng20_tpsl40_10", R_v3), ("R_v4_rng20_tpsl40_15", R_v4)]:
            stats = per_day_stats(tr)
            all_rows.append(dict(system=name, date=d, **stats))
        # Combined L3 variants using each R-variant
        for Rname, Rtr in [("R_v1", R_v1), ("R_v2", R_v2), ("R_v3", R_v3), ("R_v4", R_v4)]:
            combined = combine(M, V, Rtr, S)
            stats = per_day_stats(combined)
            all_rows.append(dict(system=f"L3_M+V+{Rname}+S", date=d, **stats))

    df = pd.DataFrame(all_rows)
    # append totals per system
    totals = []
    for sysname, grp in df.groupby("system"):
        t = grp.drop(columns=["system", "date"]).sum(numeric_only=True)
        t["max_drawdown"] = grp["max_drawdown"].max()
        totals.append({"system": sysname, "date": "TOTAL", **t.to_dict()})
    df_tot = pd.concat([df, pd.DataFrame(totals)], ignore_index=True)
    df_tot.to_csv(RESULTS / "iter_l2_refine.csv", index=False)

    print("\nRefined R variants + combined L3_v*:")
    headline = df_tot[df_tot.date == "TOTAL"][["system", "trades", "wins", "losses",
                                                 "winning_pips", "losing_pips", "net",
                                                 "max_drawdown"]].sort_values("net",
                                                                               ascending=False)
    print(headline.to_string(index=False))

    print("\nPer-day L3 combinations:")
    for sysname in ["L3_M+V+R_v1+S", "L3_M+V+R_v2+S", "L3_M+V+R_v3+S", "L3_M+V+R_v4+S"]:
        sub = df[df.system == sysname]
        print(f"\n--- {sysname} ---")
        print(sub[["date", "trades", "wins", "losses", "winning_pips", "losing_pips",
                   "net", "max_drawdown"]].to_string(index=False))


if __name__ == "__main__":
    main()
