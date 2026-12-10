"""Frozen L3 configuration — DO NOT MODIFY.

Source of truth: commit c67e345 of research/backtest-integrity-audit-20261210.
Composition: four independent books running one position at a time:

  M  tf_R30 + ratchet_30_10_20
       entry  : tf_momentum  R_pip=30  K_min=60  lock_min=30
       exit   : ratchet_trail  initial_R=30  tight_R=10  ratchet_at=20

  V  existing ML + trail_R30
       entry  : production ML entry model (post_entry.py:train_entry_model offset_s=30,
                deterministic seed=42) with tau=0.5, cooldown_s=300, location-gate
                at session extreme (within 1p of running cum_lo / cum_hi), 100-tick
                warmup after 07:00 UTC session start.
       exit   : trail_stop  R_pip=30

  R  session-extreme rejection + trail_R30
       entry  : session_extreme_rejection  proximity_pip=1.0  rejection_pip=3.0
                rejection_window_s=60  lock_min=30  cooldown_min=15
       exit   : trail_stop  R_pip=30

  S  session_v2 (K1) + trail_R30
       entry  : session_v2  net_thresh=5.0  pe_min=0.5  prior_h_range_min=10.0
                checkpoints 06/10/14/16 UK with their original analyse/deadline
                windows; grid-tick 60s proximity.
       exit   : trail_stop  R_pip=30

Execution convention (identical to production replay()):
  - DELAY = 2 ticks at both entry and exit
  - SLIP  = 0.3 pip round-trip subtracted at exit
  - BUY uses ask at entry, bid at exit; SELL mirrored
  - Session window: 06:00 - 20:00 UK local, deadline = window_end - 5 min
  - One position per book; no pyramiding

This file imports the EXISTING strategy_research helpers so there is one source
of truth for behaviour. Any divergence between in-sample and OOS numbers would
be purely data-driven.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent  # research/opportunity_bot_tick_oracle_20261210
sys.path.insert(0, str(ROOT / "strategy_research" / "scripts"))
sys.path.insert(0, str(ROOT / "framework_remediation" / "scripts"))
sys.path.insert(0, str(ROOT / "v2"))

from common import load_day, uk_window, PIP, NS, SLIP, Trade, execute  # noqa: E402
from entries_and_exits import (tf_momentum, run_system, trail_stop,  # noqa: E402
                                 ratchet_trail, exit_fn_from_name)
from iter_i_reversal import session_extreme_rejection                  # noqa: E402
from iter_k_session_direction import session_v2                         # noqa: E402

# L3-frozen parameters (do not edit)
M_R = 30
M_K_MIN = 60
M_LOCK_MIN = 30
M_RATCHET_INITIAL = 30
M_RATCHET_TIGHT = 10
M_RATCHET_AT = 20
V_TAU = 0.5
V_COOLDOWN_S = 300
V_EXIT_R = 30
R_PROXIMITY = 1.0
R_REJECTION = 3.0
R_REJ_WINDOW_S = 60
R_COOLDOWN_MIN = 15
R_EXIT_R = 30
S_NET = 5.0
S_PE = 0.5
S_PRIOR_RANGE = 10.0
S_EXIT_R = 30


def _ml_signals_frozen(ts, bid, ask, model):
    """V-book signal generation, frozen."""
    import sys as _sys
    _sys.path.insert(0, str(ROOT / "v2"))
    from event_sequence import extract_features_at
    day_ns = int(24 * 3_600 * 1e9); hour_ns = int(3_600 * 1e9)
    sess_start_ns = (int(ts[0]) // day_ns) * day_ns + 7 * hour_ns
    sess_start = int(np.searchsorted(ts, sess_start_ns, side="left"))
    if sess_start >= len(ts): return []
    cum_lo = np.minimum.accumulate(bid[sess_start:])
    cum_hi = np.maximum.accumulate(bid[sess_start:])
    signals = []
    last_fire_ns = -10**18
    for i in range(sess_start + 100, len(ts) - 1):
        if ts[i] - last_fire_ns < V_COOLDOWN_S * int(1e9): continue
        price = bid[i]
        k = i - sess_start
        at_lo = (price - cum_lo[k]) / PIP <= 1.0
        at_hi = (cum_hi[k] - price) / PIP <= 1.0
        if not (at_lo or at_hi): continue
        feat = extract_features_at(bid, ask, ts, i, 7)
        if np.isnan(feat).any(): continue
        score = float(model.predict(feat.reshape(1, -1))[0])
        if score < V_TAU: continue
        dir_pred = int(feat[30])
        if dir_pred == 0: dir_pred = +1 if at_lo else -1
        signals.append((int(i), dir_pred))
        last_fire_ns = int(ts[i])
    return signals


def run_l3_day(date: str, model) -> dict:
    """Run frozen L3 on a single date. Returns dict of per-book trade lists."""
    ts, bid, ask = load_day(date)
    s_ns, e_ns = uk_window(date, 6, 20); dl = e_ns - 5 * 60 * NS

    m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, M_R, M_K_MIN, M_LOCK_MIN)
    v_sigs = _ml_signals_frozen(ts, bid, ask, model)
    r_sigs = session_extreme_rejection(
        ts, bid, ask, s_ns, e_ns,
        proximity_pip=R_PROXIMITY, rejection_pip=R_REJECTION,
        rejection_window_s=R_REJ_WINDOW_S, cooldown_min=R_COOLDOWN_MIN)
    s_sigs = session_v2(ts, bid, ask, date, S_NET, S_PE, S_PRIOR_RANGE)

    M = run_system(ts, bid, ask, m_sigs,
                    ratchet_trail(M_RATCHET_INITIAL, M_RATCHET_TIGHT, M_RATCHET_AT),
                    dl, "M")
    V = run_system(ts, bid, ask, v_sigs, trail_stop(V_EXIT_R), dl, "V")
    R = run_system(ts, bid, ask, r_sigs, trail_stop(R_EXIT_R), dl, "R")
    S = run_system(ts, bid, ask, s_sigs, trail_stop(S_EXIT_R), dl, "S")
    return dict(ts=ts, bid=bid, ask=ask, s_ns=s_ns, e_ns=e_ns,
                M=M, V=V, R=R, S=S)


def frozen_param_summary() -> dict:
    return {
        "M": dict(entry="tf_momentum", R_pip=M_R, K_min=M_K_MIN, lock_min=M_LOCK_MIN,
                   exit="ratchet", initial=M_RATCHET_INITIAL, tight=M_RATCHET_TIGHT,
                   ratchet_at=M_RATCHET_AT),
        "V": dict(entry="ML_existing", tau=V_TAU, cooldown_s=V_COOLDOWN_S,
                   exit="trail", R=V_EXIT_R),
        "R": dict(entry="session_extreme_rejection", proximity=R_PROXIMITY,
                   rejection=R_REJECTION, window_s=R_REJ_WINDOW_S,
                   cooldown_min=R_COOLDOWN_MIN, exit="trail", R=R_EXIT_R),
        "S": dict(entry="session_v2_K1", net=S_NET, pe=S_PE, prior_range=S_PRIOR_RANGE,
                   exit="trail", R=S_EXIT_R),
        "execution": dict(DELAY=2, SLIP=SLIP, window="06-20 UK", one_position_per_book=True,
                           no_pyramid=True),
    }
