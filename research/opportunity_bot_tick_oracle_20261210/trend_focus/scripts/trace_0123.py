"""Chronological event trace for 2026-01-23.

Lists every M, SEF, CB, LSR event with price, time, condition state.
Groups events by the underlying directional leg they belong to.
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

from common import load_day, PIP, NS
from strategies_event import (
    tf_momentum_event, sef_event_signals,
    cb_event_signals, lsr_event_signals,
)
from exp_F_original_ml import zigzag_legs


def main():
    d = "2026-01-23"
    ts, bid, ask = load_day(d)
    s_ns = int(ts[0]); e_ns = int(ts[-1])

    # Legs (ground-truth opportunities)
    legs = zigzag_legs(bid, ts, s_ns, e_ns, min_pip=20)
    print(f"=== Zig-zag legs ≥20p on {d} ===")
    for li, (lstart_ns, lend_ns, dirn, pips) in enumerate(legs):
        t1 = pd.Timestamp(lstart_ns, unit="ns", tz="UTC").strftime("%H:%M:%S")
        t2 = pd.Timestamp(lend_ns, unit="ns", tz="UTC").strftime("%H:%M:%S")
        side = "LONG" if dirn == +1 else "SHORT"
        i_s = int(np.searchsorted(ts, lstart_ns))
        i_e = int(np.searchsorted(ts, lend_ns))
        print(f"  Leg {li}: {t1} → {t2}  {side}  {pips:+.1f}p  "
              f"(bid {bid[i_s]:.5f} → {bid[i_e]:.5f})")

    # Events
    m_evts = tf_momentum_event(ts, bid, ask, s_ns, e_ns, 30, 60)
    sef_evts = sef_event_signals(bid, ts, retreat_pip=8, watch_min=10)
    cb_evts = cb_event_signals(bid, ts, compress_min=10, compress_rng_pip=8,
                                 break_pip=3, break_gap_min=3)
    lsr_evts = lsr_event_signals(bid, ts, compress_min=30, compress_rng_pip=15,
                                  retreat_pip=4, watch_min=15, touch_tol_pip=0.5)
    print(f"\n=== Event counts ===")
    print(f"  M={len(m_evts)}  SEF={len(sef_evts)}  CB={len(cb_evts)}  LSR={len(lsr_evts)}")

    # Chronological merged event list
    all_events = []
    for (i, sd) in m_evts:
        all_events.append((int(ts[i]), i, "M", sd))
    for (i, sd, *r) in sef_evts:
        all_events.append((int(ts[i]), i, "SEF", sd))
    for (i, sd, *r) in cb_evts:
        all_events.append((int(ts[i]), i, "CB", sd))
    for (i, sd, *r) in lsr_evts:
        all_events.append((int(ts[i]), i, "LSR", sd))
    all_events.sort()

    # Classify each event by the leg it falls inside (if any)
    def leg_of(t_ns):
        for li, (ls, le, _d, _p) in enumerate(legs):
            if ls <= t_ns <= le:
                return li
        return None

    # Print the first 100 events with price context
    print(f"\n=== First 80 events on {d} ===")
    print("  #    time       src  side    bid      ask       leg")
    for k, (t_ns, i, src, sd) in enumerate(all_events[:80]):
        side_s = "LONG " if sd == +1 else "SHORT"
        t_s = pd.Timestamp(t_ns, unit="ns", tz="UTC").strftime("%H:%M:%S")
        leg = leg_of(t_ns)
        print(f"  {k:3d}  {t_s}  {src:4s}  {side_s}  {bid[i]:.5f}  {ask[i]:.5f}  "
              f"leg={leg}")

    # Group events per leg
    print(f"\n=== Events per leg (incl 15-min pre-leg window) ===")
    for li, (ls, le, dirn, pips) in enumerate(legs):
        side = "LONG" if dirn == +1 else "SHORT"
        pre_ns = 15 * 60 * NS
        matched = []
        for (t_ns, i, src, sd) in all_events:
            if ls - pre_ns <= t_ns <= le and sd == dirn:
                matched.append((t_ns, src, sd, bid[i]))
        t1 = pd.Timestamp(ls, unit="ns", tz="UTC").strftime("%H:%M:%S")
        print(f"\n  Leg {li}: {t1} {side} {pips:+.1f}p  → {len(matched)} same-direction events")
        for (t_ns, src, sd, px) in matched[:12]:
            t_s = pd.Timestamp(t_ns, unit="ns", tz="UTC").strftime("%H:%M:%S")
            print(f"    {t_s}  {src:4s}  bid={px:.5f}")
        if len(matched) > 12:
            print(f"    ... and {len(matched)-12} more")

    # Count genuinely distinct opportunities = legs
    # vs event count
    n_legs = len(legs)
    n_events = len(all_events)
    print(f"\n=== Summary ===")
    print(f"  Distinct ≥20p legs on {d}: {n_legs}")
    print(f"  Total events: {n_events}")
    print(f"  Events / leg ratio: {n_events / max(n_legs, 1):.1f}")


if __name__ == "__main__":
    main()
