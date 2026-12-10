"""Entry- and exit-variant library for the five-day sample.

Each entry function produces a list of (signal_idx, side) tuples. Each exit function
is a closure usable by common.execute(). Sections:

  Entries:
    tf_momentum(R, K_min, lock_min)       — baseline trend-follow (R pips in K minutes).
    opening_range_pulse(or_hours, pulse_pip, lock_min)  — OR breakout, max 1/side/day, requires a quick pulse.
    prior_n_high_low(N_min)               — breakout above prior-N-min high or below prior-N-min low.
    rolling_pulse(move_pip, win_min, pe)  — rolling net-move with path-efficiency threshold.
    first_X(X_pip)                        — first X-pip one-way move after the session-open lockout.

  Exits (exit_fn factory):
    tf_trail(R)                           — fixed R-pip trailing stop (baseline).
    fixed_tp(target)                      — exit at +target pips (no stop).
    fixed_tp_or_trail(target, R)          — target OR trail.
    ratchet(R_wide, R_tight, breakeven)   — loose trail until +breakeven, then tight.
    time_decay(R_initial, R_tight, mins)  — loose for `mins` then tight.
    breakeven_after(bp_at, R)             — move-to-breakeven after +bp_at, then trail R.
    two_stage_half(first_tp, trail)       — half off at first_tp, trail second half.

All entries respect the session window (06:00-20:00 UK local) and apply a 30-min
session-open lockout where documented. Entries are enumerated once per day; concurrent
or overlapping positions are refused by execute() (one position at a time).
"""
from __future__ import annotations
import numpy as np
import pandas as pd

from common import (PIP, NS, SLIP, Trade, execute, uk_window,
                      trail_stop, fixed_tp, fixed_tp_or_trail,
                      ratchet_trail, time_decay_trail,
                      trail_from_breakeven_after)


# ----------------------------------- entries ----------------------------------- #

def tf_momentum(ts, bid, ask, s_ns, e_ns, R_pip: float, K_min: int, lock_min: int = 30):
    s_lock = s_ns + lock_min * 60 * NS
    m = (ts >= s_lock) & (ts <= e_ns)
    idx = np.where(m)[0]
    signals = []
    k_ns = K_min * 60 * NS
    last_signal = -10**18
    for i in idx:
        if ts[i] - last_signal < 60 * NS:  # 1-s de-dupe
            continue
        lo_idx = int(np.searchsorted(ts, ts[i] - k_ns, side="left"))
        if lo_idx >= i: continue
        lb = bid[lo_idx:i]
        if (bid[i] - lb.min()) / PIP >= R_pip:
            signals.append((int(i), +1))
            last_signal = int(ts[i])
        elif (lb.max() - bid[i]) / PIP >= R_pip:
            signals.append((int(i), -1))
            last_signal = int(ts[i])
    return signals


def opening_range_pulse(ts, bid, ask, date: str, or_hours=(7, 9),
                        pulse_pip: float = 3.0):
    """OR is bid.min/max during 07:00-09:00 UTC. Break with a pulse >= pulse_pip
    (within 60 seconds since the OR boundary cross) fires once per side per day."""
    s_ns = int(pd.Timestamp(f"{date} {or_hours[0]:02d}:00", tz="UTC").value)
    or_end = int(pd.Timestamp(f"{date} {or_hours[1]:02d}:00", tz="UTC").value)
    end_ns = int(pd.Timestamp(f"{date} 20:00", tz="Europe/London").value)
    m_or = (ts >= s_ns) & (ts <= or_end)
    if not m_or.any(): return []
    or_hi = bid[m_or].max(); or_lo = bid[m_or].min()
    m_tr = (ts > or_end) & (ts <= end_ns)
    idx = np.where(m_tr)[0]
    signals = []
    long_taken = False; short_taken = False
    for i in idx:
        price = bid[i]
        if not long_taken and price > or_hi + pulse_pip * PIP:
            signals.append((int(i), +1)); long_taken = True
        elif not short_taken and price < or_lo - pulse_pip * PIP:
            signals.append((int(i), -1)); short_taken = True
        if long_taken and short_taken: break
    return signals


def prior_n_high_low(ts, bid, ask, s_ns, e_ns, N_min: int = 60, pulse_pip: float = 2.0,
                      lock_min: int = 30):
    """Trigger on a break above prior N-minute high (+pulse) or below prior N-min low (-pulse).
    One signal per direction per occurrence; de-dup within 5 minutes of itself per side."""
    s_lock = s_ns + lock_min * 60 * NS
    m = (ts >= s_lock) & (ts <= e_ns)
    idx = np.where(m)[0]
    signals = []
    win_ns = N_min * 60 * NS
    last_long = -10**18; last_short = -10**18
    cooldown = 5 * 60 * NS
    for i in idx:
        lo_idx = int(np.searchsorted(ts, ts[i] - win_ns, side="left"))
        if lo_idx >= i: continue
        lb = bid[lo_idx:i]
        if bid[i] > lb.max() + pulse_pip * PIP and ts[i] - last_long > cooldown:
            signals.append((int(i), +1)); last_long = int(ts[i])
        elif bid[i] < lb.min() - pulse_pip * PIP and ts[i] - last_short > cooldown:
            signals.append((int(i), -1)); last_short = int(ts[i])
    return signals


def rolling_pulse(ts, bid, ask, s_ns, e_ns, move_pip: float = 10.0,
                   win_min: int = 20, pe_min: float = 0.5, lock_min: int = 30):
    """Rolling W-minute net move >= move_pip AND path-efficiency >= pe_min."""
    s_lock = s_ns + lock_min * 60 * NS
    m = (ts >= s_lock) & (ts <= e_ns)
    idx = np.where(m)[0]
    signals = []
    w_ns = win_min * 60 * NS
    cooldown = 5 * 60 * NS
    last_long = -10**18; last_short = -10**18
    for i in idx:
        lo_idx = int(np.searchsorted(ts, ts[i] - w_ns, side="left"))
        if lo_idx + 10 >= i: continue
        lb = bid[lo_idx:i]
        net = (bid[i] - lb[0]) / PIP
        path = float(np.abs(np.diff(lb)).sum()) / PIP + 1e-9
        pe = abs(net) / path
        if net >= move_pip and pe >= pe_min and ts[i] - last_long > cooldown:
            signals.append((int(i), +1)); last_long = int(ts[i])
        elif net <= -move_pip and pe >= pe_min and ts[i] - last_short > cooldown:
            signals.append((int(i), -1)); last_short = int(ts[i])
    return signals


def first_X_direction(ts, bid, ask, s_ns, e_ns, X_pip: float = 20, lock_min: int = 30):
    """First X-pip one-way move after the session-open lockout triggers a signal; may fire
    again in the opposite direction later (max 1 per direction per day)."""
    s_lock = s_ns + lock_min * 60 * NS
    m = (ts >= s_lock) & (ts <= e_ns)
    idx = np.where(m)[0]
    if len(idx) < 20: return []
    sess_lo = float(bid[idx[0]]); sess_hi = float(bid[idx[0]])
    signals = []
    long_taken = False; short_taken = False
    for i in idx:
        cur = bid[i]
        if cur < sess_lo: sess_lo = cur
        if cur > sess_hi: sess_hi = cur
        if not long_taken and (cur - sess_lo) / PIP >= X_pip:
            signals.append((int(i), +1)); long_taken = True
        elif not short_taken and (sess_hi - cur) / PIP >= X_pip:
            signals.append((int(i), -1)); short_taken = True
        if long_taken and short_taken: break
    return signals


# ---------------------------- execution wrapper (one-pos) ---------------------------- #

def run_system(ts, bid, ask, signals, exit_fn, deadline_ns: int, system_name: str) -> list[Trade]:
    """Execute signals one-at-a-time (next admitted only after prior exits)."""
    trades: list[Trade] = []
    occupied_until = -1
    for (sig_idx, side) in sorted(signals, key=lambda s: s[0]):
        if int(ts[sig_idx]) < occupied_until:
            continue
        tr = execute(ts, bid, ask, sig_idx, side, deadline_ns, exit_fn, system=system_name)
        if tr is None: continue
        trades.append(tr)
        occupied_until = int(tr.exit_ns)
    return trades


def exit_fn_from_name(name: str, R: float = 30):
    if name == "trail_R30":          return trail_stop(30)
    if name == "trail_R20":          return trail_stop(20)
    if name == "trail_R15":          return trail_stop(15)
    if name == "tp30":               return fixed_tp(30)
    if name == "tp30_trail30":       return fixed_tp_or_trail(30, 30)
    if name == "tp50_trail20":       return fixed_tp_or_trail(50, 20)
    if name == "tp50_trail30":       return fixed_tp_or_trail(50, 30)
    if name == "ratchet_30_15_30":   return ratchet_trail(30, 15, 30)
    if name == "ratchet_30_10_20":   return ratchet_trail(30, 10, 20)
    if name == "time_30_15_30min":   return time_decay_trail(30, 15, 30)
    if name == "be_after_15_trail30": return trail_from_breakeven_after(15, 30)
    if name == "be_after_20_trail15": return trail_from_breakeven_after(20, 15)
    raise ValueError(name)
