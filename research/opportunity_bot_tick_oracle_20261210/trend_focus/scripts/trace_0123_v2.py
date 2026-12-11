"""Chronological event trace for 2026-01-23 using v2 corrected signals."""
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

from common import load_day, NS
from strategies_event_v2 import (
    tf_momentum_event_v2, sef_event_v2_signals,
    cb_event_v2_signals, lsr_event_v2_signals,
)
from exp_F_original_ml import zigzag_legs


def main():
    d = "2026-01-23"
    ts, bid, ask = load_day(d)
    s_ns = int(ts[0]); e_ns = int(ts[-1])

    legs = zigzag_legs(bid, ts, s_ns, e_ns, min_pip=20)
    print(f"=== Zig-zag legs ≥20p on {d} ===")
    for li, (ls, le, dirn, pips) in enumerate(legs):
        t1 = pd.Timestamp(ls, unit="ns", tz="UTC").strftime("%H:%M:%S")
        t2 = pd.Timestamp(le, unit="ns", tz="UTC").strftime("%H:%M:%S")
        side = "LONG" if dirn == +1 else "SHORT"
        i_s = int(np.searchsorted(ts, ls))
        i_e = int(np.searchsorted(ts, le))
        print(f"  Leg {li}: {t1} → {t2}  {side}  {pips:+.1f}p  (bid {bid[i_s]:.5f} → {bid[i_e]:.5f})")

    all_events = []
    for (i, sd) in tf_momentum_event_v2(ts, bid, ask, s_ns, e_ns, 30, 60):
        all_events.append((int(ts[i]), i, "M", sd))
    for (i, sd, *r) in sef_event_v2_signals(bid, ts, retreat_pip=8, watch_min=10):
        all_events.append((int(ts[i]), i, "SEF", sd))
    for (i, sd, *r) in cb_event_v2_signals(bid, ts, compress_min=10, compress_rng_pip=8,
                                              break_pip=3, break_gap_min=3):
        all_events.append((int(ts[i]), i, "CB", sd))
    for (i, sd, *r) in lsr_event_v2_signals(bid, ts, compress_min=30, compress_rng_pip=15,
                                               retreat_pip=4, watch_min=15, touch_tol_pip=0.5):
        all_events.append((int(ts[i]), i, "LSR", sd))
    all_events.sort()

    def leg_of(t_ns):
        for li, (ls, le, _d, _p) in enumerate(legs):
            if ls <= t_ns <= le:
                return li
        return None

    print(f"\n=== All events on {d} (v2 corrected, {len(all_events)} total) ===")
    print("  #    time       src  side    bid      ask       leg")
    for k, (t_ns, i, src, sd) in enumerate(all_events):
        side_s = "LONG " if sd == +1 else "SHORT"
        t_s = pd.Timestamp(t_ns, unit="ns", tz="UTC").strftime("%H:%M:%S")
        leg = leg_of(t_ns)
        print(f"  {k:3d}  {t_s}  {src:4s}  {side_s}  {bid[i]:.5f}  {ask[i]:.5f}  leg={leg}")

    # Per-leg grouping
    print(f"\n=== Events per leg (incl 15-min pre-leg window; same-direction) ===")
    pre_ns = 15 * 60 * NS
    for li, (ls, le, dirn, pips) in enumerate(legs):
        side = "LONG" if dirn == +1 else "SHORT"
        matched = [(t_ns, src) for (t_ns, i, src, sd) in all_events
                     if ls - pre_ns <= t_ns <= le and sd == dirn]
        t1 = pd.Timestamp(ls, unit="ns", tz="UTC").strftime("%H:%M:%S")
        print(f"  Leg {li}: {t1} {side} {pips:+.1f}p  → {len(matched)} same-direction events: "
              + ", ".join(f"{pd.Timestamp(t, unit='ns', tz='UTC').strftime('%H:%M:%S')}({src})"
                            for (t, src) in matched))


if __name__ == "__main__":
    main()
