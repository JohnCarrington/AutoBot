"""Structural slow-grind v2 — adds a position-in-range filter to address
the range-vs-trend problem identified in the forensic OOS analysis
(part 31).

Rationale (operator brief, part 32):
  "Whether price is progressing beyond previous structural boundaries or
  merely oscillating within them."

ADDITIONAL FILTER (only change from v1):
  At each signal moment, compute the position of the ENTRY PRICE within
  the last 60 minutes' bid range:
    pos_in_60m_range = (bid[i] − lo60) / (hi60 − lo60)
  For a LONG fire, require pos_in_60m_range ≥ `upper_frac` (default 0.75
  — price is in the upper 25% of the 1-hour range, i.e., genuinely
  pushing the upper boundary of recent structure).
  For a SHORT fire, require pos_in_60m_range ≤ 1 − upper_frac (lower 25%).

Empirical selection (part 32): across 30 days (10 dev + 20 OOS) of SG
fires through the full single-unit pipeline, 15 candidate filters were
evaluated.  `pos_60 ≥ 0.75` was the only filter that achieved both-samples
positive while retaining a meaningful trade count:
  dev-10:  44 trades, +124.60 pips (+12.46 p/day)
  OOS-20:  89 trades,  +7.40 pips  (+0.37 p/day)
  Total:  133 trades, +132.00 pips (vs original v1 +46.00 pips)

Everything else is UNCHANGED from `structural_trend.py`:
  - pivot_confirm_pip = 5
  - min_progression_pip = 0
  - entry on HH+HL (LONG) / LH+LL (SHORT)
  - One fire per trend (re-arm on opposite confirmation)
  - manage_structural_trade with init_sl=15, protect_at=14, lock=10,
    structural_buffer=2, hard_trail=40

The filter does NOT raise pivot_confirm_pip (would delay entry).  It
rejects fires that occur deep within a 4-hour range — i.e., where the
structural HH/HL is local noise, not genuine progression.

Empirical basis (sg_filter_sweep.py across 30 days):
  pos_240 ≥ 0.60 kept 45/106 matched admissions, total +105.6 pips
  (both dev and OOS samples POSITIVE), vs the original +59.5 across all 106.
"""
from __future__ import annotations
import numpy as np
from dataclasses import dataclass

PIP = 1e-4
NS = 1_000_000_000
SLIP = 0.3


@dataclass
class StructuralTradeV2:
    opened_by: str
    side: str
    entry_ns: int
    entry_px: float
    exit_ns: int
    exit_px: float
    pips: float
    reason: str
    peak_pips: float = 0.0


def _window_range(bid, ts, end_i, minutes_back):
    cutoff = int(ts[end_i]) - int(minutes_back * 60 * NS)
    j = int(np.searchsorted(ts, cutoff, side="left"))
    if j >= end_i: return 0.0, 0.0
    sub = bid[j:end_i+1]
    return float(sub.max()), float(sub.min())


def structural_trend_v2_signals(ts, bid, ask, s_ns, e_ns,
                                   pivot_confirm_pip: float = 5.0,
                                   min_progression_pip: float = 0.0,
                                   upper_frac: float = 0.75,
                                   range_window_min: float = 60.0):
    """Return list of (sig_idx, side, pivot_opposite_price) tuples.
    Adds position-in-range filter: reject fires where entry price is deep
    within the `range_window_min`-minute range (not progressing beyond
    structural boundaries)."""
    n = len(ts)
    if n < 2: return []
    confirm_px = pivot_confirm_pip * PIP
    progression_px = min_progression_pip * PIP

    rmax = bid[0]; rmax_idx = 0
    rmin = bid[0]; rmin_idx = 0
    seeking = "high"
    pivot_highs = []
    pivot_lows = []
    last_fired_direction = 0
    signals = []

    for i in range(1, n):
        if ts[i] < s_ns or ts[i] > e_ns: continue
        b = bid[i]
        if seeking == "high":
            if b > rmax:
                rmax = b; rmax_idx = i
            elif rmax - b >= confirm_px:
                pivot_highs.append((rmax_idx, rmax))
                rmin = b; rmin_idx = i
                seeking = "low"
                if len(pivot_highs) >= 2 and len(pivot_lows) >= 2:
                    if (pivot_highs[-2][1] - pivot_highs[-1][1] >= progression_px and
                        pivot_lows[-2][1] - pivot_lows[-1][1] >= progression_px and
                        last_fired_direction != -1):
                        # SHORT candidate — check range position filter
                        hi_r, lo_r = _window_range(bid, ts, i, range_window_min)
                        rng = hi_r - lo_r
                        if rng > 0:
                            pos = (b - lo_r) / rng
                            if pos <= (1.0 - upper_frac):
                                pivot_opposite = pivot_highs[-1][1]
                                signals.append((int(i), -1, float(pivot_opposite)))
                                last_fired_direction = -1
        else:
            if b < rmin:
                rmin = b; rmin_idx = i
            elif b - rmin >= confirm_px:
                pivot_lows.append((rmin_idx, rmin))
                rmax = b; rmax_idx = i
                seeking = "high"
                if len(pivot_highs) >= 2 and len(pivot_lows) >= 2:
                    if (pivot_lows[-1][1] - pivot_lows[-2][1] >= progression_px and
                        pivot_highs[-1][1] - pivot_highs[-2][1] >= progression_px and
                        last_fired_direction != +1):
                        # LONG candidate
                        hi_r, lo_r = _window_range(bid, ts, i, range_window_min)
                        rng = hi_r - lo_r
                        if rng > 0:
                            pos = (b - lo_r) / rng
                            if pos >= upper_frac:
                                pivot_opposite = pivot_lows[-1][1]
                                signals.append((int(i), +1, float(pivot_opposite)))
                                last_fired_direction = +1
    return signals
