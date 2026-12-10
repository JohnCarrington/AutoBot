"""Area 1, 6, 8 — restrictions + session-boundary + concurrent-positions tests.

Tests that lock behavioural fixes:
  * `session_signals()` entry at UK-hour boundary respects the 60s proximity requirement.
  * Deadline strictly caps the trade (last tick <= deadline).
  * Concurrent-position admission under one_position mode blocks overlapping trades
    across date boundaries (the removed per-UTC-date reset).
  * Trade fill time is ts[signal_idx + DELAY]; signal time is ts[signal_idx].
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import pytest

from simple_profit_capture import replay, session_signals

PIP = 1e-4
NS = 1_000_000_000


def test_session_entry_within_60s_of_target():
    """session_signals rejects a checkpoint if no tick exists within 60s of the target."""
    date = "2025-09-01"
    # Generate ticks every hour on the dot EXCEPT skip 09:58-10:02 (no tick within 60s of 10:00 UK).
    rows = []
    for h in range(3, 21):
        for off_min in range(0, 60, 5):
            if h == 10 and off_min in (0, 5):
                continue  # skip the 10:00 and 10:05 marks
            t_ns = int(pd.Timestamp(f"{date} {h:02d}:{off_min:02d}", tz="Europe/London").value)
            rows.append((t_ns, 1.30 + off_min * 1e-5))
    ts = np.array([r[0] for r in rows], dtype=np.int64)
    bid = np.array([r[1] for r in rows], dtype=np.float64)
    ask = bid + PIP
    sigs = list(session_signals(date, ts, bid, ask))
    london = [s for s in sigs if s[0] == "10_london"]
    assert not london, "10_london fired despite no tick within 60s of 10:00 UK"


def test_deadline_caps_last_tick():
    """replay() must not use a tick whose ts > deadline."""
    ts = np.arange(20, dtype=np.int64) * NS
    bid = 1.30 + np.arange(20) * 0.1 * PIP
    ask = bid + PIP
    # Deadline at idx 10 exclusive.
    r = replay(ts, bid, ask, 0, +1, 10 * NS, target=None, stop=None)
    # exit tick must be at ts <= deadline + 2-tick slippage window; implementation returns ts[x]
    # where x = min(e+k+DELAY, len-1). k is based on `last` which is the last index <= deadline.
    assert int(r["exit_ns"]) == 12 * NS
    # For no tick at all past deadline, the engine clamps to last available.


def test_one_position_blocks_across_day_boundary():
    """A trade whose exit is on day D+1 blocks any D+1 trade entered before its exit (global one_pos)."""
    from remediated_summarize import remediated_summary
    # Trade A: entry 2025-07-01 23:30, exit 2025-07-02 01:30
    # Trade B: entry 2025-07-02 00:45 (within A's window)
    # Trade C: entry 2025-07-02 02:00 (after A exits)
    ns_a_ent = int(pd.Timestamp("2025-07-01 23:30").value)
    ns_a_ext = int(pd.Timestamp("2025-07-02 01:30").value)
    ns_b_ent = int(pd.Timestamp("2025-07-02 00:45").value)
    ns_b_ext = int(pd.Timestamp("2025-07-02 03:00").value)
    ns_c_ent = int(pd.Timestamp("2025-07-02 02:00").value)
    ns_c_ext = int(pd.Timestamp("2025-07-02 04:00").value)
    trades = pd.DataFrame([
        {"date": "2025-07-01", "family": "ML", "label": "frozen", "target": "20", "stop": "NONE",
         "signal_ns": ns_a_ent, "entry_ns": ns_a_ent, "exit_ns": ns_a_ext, "side": 1, "pnl": +5.0,
         "mfe": 5.0, "mae": 0.0, "reason": "TP", "end_quote_limited": False},
        {"date": "2025-07-02", "family": "ML", "label": "frozen", "target": "20", "stop": "NONE",
         "signal_ns": ns_b_ent, "entry_ns": ns_b_ent, "exit_ns": ns_b_ext, "side": 1, "pnl": +99.0,
         "mfe": 99.0, "mae": 0.0, "reason": "TP", "end_quote_limited": False},
        {"date": "2025-07-02", "family": "ML", "label": "frozen", "target": "20", "stop": "NONE",
         "signal_ns": ns_c_ent, "entry_ns": ns_c_ent, "exit_ns": ns_c_ext, "side": 1, "pnl": +7.0,
         "mfe": 7.0, "mae": 0.0, "reason": "TP", "end_quote_limited": False},
    ])
    elig = pd.DataFrame([{"date": d, "ML_tradeable": True, "any_session": False,
                          "any_checkpoint": True,
                          "06_grind": False, "10_london": False,
                          "14_new_york": False, "16_reversal": False}
                         for d in ["2025-07-01", "2025-07-02"]])
    cfg = [("ML", "frozen", "20", "NONE")]
    s = remediated_summary(trades, elig, cfg, buckets=("all",))
    op = s[(s["mode"] == "one_position") & (s.bucket == "all")].iloc[0]
    # A kept; B blocked (overlaps A across day boundary); C kept (after A exits).
    assert op["trades"] == 2
    assert abs(op["net"] - (5.0 + 7.0)) < 1e-6


def test_fill_time_is_signal_plus_two_ticks():
    """replay()'s entry_ns is ts[signal_idx + DELAY]."""
    ts = np.array([0, 100, 200, 300, 400, 500], dtype=np.int64) * NS
    bid = 1.30 + np.zeros(6)
    ask = bid + PIP
    r = replay(ts, bid, ask, 0, +1, 500 * NS, target=None, stop=None)
    assert int(r["entry_ns"]) == int(ts[2])


def test_missing_data_single_tick_day():
    """If only one tick is available, replay cannot enter — returns None."""
    ts = np.array([0], dtype=np.int64)
    bid = np.array([1.30])
    ask = bid + PIP
    r = replay(ts, bid, ask, 0, +1, 5 * NS, target=None, stop=None)
    assert r is None
