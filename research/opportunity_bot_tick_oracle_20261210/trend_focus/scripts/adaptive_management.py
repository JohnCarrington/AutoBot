"""Adaptive trade management — replaces fixed-trail with price-behaviour
responsive exits while preserving the management philosophy:

  - Cut losers at init_sl (15p).
  - When pnl >= protect_at (20p), move stop to lock +10 net (protect_lock).
  - After protection, keep runners until the directional opportunity ENDS.
    Three exit triggers (any of):
      (a) STALL: no new peak in the trade direction for `stall_min` minutes
      (b) STRUCTURE BREAK: current bid forms a lower-high (for longs) or
          higher-low (for shorts) relative to last swing extreme within the
          live trade
      (c) HARD TRAIL: drawdown from peak exceeds `max_trail_pip` (safety
          net against gaps)

Also returns an exit_tag classifying how the exit happened, so the
common-engine wrapper can gate re-entries in the same direction after
EXHAUSTION exits ((a) or (b)).
"""
from __future__ import annotations
import numpy as np
from numba import njit
from dataclasses import dataclass

PIP = 1e-4
NS = 1_000_000_000
SLIP = 0.3


@dataclass
class AdaptiveTrade:
    opened_by: str
    side: str
    entry_ns: int
    entry_px: float
    exit_ns: int
    exit_px: float
    pips: float
    reason: str      # 'initial_stop' | 'protect_hit' | 'stall' | 'structure' | 'hard_trail' | 'deadline'
    peak_pips: float
    peak_ns: int


def manage_trade_adaptive(ts, bid, ask, entry_idx: int, side: int, deadline_ns: int,
                            init_sl: float = 15.0,
                            protect_at: float = 20.0,
                            protect_lock: float = 10.0,
                            stall_min: float = 15.0,
                            max_trail_pip: float = 40.0,
                            structure_lookback_min: float = 5.0,
                            structure_min_retreat_pip: float = 4.0,
                            broker_min_stop: float = 4.0,
                            delay: int = 2) -> AdaptiveTrade | None:
    """Return an AdaptiveTrade or None if entry impossible."""
    if entry_idx + delay >= len(ts): return None
    e = entry_idx + delay
    if ts[e] >= deadline_ns: return None

    entry_px = float(ask[e] if side == +1 else bid[e])
    peak_px = float(bid[e])
    peak_ns = int(ts[e])
    last_new_peak_ns = peak_ns
    stop_px = (entry_px - init_sl * PIP) if side == +1 else (entry_px + init_sl * PIP)
    protected = False
    stall_ns = int(stall_min * 60 * NS)
    lookback_ns = int(structure_lookback_min * 60 * NS)
    min_retreat = structure_min_retreat_pip * PIP

    for i in range(e + 1, len(ts)):
        if ts[i] >= deadline_ns:
            exit_idx = i - 1
            exit_px = float(bid[exit_idx] if side == +1 else ask[exit_idx])
            pnl = ((exit_px - entry_px) if side == +1 else (entry_px - exit_px)) / PIP - SLIP
            return AdaptiveTrade(opened_by="", side="LONG" if side == +1 else "SHORT",
                                   entry_ns=int(ts[e]), entry_px=entry_px,
                                   exit_ns=int(ts[exit_idx]), exit_px=exit_px,
                                   pips=round(pnl, 2), reason="deadline",
                                   peak_pips=round(
                                       ((peak_px - entry_px) if side == +1
                                        else (entry_px - peak_px)) / PIP, 2),
                                   peak_ns=peak_ns)

        b = bid[i]
        # Update peak
        new_peak = False
        if side == +1 and b > peak_px:
            peak_px = float(b); peak_ns = int(ts[i]); last_new_peak_ns = peak_ns
            new_peak = True
        elif side == -1 and b < peak_px:
            peak_px = float(b); peak_ns = int(ts[i]); last_new_peak_ns = peak_ns
            new_peak = True

        # PnL
        if side == +1:
            pnl = (bid[i] - entry_px) / PIP
        else:
            pnl = (entry_px - ask[i]) / PIP

        # Activate protection
        if not protected and pnl >= protect_at:
            if pnl - protect_lock >= broker_min_stop:
                protected = True
                stop_px = (entry_px + protect_lock * PIP) if side == +1 \
                          else (entry_px - protect_lock * PIP)

        # Exit evaluation
        exit_reason = None; exit_px_raw = None

        if not protected:
            # Initial stop only
            if (side == +1 and bid[i] <= stop_px) or (side == -1 and ask[i] >= stop_px):
                exit_reason = "initial_stop"
                exit_px_raw = float(bid[i] if side == +1 else ask[i])
        else:
            # Protect stop first
            if side == +1 and bid[i] <= stop_px:
                exit_reason = "protect_hit"; exit_px_raw = float(bid[i])
            elif side == -1 and ask[i] >= stop_px:
                exit_reason = "protect_hit"; exit_px_raw = float(ask[i])

            # Adaptive runner checks (only active once protected)
            if exit_reason is None:
                # (a) STALL: no new peak in last stall_min minutes
                if int(ts[i]) - last_new_peak_ns >= stall_ns:
                    exit_reason = "stall"
                    exit_px_raw = float(bid[i] if side == +1 else ask[i])

                # (c) HARD TRAIL
                if exit_reason is None:
                    if side == +1:
                        dd = (peak_px - bid[i]) / PIP
                        if dd >= max_trail_pip:
                            exit_reason = "hard_trail"
                            exit_px_raw = float(bid[i])
                    else:
                        surge = (ask[i] - peak_px) / PIP
                        if surge >= max_trail_pip:
                            exit_reason = "hard_trail"
                            exit_px_raw = float(ask[i])

                # (b) STRUCTURE BREAK: price has retreated from peak by >= min_retreat
                # AND then formed a lower intermediate high (for longs)
                # Implementation: in the structure_lookback_min window ending at i,
                # find the local max M (for longs); if peak_px - M >= min_retreat AND
                # bid[i] has dropped BELOW M - min_retreat, that's a lower-high break.
                if exit_reason is None:
                    cutoff = int(ts[i]) - lookback_ns
                    k = i - 1
                    while k > 0 and ts[k] > cutoff:
                        k -= 1
                    if k + 1 < i:
                        if side == +1:
                            interim_max = float(bid[k:i].max())
                            # Distance peak to interim high, in pips
                            if (peak_px - interim_max) / PIP >= structure_min_retreat_pip and \
                               (interim_max - bid[i]) / PIP >= structure_min_retreat_pip:
                                exit_reason = "structure"
                                exit_px_raw = float(bid[i])
                        else:
                            interim_min = float(bid[k:i].min())
                            if (interim_min - peak_px) / PIP >= structure_min_retreat_pip and \
                               (bid[i] - interim_min) / PIP >= structure_min_retreat_pip:
                                exit_reason = "structure"
                                exit_px_raw = float(bid[i])

        if exit_reason is not None:
            x_idx = min(i + delay, len(ts) - 1)
            exit_px = float(bid[x_idx] if side == +1 else ask[x_idx])
            pnl = ((exit_px - entry_px) if side == +1 else (entry_px - exit_px)) / PIP - SLIP
            return AdaptiveTrade(opened_by="", side="LONG" if side == +1 else "SHORT",
                                   entry_ns=int(ts[e]), entry_px=entry_px,
                                   exit_ns=int(ts[x_idx]), exit_px=exit_px,
                                   pips=round(pnl, 2), reason=exit_reason,
                                   peak_pips=round(
                                       ((peak_px - entry_px) if side == +1
                                        else (entry_px - peak_px)) / PIP, 2),
                                   peak_ns=peak_ns)
    # Ran off end
    last = len(ts) - 1
    exit_px = float(bid[last] if side == +1 else ask[last])
    pnl = ((exit_px - entry_px) if side == +1 else (entry_px - exit_px)) / PIP - SLIP
    return AdaptiveTrade(opened_by="", side="LONG" if side == +1 else "SHORT",
                          entry_ns=int(ts[e]), entry_px=entry_px,
                          exit_ns=int(ts[last]), exit_px=exit_px,
                          pips=round(pnl, 2), reason="end-of-ticks",
                          peak_pips=round(
                              ((peak_px - entry_px) if side == +1
                               else (entry_px - peak_px)) / PIP, 2),
                          peak_ns=peak_ns)
