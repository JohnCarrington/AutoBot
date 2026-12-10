"""Reverse-engineer intermediate legs on weak trading days.

For each weak day, find zig-zag legs ≥ 20p and characterise what happens in
the N minutes BEFORE each leg starts:
  - range of last 20 min (compression?)
  - distance from running session hi/lo
  - whether M or SEF fired within the leg

Prints a table per day; the goal is to spot the pre-leg signature that neither
M nor SEF triggers on.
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

from common import load_day, uk_window, PIP, NS
from entries_and_exits import tf_momentum
from session_extreme_fakeout import session_extreme_fakeout_signals
from exp_F_original_ml import zigzag_legs

WEAK_DAYS = [
    "2025-07-01",  # M -2.5, SEF +2.9
    "2025-08-15",  # M 0, SEF +5.7
    "2026-01-12",  # M 0, SEF -19.7
    "2026-03-04",  # M -44.3, SEF +31 (blocked)
    "2025-09-29",  # M -8.6, SEF +22.7 (borderline)
]


def minutes(ns): return ns / (60 * NS)


def pre_leg_stats(bid, ts, i_start, lookback_min=20):
    end_ns = int(ts[i_start])
    start_ns = end_ns - lookback_min * 60 * NS
    j = int(np.searchsorted(ts, start_ns, side="left"))
    if j >= i_start: return None
    sub = bid[j:i_start+1]
    hi = float(sub.max()); lo = float(sub.min())
    rng_pip = (hi - lo) / PIP
    # Where in the window was the leg-start price?
    px = float(bid[i_start])
    dist_from_hi = (hi - px) / PIP
    dist_from_lo = (px - lo) / PIP
    return dict(pre_rng=round(rng_pip, 1),
                 pre_hi=hi, pre_lo=lo,
                 dist_hi=round(dist_from_hi, 1),
                 dist_lo=round(dist_from_lo, 1),
                 window_ticks=i_start - j)


def session_pos(bid, ts, i, sess_start_ns):
    """Distance of bid[i] from running session hi and lo."""
    j0 = int(np.searchsorted(ts, sess_start_ns, side="left"))
    if j0 >= i: return None
    sub = bid[j0:i+1]
    hi = float(sub.max()); lo = float(sub.min())
    px = float(bid[i])
    return dict(sess_hi_dist_pip=round((hi - px) / PIP, 1),
                 sess_lo_dist_pip=round((px - lo) / PIP, 1),
                 sess_rng_pip=round((hi - lo) / PIP, 1))


def main():
    for d in WEAK_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20)
        day_start_ns = int(pd.Timestamp(f"{d} 00:00", tz="UTC").value)
        sess_start_ns = day_start_ns + 7 * 3600 * NS
        legs = zigzag_legs(bid, ts, s_ns, e_ns, min_pip=20)
        m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
        m_times = {int(ts[idx]) for (idx, side) in m_sigs}
        sef = session_extreme_fakeout_signals(bid, ts, retreat_pip=8, watch_min=10,
                                                 warmup_min=60, cooldown_s=1800,
                                                 min_room_pip=15)
        sef_times = {int(ts[idx]) for (idx, side, *_rest) in sef}
        print(f"\n===== {d} (legs ≥ 20p) =====")
        print(f"  M fires: {len(m_sigs)}, SEF fires: {len(sef)}, legs: {len(legs)}")
        print(f"  idx |          start time (UTC) | dir |   pips | dur_min | pre_rng20 | dist_sessHi | dist_sessLo | covered-by")
        for li, (start_ns, end_ns, dirn, pips_leg) in enumerate(legs):
            i = int(np.searchsorted(ts, start_ns, side="left"))
            i_end = int(np.searchsorted(ts, end_ns, side="left"))
            pre = pre_leg_stats(bid, ts, i, 20)
            sess = session_pos(bid, ts, i, sess_start_ns)
            # Was this leg covered by any M or SEF signal that fired within +/-5 min of start?
            win_ns = 10 * 60 * NS
            cov = []
            for mt in m_times:
                if abs(mt - start_ns) <= win_ns:
                    cov.append("M")
                    break
            for st in sef_times:
                if abs(st - start_ns) <= win_ns:
                    cov.append("SEF")
                    break
            cov_str = "+".join(cov) if cov else "— (miss)"
            start_dt = pd.Timestamp(start_ns, unit="ns", tz="UTC").strftime("%H:%M:%S")
            dur_min = minutes(end_ns - start_ns)
            print(f"  {li:3d} | {start_dt} | {('LONG' if dirn==1 else 'SHORT'):5s} | "
                  f"{pips_leg:+6.1f} | {dur_min:7.1f} | "
                  f"{pre['pre_rng'] if pre else '—':>9} | "
                  f"{sess['sess_hi_dist_pip'] if sess else '—':>11} | "
                  f"{sess['sess_lo_dist_pip'] if sess else '—':>11} | {cov_str}")


if __name__ == "__main__":
    main()
