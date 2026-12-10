"""Shared helpers for the five-day strategy research iterations.

Reuses production conventions:
  - PIP = 1e-4
  - SLIP = 0.3 pip round-trip (subtracted once per trade)
  - DELAY = 2 ticks execution latency (applied at entry and at exit)
  - BUY entry uses ask; BUY exit uses bid; SELL mirrored.

Trading window: 06:00 - 20:00 UK local (matches the five-day analysis).

Hindsight DP uses mid for the ceiling calculation. Causal rules use bid/ask with
the SLIP convention. No new strategy parameters beyond those tested here as
reference variations.
"""
from __future__ import annotations
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent  # research/opportunity_bot_tick_oracle_20261210
RESEARCH_RESULTS = HERE.parent / "results"
sys.path.insert(0, str(ROOT / "v2"))
sys.path.insert(0, str(ROOT / "framework_remediation" / "scripts"))

CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
PIP = 1e-4
NS = 1_000_000_000
SLIP = 0.3
DELAY = 2


DAYS = ["2025-09-02", "2025-07-07", "2025-08-15", "2025-07-01", "2026-01-23"]


def load_day(date: str):
    year = date[:4]
    t = pq.read_table(CACHE_DIR / year / f"{date}.parquet",
                      columns=["ts_utc", "bid", "ask"])
    ts = t["ts_utc"].to_numpy().astype("datetime64[ns]").astype(np.int64)
    bid = t["bid"].to_numpy().astype(np.float64)
    ask = t["ask"].to_numpy().astype(np.float64)
    return ts, bid, ask


def uk_window(date: str, start_h=6, end_h=20) -> tuple[int, int]:
    s = int(pd.Timestamp(f"{date} {start_h:02d}:00", tz="Europe/London").value)
    e = int(pd.Timestamp(f"{date} {end_h:02d}:00",   tz="Europe/London").value)
    return s, e


@dataclass
class Trade:
    system: str
    side: str           # "LONG" or "SHORT"
    entry_ns: int
    entry_px: float
    exit_ns: int
    exit_px: float
    pips: float
    reason: str         # TP / SL / trail / deadline / direction-flip / window-end
    extra: dict = field(default_factory=dict)


def execute(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
            signal_idx: int, side: int,
            deadline_ns: int,
            exit_fn,
            system: str = "generic",
            extra_entry: dict | None = None) -> Trade | None:
    """Enter 2 ticks after signal_idx at ask (LONG) / bid (SHORT); then poll each tick
    inside the deadline, calling exit_fn(i, bid[i], ask[i], ts[i], state) which returns
    either None (keep holding) or ("reason", side_specific_exit_price). Slippage 0.3
    is subtracted once at exit (not per leg)."""
    e = signal_idx + DELAY
    if e >= len(ts) or ts[e] >= deadline_ns:
        return None
    last = min(int(np.searchsorted(ts, deadline_ns, side="left")), len(ts) - 1)
    if last <= e:
        return None
    entry_px = float(ask[e] if side == +1 else bid[e])
    state = dict(side=side, entry_idx=e, entry_px=entry_px,
                 peak=float(bid[e]) if side == +1 else float(bid[e]),
                 trough=float(bid[e]),
                 bars_in_trade=0,
                 running_pnl_pip=0.0)
    for i in range(e + 1, last + 1):
        if ts[i] >= deadline_ns: break
        state["bars_in_trade"] += 1
        state["peak"]   = max(state["peak"],   bid[i])
        state["trough"] = min(state["trough"], bid[i])
        if side == +1:
            state["running_pnl_pip"] = (bid[i] - entry_px) / PIP
        else:
            state["running_pnl_pip"] = (entry_px - ask[i]) / PIP
        out = exit_fn(i, bid[i], ask[i], ts[i], state)
        if out is not None:
            reason, exit_price = out
            exit_idx = min(i + DELAY, len(ts) - 1)
            exit_px = float(bid[exit_idx] if side == +1 else ask[exit_idx])
            pips = (exit_px - entry_px) / PIP if side == +1 else (entry_px - exit_px) / PIP
            pips -= SLIP
            return Trade(system=system, side=("LONG" if side == +1 else "SHORT"),
                         entry_ns=int(ts[e]), entry_px=entry_px,
                         exit_ns=int(ts[exit_idx]), exit_px=exit_px,
                         pips=round(pips, 2), reason=reason, extra=extra_entry or {})
    # Deadline reached; exit at the last tick inside the window.
    last_idx = last
    exit_px = float(bid[last_idx] if side == +1 else ask[last_idx])
    pips = (exit_px - entry_px) / PIP if side == +1 else (entry_px - exit_px) / PIP
    pips -= SLIP
    return Trade(system=system, side=("LONG" if side == +1 else "SHORT"),
                 entry_ns=int(ts[e]), entry_px=entry_px,
                 exit_ns=int(ts[last_idx]), exit_px=exit_px,
                 pips=round(pips, 2), reason="window-end", extra=extra_entry or {})


def trail_stop(R_pip: float):
    """Exit-fn: close when bid retraces R pips from running peak (long) or ask rises
    R pips from running trough (short)."""
    def fn(i, bid_i, ask_i, ts_i, state):
        if state["side"] == +1:
            drawdown = (state["peak"] - bid_i) / PIP
            if drawdown >= R_pip:
                return ("trail", bid_i)
        else:
            surge = (ask_i - state["trough"]) / PIP
            if surge >= R_pip:
                return ("trail", ask_i)
        return None
    return fn


def fixed_tp(target_pip: float):
    def fn(i, bid_i, ask_i, ts_i, state):
        if state["running_pnl_pip"] >= target_pip:
            price = bid_i if state["side"] == +1 else ask_i
            return ("tp", price)
        return None
    return fn


def fixed_tp_or_trail(target_pip: float, R_pip: float):
    """Fixed TP but also trailing stop at R_pip."""
    tp_fn = fixed_tp(target_pip); tr_fn = trail_stop(R_pip)
    def fn(i, bid_i, ask_i, ts_i, state):
        return tp_fn(i, bid_i, ask_i, ts_i, state) or tr_fn(i, bid_i, ask_i, ts_i, state)
    return fn


def ratchet_trail(initial_R: float, tight_R: float, ratchet_at: float):
    """Loose trail (initial_R) until running pnl >= ratchet_at, then switch to tight_R."""
    def fn(i, bid_i, ask_i, ts_i, state):
        R = tight_R if state["running_pnl_pip"] >= ratchet_at else initial_R
        if state["side"] == +1:
            drawdown = (state["peak"] - bid_i) / PIP
            if drawdown >= R: return ("ratchet_trail", bid_i)
        else:
            surge = (ask_i - state["trough"]) / PIP
            if surge >= R: return ("ratchet_trail", ask_i)
        return None
    return fn


def two_stage_tp(first_tp: float, trail_after: float):
    """Half out at first_tp (realised as 0.5*first_tp booked), trail second half at trail_after."""
    state_hit_first = {"hit": False, "booked": 0.0}
    def fn(i, bid_i, ask_i, ts_i, state):
        pnl = state["running_pnl_pip"]
        if not state_hit_first["hit"] and pnl >= first_tp:
            state_hit_first["hit"] = True
            state_hit_first["booked"] = 0.5 * (first_tp - SLIP)
            # keep holding second half; don't exit yet
        if state_hit_first["hit"]:
            if state["side"] == +1:
                drawdown = (state["peak"] - bid_i) / PIP
                if drawdown >= trail_after:
                    final = 0.5 * ((bid_i - state["entry_px"]) / PIP - SLIP)
                    total_minus_slip = state_hit_first["booked"] + final
                    state["pips_override"] = total_minus_slip + SLIP  # execute() will subtract SLIP
                    return ("two_stage", bid_i)
            else:
                surge = (ask_i - state["trough"]) / PIP
                if surge >= trail_after:
                    final = 0.5 * ((state["entry_px"] - ask_i) / PIP - SLIP)
                    total_minus_slip = state_hit_first["booked"] + final
                    state["pips_override"] = total_minus_slip + SLIP
                    return ("two_stage", ask_i)
        return None
    return fn


def time_decay_trail(initial_R: float, tight_R: float, minutes_to_tighten: int):
    """Loose trail for the first `minutes_to_tighten` minutes, then tighten."""
    def fn(i, bid_i, ask_i, ts_i, state):
        mins = state["bars_in_trade"]
        R = initial_R if mins < minutes_to_tighten * 60 else tight_R
        if state["side"] == +1:
            drawdown = (state["peak"] - bid_i) / PIP
            if drawdown >= R: return ("time_trail", bid_i)
        else:
            surge = (ask_i - state["trough"]) / PIP
            if surge >= R: return ("time_trail", ask_i)
        return None
    return fn


def trail_from_breakeven_after(breakeven_at: float, R_pip: float):
    """After pnl >= breakeven_at, trail at R_pip but also never let pnl fall below 0."""
    def fn(i, bid_i, ask_i, ts_i, state):
        pnl = state["running_pnl_pip"]
        if pnl >= breakeven_at:
            if state["side"] == +1:
                drawdown = (state["peak"] - bid_i) / PIP
                if drawdown >= R_pip: return ("be_trail", bid_i)
                if pnl <= 0: return ("be_trail_stop", bid_i)
            else:
                surge = (ask_i - state["trough"]) / PIP
                if surge >= R_pip: return ("be_trail", ask_i)
                if pnl <= 0: return ("be_trail_stop", ask_i)
        return None
    return fn
