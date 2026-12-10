"""Iter B — earlier-entry variants with fixed baseline exit (30p trail).

Entries tested (all one-position-at-a-time, 30-min session-open lockout where applicable):
  tf_R30     baseline: 30p move in previous 60min
  tf_R20     20p move in previous 60min
  tf_R15     15p move in previous 60min
  tf_R10     10p move in previous 60min
  OR_pulse_3 opening-range (07-09 UTC) break with 3p pulse, max 1/side/day
  prior60    break above/below 60-min high/low (+2p pulse)
  prior30    break above/below 30-min high/low (+2p pulse)
  pulse_W20_P50_PE60 rolling 20-min net >= 5p with path-efficiency >= 0.6
  pulse_W15_M10_PE50 rolling 15-min net >= 10p with path-efficiency >= 0.5
  first_X_30 first 30-pip one-way move of session
  first_X_20 first 20-pip one-way move of session
  first_X_15 first 15-pip one-way move of session

Each entry pairs with the baseline exit (30p trailing stop) for a head-to-head
entry comparison. Writes per-day and totals.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import DAYS, load_day, uk_window, RESEARCH_RESULTS
from entries_and_exits import (tf_momentum, opening_range_pulse, prior_n_high_low,
                                 rolling_pulse, first_X_direction, run_system, trail_stop)

DEADLINE_HOUR = 20   # UK local
EXIT_FN = trail_stop(30)
EXIT_NAME = "trail_R30"


def main():
    rows = []
    for d in DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, DEADLINE_HOUR)
        dl = e_ns - 5 * 60 * 1_000_000_000

        entry_sets = {
            "tf_R30":     tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60),
            "tf_R20":     tf_momentum(ts, bid, ask, s_ns, e_ns, 20, 60),
            "tf_R15":     tf_momentum(ts, bid, ask, s_ns, e_ns, 15, 60),
            "tf_R10":     tf_momentum(ts, bid, ask, s_ns, e_ns, 10, 60),
            "OR_pulse_3": opening_range_pulse(ts, bid, ask, d, pulse_pip=3),
            "prior60":    prior_n_high_low(ts, bid, ask, s_ns, e_ns, 60),
            "prior30":    prior_n_high_low(ts, bid, ask, s_ns, e_ns, 30),
            "pulse_W20_M5_PE60":  rolling_pulse(ts, bid, ask, s_ns, e_ns, 5, 20, 0.6),
            "pulse_W15_M10_PE50": rolling_pulse(ts, bid, ask, s_ns, e_ns, 10, 15, 0.5),
            "first_X_30": first_X_direction(ts, bid, ask, s_ns, e_ns, 30),
            "first_X_20": first_X_direction(ts, bid, ask, s_ns, e_ns, 20),
            "first_X_15": first_X_direction(ts, bid, ask, s_ns, e_ns, 15),
        }
        for name, sigs in entry_sets.items():
            trades = run_system(ts, bid, ask, sigs, EXIT_FN, dl, name)
            net = sum(t.pips for t in trades)
            w = sum(1 for t in trades if t.pips > 0)
            l = sum(1 for t in trades if t.pips < 0)
            rows.append(dict(date=d, entry=name, exit=EXIT_NAME,
                              signals=len(sigs), trades=len(trades),
                              net=round(net, 2), wins=w, losses=l))
    df = pd.DataFrame(rows)
    df.to_csv(RESEARCH_RESULTS / "iter_b_entries.csv", index=False)
    piv = df.pivot_table(index="entry", values=["trades", "net", "wins", "losses"], aggfunc="sum")
    piv = piv.sort_values("net", ascending=False)
    print("Iter B — Per-entry totals across 5 days (exit=trail 30p):")
    print(piv.to_string())
    print(f"\nBaseline tf_R30: net={piv.loc['tf_R30', 'net']:.1f} (target +193.8)")
    print(f"\nPer-day net by entry (ranked by total):")
    piv_day = df.pivot_table(index="date", columns="entry", values="net", aggfunc="sum")
    piv_day = piv_day[list(piv.index)]  # order by total net
    print(piv_day.to_string())


if __name__ == "__main__":
    main()
