"""Iter H — trend-continuation re-entry.

tf_R30 + trail_R30 exits a trend prematurely when price retraces 30p from peak, even
when the trend is still intact. Investigate whether a *continuation* signal can re-enter
on the same side after exit.

Rule tested (causal, no hindsight):
  After a tf_R30 trail-stop exit (long or short), monitor the same session for a
  resumption of movement in the SAME direction. Resumption = price breaks the prior
  exit-side extreme (for a long: new session-high after the exit; for a short: new
  session-low). Re-enter on that break. Up to K re-entries per direction per day.

Baseline comparison: tf_R30+trail30 alone, same day universe.

Variants:
  H1  one re-entry per direction per day
  H2  up to two re-entries per direction per day
  H3  H1 with ratchet_30_10_20 on both the original and re-entry

Reports per-day: trades, wins, losses, winning pips, losing pips, net, max drawdown,
overlap seconds (none here — one-position-at-a-time).
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import DAYS, load_day, uk_window, PIP, NS, SLIP, Trade, execute
from entries_and_exits import tf_momentum, run_system, trail_stop, exit_fn_from_name
from day_report import per_day_stats

RESULTS = HERE.parent / "results"


def tf_r30_with_continuation(ts, bid, ask, s_ns, e_ns, dl, exit_name="trail_R30",
                              max_reentries_per_side: int = 1):
    """Run tf_R30 signals; after each exit, enable a continuation watch for the same side.
    Continuation signal: new session extreme in the direction the just-exited trade was on."""
    entries = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60)
    exit_fn = exit_fn_from_name(exit_name)
    # Pre-compute cumulative session hi/lo for the full session (from 07:00 UTC)
    day_ns = int(24 * 3_600 * 1e9); hour_ns = int(3_600 * 1e9)
    sess_start_ns = (int(ts[0]) // day_ns) * day_ns + 7 * hour_ns
    sess_i = int(np.searchsorted(ts, sess_start_ns, side="left"))
    cum_hi = np.empty(len(bid)); cum_lo = np.empty(len(bid))
    running_hi = float(bid[sess_i]) if sess_i < len(bid) else float(bid[0])
    running_lo = running_hi
    for i in range(len(bid)):
        if i < sess_i:
            cum_hi[i] = running_hi; cum_lo[i] = running_lo
            continue
        running_hi = max(running_hi, bid[i]); running_lo = min(running_lo, bid[i])
        cum_hi[i] = running_hi; cum_lo[i] = running_lo
    # run entries, with re-entry injection
    trades: list[Trade] = []
    occupied_until = -1
    reentry_counts = {+1: 0, -1: 0}
    remaining_entries = list(sorted(entries, key=lambda s: s[0]))
    while remaining_entries:
        (sig_idx, side) = remaining_entries.pop(0)
        if int(ts[sig_idx]) < occupied_until: continue
        tr = execute(ts, bid, ask, sig_idx, side, dl, exit_fn, system=f"tf_R30+cont")
        if tr is None: continue
        trades.append(tr)
        occupied_until = int(tr.exit_ns)
        # After this exit, look for a continuation: price breaks session extreme in same direction
        if reentry_counts[side] >= max_reentries_per_side: continue
        exit_idx = int(np.searchsorted(ts, tr.exit_ns, side="left"))
        hi_at_exit = cum_hi[exit_idx]; lo_at_exit = cum_lo[exit_idx]
        # Scan forward for new extreme
        reentry_signal = None
        for i in range(exit_idx + 1, len(ts)):
            if ts[i] > dl: break
            if side == +1 and bid[i] > hi_at_exit + 1 * PIP:
                reentry_signal = (i, +1); break
            if side == -1 and bid[i] < lo_at_exit - 1 * PIP:
                reentry_signal = (i, -1); break
        if reentry_signal is not None:
            reentry_counts[side] += 1
            # splice into remaining_entries at the right position
            remaining_entries.append(reentry_signal)
            remaining_entries.sort(key=lambda s: s[0])
    return trades


def main():
    variants = {
        "baseline_tf_R30+trail30": dict(exit="trail_R30", max_reentries=0),
        "H1_tf_R30+trail30_1reentry": dict(exit="trail_R30", max_reentries=1),
        "H2_tf_R30+trail30_2reentry": dict(exit="trail_R30", max_reentries=2),
        "H3_tf_R30+ratchet_1reentry": dict(exit="ratchet_30_10_20", max_reentries=1),
    }
    all_tables = []
    for name, cfg in variants.items():
        day_rows = []
        for d in DAYS:
            ts, bid, ask = load_day(d)
            s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
            if cfg["max_reentries"] == 0:
                entries = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60)
                trades = run_system(ts, bid, ask, entries, exit_fn_from_name(cfg["exit"]),
                                     dl, name)
            else:
                trades = tf_r30_with_continuation(ts, bid, ask, s_ns, e_ns, dl,
                                                   cfg["exit"], cfg["max_reentries"])
            stats = per_day_stats(trades)
            day_rows.append(dict(date=d, **stats))
        df = pd.DataFrame(day_rows)
        df.insert(0, "system", name)
        total = df.drop(columns=["system", "date"]).sum(numeric_only=True)
        total["max_drawdown"] = df["max_drawdown"].max()
        total_row = pd.DataFrame([{"system": name, "date": "TOTAL", **total.to_dict()}])
        df_full = pd.concat([df, total_row], ignore_index=True)
        all_tables.append(df_full)
        print(f"\n=== {name} ===")
        print(df_full.to_string(index=False))
    out = pd.concat(all_tables, ignore_index=True)
    out.to_csv(RESULTS / "iter_h_continuation.csv", index=False)
    print(f"\nWrote {RESULTS / 'iter_h_continuation.csv'}")


if __name__ == "__main__":
    main()
