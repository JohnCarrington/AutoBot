"""Market-level trend filter — single causal regime classifier.

Produces a per-tick regime value in {−1, 0, +1}:
  +1 = BULLISH  (slow pivot_highs[-1] > pivot_highs[-2] AND lows ascending)
  −1 = BEARISH  (pivot_highs[-1] < pivot_highs[-2] AND lows descending)
   0 = RANGING  (neither; or <2 slow pivots formed yet)

Based on SLOW pivots (default `pivot_confirm_pip = 10`) — coarser than SG's
5-pip pivots.  A new pivot can CONFIRM a regime change; the regime
persists until the next pivot flips the structural ordering.  Transitions
between BULLISH / BEARISH go through RANGING if ordering becomes
inconsistent.

Entirely causal: regime at tick i depends only on bids[0..i].

Usage:
  regime_arr = classify_market_regime(ts, bid, pivot_confirm_pip=10)
  regime_arr[i] in {-1, 0, +1}

Gating helper:
  allow(sign, regime): regime must equal sign for a LONG (+1) or SHORT
  (−1) trend-follower entry.
"""
from __future__ import annotations
import numpy as np

PIP = 1e-4


def classify_market_regime(ts: np.ndarray, bid: np.ndarray,
                            pivot_confirm_pip: float = 10.0) -> np.ndarray:
    """Return per-tick regime array.  Length == len(bid)."""
    n = len(ts)
    if n < 2: return np.zeros(n, dtype=np.int8)
    confirm_px = pivot_confirm_pip * PIP
    regime = np.zeros(n, dtype=np.int8)

    rmax = bid[0]; rmax_idx = 0
    rmin = bid[0]; rmin_idx = 0
    seeking = "high"
    piv_h = []   # (idx, price)
    piv_l = []
    cur_regime = 0

    for i in range(1, n):
        b = bid[i]
        pivot_added = False
        if seeking == "high":
            if b > rmax:
                rmax = b; rmax_idx = i
            elif rmax - b >= confirm_px:
                piv_h.append((rmax_idx, rmax))
                rmin = b; rmin_idx = i
                seeking = "low"
                pivot_added = True
        else:
            if b < rmin:
                rmin = b; rmin_idx = i
            elif b - rmin >= confirm_px:
                piv_l.append((rmin_idx, rmin))
                rmax = b; rmax_idx = i
                seeking = "high"
                pivot_added = True

        # On a NEW pivot, reclassify regime
        if pivot_added:
            if len(piv_h) >= 2 and len(piv_l) >= 2:
                hh = piv_h[-1][1] > piv_h[-2][1]
                hl = piv_l[-1][1] > piv_l[-2][1]
                lh = piv_h[-1][1] < piv_h[-2][1]
                ll = piv_l[-1][1] < piv_l[-2][1]
                if hh and hl:
                    cur_regime = +1
                elif lh and ll:
                    cur_regime = -1
                else:
                    cur_regime = 0
            else:
                cur_regime = 0

        regime[i] = cur_regime
    return regime


def gate_for_sign(sign: int, regime_at_fire: int) -> bool:
    """True if a trend-follower entry in `sign` direction is permitted
    under the current regime."""
    if sign == +1: return regime_at_fire == +1
    if sign == -1: return regime_at_fire == -1
    return False


def regime_events(regime: np.ndarray, ts: np.ndarray):
    """Return list of (change_ts, from_regime, to_regime) events."""
    out = []
    prev = regime[0]
    for i in range(1, len(regime)):
        if regime[i] != prev:
            out.append((int(ts[i]), int(prev), int(regime[i])))
            prev = regime[i]
    return out
