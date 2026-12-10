"""Compression-breakout with MULTIPLE allowed time windows per day.

Same detector logic as compression_breakout.py but accepts a list of
(start_h, end_h) UTC windows during which fires are allowed. Everywhere else
the signal is suppressed. Fire-time filtering is by UTC hour-of-day of the
tick's timestamp.

This exists because experiments in eval_three_strategy.py showed CB only
provides positive combined delta when restricted to time windows M and SEF
typically don't crowd (e.g., 14:00-18:00). Running CB in TWO such windows
(pre-London 05-07, late-NY 14-18) requires either two detector instances or
this multi-window variant.
"""
from __future__ import annotations
import numpy as np
from numba import njit

from compression_breakout import _hour_of_day

PIP = 1e-4
NS = 1_000_000_000


@njit(cache=True)
def compression_breakout_multi_signals(
    bid: np.ndarray, ts: np.ndarray,
    compress_min: float,
    compress_rng_pip: float,
    break_pip: float,
    break_gap_min: float,
    cooldown_s: float,
    hours_start_a: int, hours_end_a: int,
    hours_start_b: int, hours_end_b: int,
):
    """Return list of (fire_idx, side, comp_hi, comp_lo) tuples.

    Fires are only emitted when the tick's UTC hour-of-day is in
    [hours_start_a, hours_end_a) OR [hours_start_b, hours_end_b).
    Set hours_start_b = hours_end_b to disable the second window.
    """
    out = []
    n = len(ts)
    if n < 2: return out

    T_ns = int(compress_min * 60 * NS)
    GAP_ns = int(break_gap_min * 60 * NS)
    cd_ns = int(cooldown_s * NS)
    R_px = compress_rng_pip * PIP
    B_px = break_pip * PIP

    last_fire_ns = -10**18

    for i in range(1, n):
        h = _hour_of_day(ts[i])
        in_a = (h >= hours_start_a) and (h < hours_end_a)
        in_b = (h >= hours_start_b) and (h < hours_end_b)
        if not (in_a or in_b): continue
        if ts[i] - last_fire_ns < cd_ns: continue

        end_ns = ts[i] - GAP_ns
        start_ns = end_ns - T_ns
        jr = i - 1
        while jr > 0 and ts[jr] > end_ns:
            jr -= 1
        if ts[jr] > end_ns: continue
        jl = jr
        while jl > 0 and ts[jl - 1] >= start_ns:
            jl -= 1
        if jl >= jr: continue
        if ts[jr] - ts[jl] < int(0.8 * T_ns): continue

        hi = bid[jl]; lo = bid[jl]
        for j in range(jl + 1, jr + 1):
            if bid[j] > hi: hi = bid[j]
            if bid[j] < lo: lo = bid[j]
        rng = hi - lo
        if rng > R_px: continue

        b = bid[i]
        if b - hi >= B_px:
            out.append((int(i), +1, float(hi), float(lo)))
            last_fire_ns = ts[i]
        elif lo - b >= B_px:
            out.append((int(i), -1, float(hi), float(lo)))
            last_fire_ns = ts[i]
    return out
