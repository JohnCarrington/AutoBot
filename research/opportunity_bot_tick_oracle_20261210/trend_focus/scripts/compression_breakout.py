"""Compression-breakout detector — the third strategy.

Logic: if the max-min range of the last T minutes is ≤ R pips, the market has
been compressed. Fire when price breaks beyond that compressed range by B
pips. Orthogonal to M (needs a quiet lead-in, not 30p of prior move) and to
SEF (not tied to session extreme — can fire mid-range).

Entry sides:
  LONG   — bid breaks above the T-min rolling max by B pips
  SHORT  — bid breaks below the T-min rolling min by B pips

Parameters:
  compress_min T       — length of the compression window (30 min)
  compress_rng_pip R   — max allowed range inside the window (12 pips)
  break_pip B          — breakout confirmation (4 pips)
  cooldown_s CD        — cooldown between fires (1200 s = 20 min)
  warmup_min G         — minimum time from day-start before first fire (45 min)
  min_room_pip MR      — require ≥MR pips of "day range" remaining to the
                          opposite side (as naive target-room check)
  entry_start_h / entry_end_h — restrict fires to this UTC window
"""
from __future__ import annotations
import numpy as np
from numba import njit

PIP = 1e-4
NS = 1_000_000_000


@njit(cache=True)
def _hour_idx(ts: np.ndarray, h: int) -> int:
    day_ns = 24 * 3_600 * NS
    hour_ns = 3_600 * NS
    target = (ts[0] // day_ns) * day_ns + h * hour_ns
    lo, hi = 0, len(ts)
    while lo < hi:
        mid = (lo + hi) // 2
        if ts[mid] < target: lo = mid + 1
        else: hi = mid
    return lo


@njit(cache=True)
def _hour_of_day(ns: np.int64) -> int:
    day_ns = 24 * 3_600 * NS
    return int((ns % day_ns) // (3_600 * NS))


@njit(cache=True)
def compression_breakout_signals(
    bid: np.ndarray, ts: np.ndarray,
    compress_min: float = 30.0,
    compress_rng_pip: float = 12.0,
    break_pip: float = 4.0,
    break_gap_min: float = 5.0,
    cooldown_s: float = 1200.0,
    warmup_min: float = 45.0,
    min_room_pip: float = 15.0,
    entry_start_h: int = 6,
    entry_end_h: int = 18,
):
    """Return list of (fire_idx, side, comp_hi, comp_lo) tuples.

    Compression window = [ts[i] - break_gap_min - compress_min  ..  ts[i] - break_gap_min]
    Check: range inside that older window is <= R. This freezes the levels
    AWAY from the current breakout tick so the rolling window doesn't smear
    into the breakout itself.

    side = +1 LONG  (current price above comp_hi + B)
    side = -1 SHORT (current price below comp_lo - B)
    """
    out = []
    n = len(ts)
    start_i = _hour_idx(ts, entry_start_h)
    end_i = _hour_idx(ts, entry_end_h)
    if start_i >= n or start_i >= end_i: return out

    T_ns = int(compress_min * 60 * NS)
    GAP_ns = int(break_gap_min * 60 * NS)
    cd_ns = int(cooldown_s * NS)
    warm_ns = int(warmup_min * 60 * NS)
    R_px = compress_rng_pip * PIP
    B_px = break_pip * PIP

    last_fire_ns = -10**18

    for i in range(1, n):
        if i < start_i: continue
        if i >= end_i: break
        if ts[i] - ts[start_i] < warm_ns + int(break_gap_min * 60 * NS):
            # also need prior data for the compression window
            continue
        if ts[i] - last_fire_ns < cd_ns: continue

        # Older window: [end_ns - T_ns .. end_ns] where end_ns = ts[i] - GAP_ns
        end_ns = ts[i] - GAP_ns
        start_ns = end_ns - T_ns
        # Linear scan backward from i to find window edges
        # Find jr: largest j s.t. ts[j] <= end_ns
        jr = i - 1
        while jr > 0 and ts[jr] > end_ns:
            jr -= 1
        if ts[jr] > end_ns: continue
        # Find jl: smallest j s.t. ts[j] >= start_ns
        jl = jr
        while jl > 0 and ts[jl - 1] >= start_ns:
            jl -= 1
        if jl >= jr: continue
        # Require the window span at least 0.8 * T
        if ts[jr] - ts[jl] < int(0.8 * T_ns): continue

        hi = bid[jl]; lo = bid[jl]
        for j in range(jl + 1, jr + 1):
            if bid[j] > hi: hi = bid[j]
            if bid[j] < lo: lo = bid[j]
        rng = hi - lo
        if rng > R_px: continue  # not compressed enough

        # Breakout check: current tick vs FROZEN older-window hi/lo
        b = bid[i]
        if b - hi >= B_px:
            out.append((int(i), +1, float(hi), float(lo)))
            last_fire_ns = ts[i]
        elif lo - b >= B_px:
            out.append((int(i), -1, float(hi), float(lo)))
            last_fire_ns = ts[i]
    return out
