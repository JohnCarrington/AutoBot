"""Iter C — better-exit variants with fixed baseline entry (tf_R30).

Exits tested (paired with tf_R30 entry, one-position-at-a-time):
  trail_R30             baseline: fixed 30-pip trailing stop.
  trail_R20             tighter trail 20p.
  trail_R15             tighter trail 15p.
  tp30                  take profit at +30p, no stop.
  tp30_trail30          target OR trail (whichever first).
  tp50_trail30          target 50 or trail 30.
  tp50_trail20          target 50 or trail 20.
  ratchet_30_15_30      loose 30p trail until +30, then tight 15p.
  ratchet_30_10_20      loose 30p trail until +20, then tight 10p.
  time_30_15_30min      loose 30p for 30 min, then tight 15p.
  be_after_15_trail30   move to BE after +15, trail 30p.
  be_after_20_trail15   move to BE after +20, trail 15p.

Report per-day net, win/loss, total vs tf_R30 + trail_R30 baseline.
"""
from __future__ import annotations
import sys
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import DAYS, load_day, uk_window, RESEARCH_RESULTS, NS
from entries_and_exits import tf_momentum, run_system, exit_fn_from_name

EXITS = ["trail_R30", "trail_R20", "trail_R15", "tp30", "tp30_trail30",
         "tp50_trail30", "tp50_trail20", "ratchet_30_15_30", "ratchet_30_10_20",
         "time_30_15_30min", "be_after_15_trail30", "be_after_20_trail15"]


def main():
    rows = []
    for d in DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20)
        dl = e_ns - 5 * 60 * NS
        entries = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60)
        for name in EXITS:
            exit_fn = exit_fn_from_name(name)
            trades = run_system(ts, bid, ask, entries, exit_fn, dl, f"tfR30-{name}")
            net = sum(t.pips for t in trades)
            w = sum(1 for t in trades if t.pips > 0)
            l = sum(1 for t in trades if t.pips < 0)
            rows.append(dict(date=d, entry="tf_R30", exit=name,
                              trades=len(trades), net=round(net, 2), wins=w, losses=l))
    df = pd.DataFrame(rows)
    df.to_csv(RESEARCH_RESULTS / "iter_c_exits.csv", index=False)
    piv = df.pivot_table(index="exit", values=["trades", "net", "wins", "losses"], aggfunc="sum")
    piv = piv.sort_values("net", ascending=False)
    print("Iter C — Per-exit totals across 5 days (entry=tf_R30):")
    print(piv.to_string())
    print(f"\nPer-day net by exit (ranked by total):")
    piv_day = df.pivot_table(index="date", columns="exit", values="net", aggfunc="sum")
    piv_day = piv_day[list(piv.index)]
    print(piv_day.to_string())


if __name__ == "__main__":
    main()
