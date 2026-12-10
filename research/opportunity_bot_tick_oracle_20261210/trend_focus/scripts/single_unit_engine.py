"""Single-unit-exposure engine for the trend lifecycle.

One position at a time across the entire system. Each strategy plays a specific
role; same-direction signals while a position is already open REINFORCE (extend
trend validity) rather than open an additional trade.

Lifecycle roles:
  E (emergence)    enter as early as possible when no position is open
  M (development)  enter if no position is open (backstop for a missed E)
  A (acceleration) enter if no position is open and strong (60p) momentum
  C (continuation) re-enter in the SAME direction after a prior exit
                    while the trend state is still valid
  X (exhaustion)   exit the open position when the trend is exhausted

Trend validity state (no separate analyser; emerges from the strategies):
  - Set to {direction, valid_until_ns} whenever a trend-direction trade is open.
  - When the trade exits (trail / exhaustion / stop), valid_until_ns remains for
    `trend_persist_min` minutes after the exit. During this window, a C fire in
    the same direction can re-enter.
  - A same-direction signal from E/M/A while a trade is OPEN extends
    valid_until_ns (that is the "reinforcement" — it does not open a new trade).

Protective-stop management on every trend trade:
  - Initial SL: `init_sl` pips (cut losers).
  - Move stop to entry + 10 pips once pnl >= `protect_at`. Stop never moves back.
  - Exhaustion exit: `exhaust_bars` minutes of no new extreme in the trade's
    direction forces an exit.
  - Trailing stop: `trail_pip` (used as a backstop; typically wider than protect).

Range trades (separate engine):
  - V, R, S signals, but only fired when no trend position is open AND the trend
    state is NOT valid (within trend_persist_min of a prior trend exit).
  - Range trades use fixed TP=10 pips and fixed SL=`range_sl`.
  - Opposite-direction range trades are allowed only when no trend state exists.

Reports:
  - Trade log with entry/exit, pnl, which strategy opened it, reinforcements observed.
  - Daily net, aggregate MTM drawdown.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from dataclasses import dataclass, field
from typing import Callable, Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "experiments_v2" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))

from common import load_day, uk_window, PIP, NS, SLIP
from entries_and_exits import tf_momentum
from iter_i_reversal import session_extreme_rejection
from iter_k_session_direction import session_v2
from experiment2_lifecycle import emergence_signals, continuation_signals


# ------------------------- single-unit engine ------------------------- #

@dataclass
class OpenTrade:
    side: int               # +1 long / -1 short
    entry_idx: int
    entry_ns: int
    entry_px: float
    stop_px: float          # current protective stop price
    peak_px: float          # running peak (long) or trough (short)
    peak_ns: int            # time of last new-extreme
    protected: bool = False
    opened_by: str = ""
    reinforcements: list = field(default_factory=list)   # (ns, strategy) tuples


@dataclass
class Trade:
    opened_by: str
    reinforcements: list
    side: str
    entry_ns: int
    entry_px: float
    exit_ns: int
    exit_px: float
    pips: float
    reason: str
    reinforce_count: int = 0


def run_single_unit_trend(
    ts, bid, ask, s_ns, e_ns,
    e_signals: list[tuple[int, int]],
    m_signals: list[tuple[int, int]],
    a_signals: list[tuple[int, int]],
    init_sl: float = 15,
    protect_at: float = 25,
    protect_lock: float = 10,
    trail_pip: float = 30,
    exhaust_bars: int = 15,            # minutes of no new extreme → exit
    trend_persist_min: int = 20,       # trend valid for this many minutes after an exit
    broker_min_stop: float = 4,        # IG GBP/USD = 4 points
    delay: int = 2,
    slip: float = SLIP,
) -> tuple[list[Trade], dict]:
    """Run the full trend lifecycle in single-unit mode. Returns (trades, trend_state_log).

    `trend_state_log` contains per-ns entries with the active trend direction
    (for use by range trades to know when no trend is active).
    """
    # Pre-build signal lookup maps keyed by tick index
    e_map = {i: (strat, side) for strat, (i, side) in [("E", s) for s in e_signals]}
    m_map = {i: ("M", side) for (i, side) in m_signals}
    a_map = {i: ("A", side) for (i, side) in a_signals}

    trades: list[Trade] = []
    open_trade: Optional[OpenTrade] = None
    trend_direction: int = 0
    trend_valid_until: int = 0
    exhaust_ns = exhaust_bars * 60 * NS
    persist_ns = trend_persist_min * 60 * NS

    # Build a time-indexed state log for range-engine consumption
    state_log = []   # list of (ns, trend_direction_active)

    for i in range(len(ts)):
        if ts[i] < s_ns: continue
        if ts[i] > e_ns:
            # Window expired — close any open trade at current price
            if open_trade is not None:
                side = open_trade.side
                exit_px = float(bid[i-1] if side == +1 else ask[i-1])
                pips = ((exit_px - open_trade.entry_px) / PIP if side == +1
                        else (open_trade.entry_px - exit_px) / PIP) - slip
                trades.append(Trade(
                    opened_by=open_trade.opened_by,
                    reinforcements=list(open_trade.reinforcements),
                    side="LONG" if side == +1 else "SHORT",
                    entry_ns=open_trade.entry_ns, entry_px=open_trade.entry_px,
                    exit_ns=int(ts[i-1]), exit_px=exit_px,
                    pips=round(pips, 2), reason="window-end",
                    reinforce_count=len(open_trade.reinforcements)))
                open_trade = None
            break

        # (a) Manage the open trade if any
        if open_trade is not None:
            side = open_trade.side
            # update peak/trough
            if side == +1:
                if bid[i] > open_trade.peak_px:
                    open_trade.peak_px = float(bid[i]); open_trade.peak_ns = int(ts[i])
            else:
                if bid[i] < open_trade.peak_px:
                    open_trade.peak_px = float(bid[i]); open_trade.peak_ns = int(ts[i])
            # current pnl in pips
            if side == +1:
                pnl = (bid[i] - open_trade.entry_px) / PIP
            else:
                pnl = (open_trade.entry_px - ask[i]) / PIP
            # Check protect activation
            if not open_trade.protected and pnl >= protect_at:
                # Broker min stop: current pnl - protect_lock must be >= broker_min_stop
                if pnl - protect_lock >= broker_min_stop:
                    open_trade.protected = True
                    # Stop level: entry + protect_lock (long) or entry - protect_lock (short)
                    if side == +1:
                        open_trade.stop_px = open_trade.entry_px + protect_lock * PIP
                    else:
                        open_trade.stop_px = open_trade.entry_px - protect_lock * PIP
            # Check initial SL (only before protect activated)
            exit_reason = None
            exit_px = None
            if not open_trade.protected:
                if pnl <= -init_sl:
                    exit_reason = "initial_stop"
                    exit_px = float(bid[i] if side == +1 else ask[i])
            else:
                # Protect stop check
                if side == +1 and bid[i] <= open_trade.stop_px:
                    exit_reason = "protect_hit"; exit_px = float(bid[i])
                elif side == -1 and ask[i] >= open_trade.stop_px:
                    exit_reason = "protect_hit"; exit_px = float(ask[i])
            if exit_reason is None:
                # Trailing stop
                if side == +1:
                    dd = (open_trade.peak_px - bid[i]) / PIP
                    if dd >= trail_pip:
                        exit_reason = "trail_hit"; exit_px = float(bid[i])
                else:
                    surge = (ask[i] - open_trade.peak_px) / PIP
                    if surge >= trail_pip:
                        exit_reason = "trail_hit"; exit_px = float(ask[i])
            if exit_reason is None:
                # Exhaustion: no new extreme in exhaust_bars minutes
                if ts[i] - open_trade.peak_ns >= exhaust_ns:
                    # exit only if currently in profit (don't take early exhaustion losses)
                    if pnl > 0:
                        exit_reason = "exhaustion"
                        exit_px = float(bid[i] if side == +1 else ask[i])
            if exit_reason is not None:
                # Apply DELAY=2 at exit for execution parity
                x_idx = min(i + delay, len(ts) - 1)
                exit_px_final = float(bid[x_idx] if side == +1 else ask[x_idx])
                pips = ((exit_px_final - open_trade.entry_px) / PIP if side == +1
                        else (open_trade.entry_px - exit_px_final) / PIP) - slip
                trades.append(Trade(
                    opened_by=open_trade.opened_by,
                    reinforcements=list(open_trade.reinforcements),
                    side="LONG" if side == +1 else "SHORT",
                    entry_ns=open_trade.entry_ns, entry_px=open_trade.entry_px,
                    exit_ns=int(ts[x_idx]), exit_px=exit_px_final,
                    pips=round(pips, 2), reason=exit_reason,
                    reinforce_count=len(open_trade.reinforcements)))
                # Trend state: remains valid for persist_ns after the exit
                trend_direction = side
                trend_valid_until = int(ts[x_idx]) + persist_ns
                open_trade = None
                continue

        # (b) Entry logic - only when no open trade
        if open_trade is None:
            # Check E / M / A in priority order (E first because it's earliest)
            entry = None
            for src_map, key in ((e_map, "E"), (m_map, "M"), (a_map, "A")):
                if i in src_map:
                    _, side = src_map[i]
                    entry = (side, key); break
            if entry is not None:
                side, by = entry
                # Open the trade (apply DELAY=2 at entry)
                e_idx = min(i + delay, len(ts) - 1)
                entry_px = float(ask[e_idx] if side == +1 else bid[e_idx])
                open_trade = OpenTrade(
                    side=side, entry_idx=e_idx, entry_ns=int(ts[e_idx]),
                    entry_px=entry_px,
                    stop_px=(entry_px - init_sl * PIP) if side == +1
                            else (entry_px + init_sl * PIP),
                    peak_px=float(bid[e_idx]),
                    peak_ns=int(ts[e_idx]),
                    opened_by=by,
                )
                trend_direction = side
                trend_valid_until = int(ts[e_idx]) + exhaust_ns   # trend valid during the trade
        else:
            # Reinforcement: a same-direction E/M/A signal extends trend validity
            for src_map, key in ((e_map, "E"), (m_map, "M"), (a_map, "A")):
                if i in src_map:
                    _, side = src_map[i]
                    if side == open_trade.side:
                        open_trade.reinforcements.append((int(ts[i]), key))
                        # Reinforcement: reset peak_ns so exhaustion timer restarts
                        open_trade.peak_ns = int(ts[i])
                    break

        # (c) Record state
        state_log.append((int(ts[i]), trend_direction if open_trade is not None else 0,
                           trend_valid_until, open_trade is not None))

    # Build a lookup function for range engine
    import bisect
    log_ns = [x[0] for x in state_log]
    log_state = state_log
    def trend_state_at(ns):
        """Return (trend_dir, trend_valid, has_open_position) at ns."""
        idx = bisect.bisect_right(log_ns, ns) - 1
        if idx < 0: return (0, 0, False)
        _, d, vu, op = log_state[idx]
        active = (vu > 0 and ns <= vu)
        return (d if active else 0, vu, op)

    return trades, {"state_at": trend_state_at, "log": state_log}


def continuation_entry_signals(ts, bid, ask, trend_trades: list[Trade],
                                s_ns, e_ns,
                                retrace_min=20, pulse_pip=3,
                                trend_persist_min=20):
    """After each trend trade exit, scan for a same-direction continuation while
    the trend state is still valid. Returns (idx, side) list suitable for engine."""
    out = []
    taken_long = False; taken_short = False
    persist_ns = trend_persist_min * 60 * NS
    for tr in trend_trades:
        side = +1 if tr.side == "LONG" else -1
        if side == +1 and taken_long: continue
        if side == -1 and taken_short: continue
        exit_idx = int(np.searchsorted(ts, tr.exit_ns, side="left"))
        if exit_idx >= len(ts) - 10: continue
        exit_px = tr.exit_px
        retrace_target = (exit_px - retrace_min * PIP) if side == +1 \
                          else (exit_px + retrace_min * PIP)
        retrace_hit_idx = None
        for k in range(exit_idx + 1, len(ts)):
            if ts[k] > tr.exit_ns + persist_ns: break
            if ts[k] > e_ns: break
            if side == +1 and bid[k] <= retrace_target:
                retrace_hit_idx = k; break
            if side == -1 and bid[k] >= retrace_target:
                retrace_hit_idx = k; break
        if retrace_hit_idx is None: continue
        target = (exit_px + pulse_pip * PIP) if side == +1 else (exit_px - pulse_pip * PIP)
        for k in range(retrace_hit_idx + 1, len(ts)):
            if ts[k] > tr.exit_ns + persist_ns: break
            if ts[k] > e_ns: break
            if side == +1 and bid[k] >= target:
                out.append((k, +1)); taken_long = True; break
            if side == -1 and bid[k] <= target:
                out.append((k, -1)); taken_short = True; break
    return out


def run_single_unit_combined(ts, bid, ask, s_ns, e_ns, e_sigs, m_sigs, a_sigs,
                              trend_persist_min=20, **kwargs):
    """Two-pass single-unit trend run: first pass to produce trend trades; second
    pass that also admits continuation signals derived from first-pass exits.
    The second pass is the authoritative output."""
    kwargs.setdefault("trend_persist_min", trend_persist_min)
    trades1, _ = run_single_unit_trend(ts, bid, ask, s_ns, e_ns,
                                         e_sigs, m_sigs, a_sigs, **kwargs)
    c_sigs = continuation_entry_signals(ts, bid, ask, trades1, s_ns, e_ns,
                                          retrace_min=20, pulse_pip=3,
                                          trend_persist_min=trend_persist_min)
    # Merge C entries into M-slot (treat C as additional entry signals)
    merged_m = sorted(set(m_sigs) | set(c_sigs))
    trades2, state = run_single_unit_trend(ts, bid, ask, s_ns, e_ns,
                                             e_sigs, merged_m, a_sigs, **kwargs)
    # Mark continuation trades
    c_entry_ns = {int(ts[i]) for (i, _) in c_sigs}
    for t in trades2:
        if t.opened_by == "M" and int(ts[np.searchsorted(ts, t.entry_ns, side="left") - 2]) in c_entry_ns:
            t.opened_by = "C"
    return trades2, state


def range_trades_single_unit(ts, bid, ask, s_ns, e_ns,
                              v_sigs, r_sigs, s_sigs,
                              trend_state: dict,
                              tp: float = 10, sl: float = 15,
                              delay: int = 2, slip: float = SLIP) -> list[Trade]:
    """Range engine: V, R, S signals combined. Single-unit. Only fires when
    `trend_state.state_at(ns)` returns trend_dir == 0 (no active trend).
    Fixed TP and SL.
    """
    all_sigs = [(i, side, "V") for (i, side) in v_sigs] \
             + [(i, side, "R") for (i, side) in r_sigs] \
             + [(i, side, "S") for (i, side) in s_sigs]
    all_sigs.sort(key=lambda x: x[0])
    trades: list[Trade] = []
    open_trade = None
    state_at = trend_state["state_at"]
    for (i, side, strat) in all_sigs:
        if ts[i] < s_ns or ts[i] > e_ns: continue
        # Reject if trend active in opposite or same direction
        trend_dir, _, has_pos = state_at(int(ts[i]))
        if trend_dir != 0: continue
        if has_pos: continue
        if open_trade is not None: continue
        # Open range trade
        e_idx = min(i + delay, len(ts) - 1)
        entry_px = float(ask[e_idx] if side == +1 else bid[e_idx])
        peak_px = float(bid[e_idx])
        # Walk forward for TP or SL
        exit_px = None; exit_idx = None; reason = None
        for k in range(e_idx + 1, len(ts)):
            if ts[k] > e_ns: break
            # Current pnl
            if side == +1:
                pnl = (bid[k] - entry_px) / PIP
            else:
                pnl = (entry_px - ask[k]) / PIP
            if pnl >= tp:
                reason = "tp"; exit_idx = k
                exit_px = float(bid[k] if side == +1 else ask[k]); break
            if pnl <= -sl:
                reason = "sl"; exit_idx = k
                exit_px = float(bid[k] if side == +1 else ask[k]); break
        if exit_idx is None:
            # window end
            exit_idx = min(np.searchsorted(ts, e_ns, side="left"), len(ts) - 1)
            exit_px = float(bid[exit_idx] if side == +1 else ask[exit_idx])
            reason = "window-end"
        # apply DELAY at exit
        x_idx = min(exit_idx + delay, len(ts) - 1)
        exit_px_final = float(bid[x_idx] if side == +1 else ask[x_idx])
        pips = ((exit_px_final - entry_px) / PIP if side == +1
                else (entry_px - exit_px_final) / PIP) - slip
        trades.append(Trade(
            opened_by=strat, reinforcements=[],
            side="LONG" if side == +1 else "SHORT",
            entry_ns=int(ts[e_idx]), entry_px=entry_px,
            exit_ns=int(ts[x_idx]), exit_px=exit_px_final,
            pips=round(pips, 2), reason=reason))
    return trades


def combined_single_unit(ts, bid, ask, s_ns, e_ns,
                          e_sigs, m_sigs, a_sigs, v_sigs, r_sigs, s_sigs,
                          range_tp: float = 10, range_sl: float = 15,
                          **trend_kwargs):
    """Trend + range combined, single-unit across the WHOLE system.
    Range trades are only admitted during no-trend state."""
    trend_trades, state = run_single_unit_combined(ts, bid, ask, s_ns, e_ns,
                                                     e_sigs, m_sigs, a_sigs,
                                                     **trend_kwargs)
    # For the range engine we must emit signals that don't overlap open trend trades.
    # The state_at() already excludes when has_pos=True.
    range_tr = range_trades_single_unit(ts, bid, ask, s_ns, e_ns,
                                          v_sigs, r_sigs, s_sigs, state,
                                          tp=range_tp, sl=range_sl)
    # Guarantee single-unit across the whole system by refusing overlap:
    # sort combined trades; drop any range trade that starts while a trend is open.
    all_tr = sorted(trend_trades + range_tr, key=lambda t: t.entry_ns)
    final = []
    busy_until = -1
    for t in all_tr:
        if t.entry_ns < busy_until: continue
        final.append(t); busy_until = int(t.exit_ns)
    return final, trend_trades, range_tr
