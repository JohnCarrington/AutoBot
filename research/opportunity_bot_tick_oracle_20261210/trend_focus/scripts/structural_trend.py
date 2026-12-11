"""Structural slow-grind detector + management.

ENTRY RECOGNITION:
  Pivot points are confirmed when price retraces by `pivot_confirm_pip` from
  a local extreme.  A pivot high is confirmed when price has dropped
  pivot_confirm_pip from the running max; a pivot low when it has risen
  pivot_confirm_pip from the running min.

  Trend classification uses the last 2 confirmed pivots of each polarity:
    Bullish: pivot_highs[-1] > pivot_highs[-2]  AND  pivot_lows[-1] > pivot_lows[-2]
    Bearish: pivot_highs[-1] < pivot_highs[-2]  AND  pivot_lows[-1] < pivot_lows[-2]

  The LONG signal fires on the FIRST moment both conditions become true for
  bullish (symmetric for SHORT).  Each direction fires at most once per
  trend — re-arms only when the opposite trend is confirmed (i.e., the
  prior direction is structurally broken).

  There is no minimum directional-move requirement.  The structural sequence
  itself qualifies the setup.  Ranging price action produces no HH+HL (highs
  and lows are similar), so no signals fire in ranges.

MANAGEMENT ("structural trail", following operator's exit philosophy):
  - init_sl             = 15 pips    (cut losers)
  - protect_at          = 14 pips    (protect threshold)
  - protect_lock        = 10 pips    (lock +10 net per brief)
  - structural_trail    : once protected, the stop is the MOST RECENT
                           confirmed pivot_low (for LONG) minus a small
                           buffer.  Updates as new pivots form.  Holds
                           through normal pullbacks (price dips toward
                           pivot_low but stays above) and exits on genuine
                           structural failure (price breaks pivot_low by
                           buffer).

Design choices (research values, flagged as not operator-authorised):
  pivot_confirm_pip     = 5 pips
  structural_buffer     = 2 pips
  mgmt pip values match operator's qualitative philosophy; specific numbers
  are research choices.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np

PIP = 1e-4
NS = 1_000_000_000
SLIP = 0.3


@dataclass
class StructuralTrade:
    opened_by: str
    side: str
    entry_ns: int
    entry_px: float
    exit_ns: int
    exit_px: float
    pips: float
    reason: str
    peak_pips: float = 0.0


def structural_trend_signals(ts, bid, ask, s_ns, e_ns,
                               pivot_confirm_pip: float = 5.0,
                               min_progression_pip: float = 0.0):
    """Return list of (sig_idx, side, pivot_opposite_price) tuples.
    pivot_opposite_price = the latest pivot_low for LONG signals (used as
    initial structural stop level), or latest pivot_high for SHORT signals.

    min_progression_pip filters out trivial trend confirmations where
    consecutive pivots in the same polarity are only marginally different
    (noise in a range).  Set to 0 to accept any strict inequality.
    """
    n = len(ts)
    if n < 2: return []
    confirm_px = pivot_confirm_pip * PIP
    progression_px = min_progression_pip * PIP

    # Running extremes being tracked
    rmax = bid[0]; rmax_idx = 0
    rmin = bid[0]; rmin_idx = 0
    seeking = "high"   # state: "high" = currently in up-move, "low" = in down-move
    pivot_highs = []   # list of (idx, price)
    pivot_lows = []

    # Fire state
    last_fired_direction = 0   # +1 if last fired LONG, -1 if last fired SHORT, 0 none
    signals = []

    for i in range(1, n):
        if ts[i] < s_ns or ts[i] > e_ns: continue
        b = bid[i]
        if seeking == "high":
            if b > rmax:
                rmax = b; rmax_idx = i
            elif rmax - b >= confirm_px:
                # Pivot HIGH confirmed
                pivot_highs.append((rmax_idx, rmax))
                # Reset for low-seeking
                rmin = b; rmin_idx = i
                seeking = "low"
                # Check bearish trend: LH + LL with minimum progression
                if len(pivot_highs) >= 2 and len(pivot_lows) >= 2:
                    if (pivot_highs[-2][1] - pivot_highs[-1][1] >= progression_px and
                        pivot_lows[-2][1] - pivot_lows[-1][1] >= progression_px and
                        last_fired_direction != -1):
                        pivot_opposite = pivot_highs[-1][1]
                        signals.append((int(i), -1, float(pivot_opposite)))
                        last_fired_direction = -1
        else:   # seeking "low"
            if b < rmin:
                rmin = b; rmin_idx = i
            elif b - rmin >= confirm_px:
                # Pivot LOW confirmed
                pivot_lows.append((rmin_idx, rmin))
                rmax = b; rmax_idx = i
                seeking = "high"
                # Check bullish trend: HH + HL with minimum progression
                if len(pivot_highs) >= 2 and len(pivot_lows) >= 2:
                    if (pivot_lows[-1][1] - pivot_lows[-2][1] >= progression_px and
                        pivot_highs[-1][1] - pivot_highs[-2][1] >= progression_px and
                        last_fired_direction != +1):
                        pivot_opposite = pivot_lows[-1][1]
                        signals.append((int(i), +1, float(pivot_opposite)))
                        last_fired_direction = +1
    return signals


def manage_structural_trade(ts, bid, ask, entry_idx, side, deadline_ns,
                              pivot_opposite_price,
                              init_sl: float = 15.0,
                              protect_at: float = 14.0,
                              protect_lock: float = 10.0,
                              structural_buffer: float = 2.0,
                              pivot_confirm_pip: float = 5.0,
                              hard_trail_pip: float = 40.0,
                              broker_min_stop: float = 4.0,
                              delay: int = 2):
    """Manage a trade using structural stops.  On each tick after entry:
      - track running peak + pnl
      - activate protection at protect_at (lock +10 net)
      - update structural trail via ongoing pivot detection within the trade
      - exit on stop hit OR structural failure (bid < last_pivot_low - buffer
        for LONG, bid > last_pivot_high + buffer for SHORT)
      - safety net: hard_trail from peak
    """
    if entry_idx + delay >= len(ts): return None
    e = entry_idx + delay
    if ts[e] >= deadline_ns: return None
    entry_px = float(ask[e] if side == +1 else bid[e])
    peak_px = float(bid[e])
    peak_ns = int(ts[e])

    # Initial stop: fixed init_sl (cut losers consistently).  Structural trail
    # activates only AFTER protection, allowing normal pullbacks to play out.
    confirm_px = pivot_confirm_pip * PIP
    buf_px = structural_buffer * PIP
    if side == +1:
        stop_px = entry_px - init_sl * PIP
    else:
        stop_px = entry_px + init_sl * PIP
    protected = False

    # Within-trade pivot tracking
    rmax = bid[e]; rmax_idx = e
    rmin = bid[e]; rmin_idx = e
    seeking = "high" if side == +1 else "low"
    last_pivot_low = pivot_opposite_price if side == +1 else None
    last_pivot_high = pivot_opposite_price if side == -1 else None

    for i in range(e + 1, len(ts)):
        if ts[i] >= deadline_ns:
            exit_idx = i - 1; reason = "deadline"
            exit_px = float(bid[exit_idx] if side == +1 else ask[exit_idx])
            pnl = ((exit_px - entry_px) if side == +1 else (entry_px - exit_px)) / PIP - SLIP
            return StructuralTrade("", "LONG" if side == +1 else "SHORT",
                                     int(ts[e]), entry_px,
                                     int(ts[exit_idx]), exit_px,
                                     round(pnl, 2), reason,
                                     round(((peak_px - entry_px) if side == +1 else
                                             (entry_px - peak_px)) / PIP, 2))

        b = bid[i]
        # Peak tracking
        if (side == +1 and b > peak_px) or (side == -1 and b < peak_px):
            peak_px = float(b); peak_ns = int(ts[i])

        # Ongoing pivot detection (same logic as entry detector)
        if seeking == "high":
            if b > rmax:
                rmax = b; rmax_idx = i
            elif rmax - b >= confirm_px:
                # Pivot high confirmed
                last_pivot_high = rmax
                rmin = b; rmin_idx = i
                seeking = "low"
        else:
            if b < rmin:
                rmin = b; rmin_idx = i
            elif b - rmin >= confirm_px:
                last_pivot_low = rmin
                rmax = b; rmax_idx = i
                seeking = "high"

        # PnL
        if side == +1: pnl = (bid[i] - entry_px) / PIP
        else: pnl = (entry_px - ask[i]) / PIP

        # Activate protection at protect_at
        if not protected and pnl >= protect_at:
            if pnl - protect_lock >= broker_min_stop:
                protected = True
                if side == +1:
                    stop_px = max(stop_px, entry_px + protect_lock * PIP)
                else:
                    stop_px = min(stop_px, entry_px - protect_lock * PIP)

        # Structural trail (once protected): raise stop to last pivot - buffer
        if protected:
            if side == +1 and last_pivot_low is not None:
                struct_level = last_pivot_low - buf_px
                if struct_level > stop_px:
                    stop_px = struct_level
            elif side == -1 and last_pivot_high is not None:
                struct_level = last_pivot_high + buf_px
                if struct_level < stop_px:
                    stop_px = struct_level

        # Exit checks
        exit_reason = None; exit_px_raw = None
        if side == +1 and bid[i] <= stop_px:
            exit_reason = "stop_hit"; exit_px_raw = float(bid[i])
        elif side == -1 and ask[i] >= stop_px:
            exit_reason = "stop_hit"; exit_px_raw = float(ask[i])

        # Hard trail safety net
        if exit_reason is None:
            if side == +1:
                dd = (peak_px - bid[i]) / PIP
                if dd >= hard_trail_pip:
                    exit_reason = "hard_trail"; exit_px_raw = float(bid[i])
            else:
                surge = (ask[i] - peak_px) / PIP
                if surge >= hard_trail_pip:
                    exit_reason = "hard_trail"; exit_px_raw = float(ask[i])

        if exit_reason is not None:
            x_idx = min(i + delay, len(ts) - 1)
            exit_px = float(bid[x_idx] if side == +1 else ask[x_idx])
            pnl = ((exit_px - entry_px) if side == +1 else (entry_px - exit_px)) / PIP - SLIP
            return StructuralTrade("", "LONG" if side == +1 else "SHORT",
                                     int(ts[e]), entry_px,
                                     int(ts[x_idx]), exit_px,
                                     round(pnl, 2), exit_reason,
                                     round(((peak_px - entry_px) if side == +1 else
                                             (entry_px - peak_px)) / PIP, 2))
    # End of data
    last = len(ts) - 1
    exit_px = float(bid[last] if side == +1 else ask[last])
    pnl = ((exit_px - entry_px) if side == +1 else (entry_px - exit_px)) / PIP - SLIP
    return StructuralTrade("", "LONG" if side == +1 else "SHORT",
                             int(ts[e]), entry_px,
                             int(ts[last]), exit_px,
                             round(pnl, 2), "end-of-data",
                             round(((peak_px - entry_px) if side == +1 else
                                     (entry_px - peak_px)) / PIP, 2))
