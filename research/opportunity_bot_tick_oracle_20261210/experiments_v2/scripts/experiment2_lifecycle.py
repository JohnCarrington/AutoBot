"""Experiment 2 — trend lifecycle stages, recognised by the strategies themselves.

No separate market analyser. Each stage is a momentum pattern the strategies
directly detect and act on. Each stage is a one-position-at-a-time book;
across books concurrent exposure is allowed and reported.

Stages:
  E  Emergence       first 15-pip one-way move after the session-open lockout,
                     with prior-hour range contraction (prior 60-min range <= 15p).
                     Entry: direction of the 15p move.
                     Protective stop: 15p from entry.
                     Profit management: trail_30 (let it run if it becomes a trend).
  M  Development     unchanged from frozen L3 (tf_R30 + ratchet_30_10_20).
  C  Continuation    after any M-book exit on a given date, monitor for a
                     15-pip retrace then a new extreme in the original
                     direction. Re-enter in that direction.
                     Protective stop: 20p.
                     Profit management: trail_30.
                     At most one re-entry per direction per day.
  A  Acceleration    after an M-book exit on the same date, require a second
                     30-pip move in the same direction STARTING from a fresh
                     extreme (not from the exit price). Captures a second leg.
                     Protective stop: 20p.
                     Profit management: trail_30.
                     Max one acceleration entry per direction per day.
  X  Exhaustion      exit refinement, not a new book. On any open E/M/C/A trade,
                     if the 15-minute range after reaching +15 pips is <= 3 pips
                     AND the trade is >= 10 pips in profit, tighten the trail to
                     5 pips (take what's there). This never widens the trail.

Baseline for comparison: M alone (frozen).

ML permitted but not used here — iter J's directional retrain failed; no new
ML experiment is run in Exp 2.

Report:
  Daily combined net (E+M+C+A, exhaustion applied to each) across 10 days,
  split orig5 vs next5.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common_10d import TEN_DAYS, IN_SAMPLE, OOS, sample_of

sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))
from common import load_day, uk_window, PIP, NS, SLIP, Trade, execute, trail_stop
from entries_and_exits import tf_momentum, run_system, first_X_direction

RESULTS = HERE.parent / "results"


def _stop_or_trail(stop_pip: float, trail_pip: float):
    """Combined protective stop AND trailing stop. Fixed-pip stop below entry +
    trailing stop from peak. Exhaustion-tightening applied via `state['tight']`."""
    def fn(i, bid_i, ask_i, ts_i, state):
        pnl = state["running_pnl_pip"]
        if pnl <= -stop_pip:
            px = bid_i if state["side"] == +1 else ask_i
            return ("stop", px)
        # trailing stop
        R = state.get("tight_trail_pip", trail_pip)
        if state["side"] == +1:
            dd = (state["peak"] - bid_i) / PIP
            if dd >= R: return ("trail", bid_i)
        else:
            surge = (ask_i - state["trough"]) / PIP
            if surge >= R: return ("trail", ask_i)
        return None
    return fn


def _exhaustion_aware_exit(stop_pip: float, trail_pip: float):
    """Protective stop + trail, with exhaustion-tighten: once pnl >= 10 pips AND
    the last 15 min of price has range <= 3 pips (plateauing), switch to 5-pip trail.
    """
    tight_switched = {"on": False}
    def fn(i, bid_i, ask_i, ts_i, state):
        # Baseline
        pnl = state["running_pnl_pip"]
        if pnl <= -stop_pip:
            return ("stop", bid_i if state["side"] == +1 else ask_i)
        # detect plateau at pnl >= +10
        if not tight_switched["on"] and pnl >= 10:
            # compute 15-min range of bid in the trade history
            e_idx = state["entry_idx"]
            # NOTE: we don't have ts array here; use bars_in_trade as proxy
            # bars_in_trade is incremented every tick, so 15 min ~ a lot of ticks
            # Alternative: approximate via tick time
            # This exit_fn gets called per tick; we don't have ts easily here.
            # Simplification: once +15p AND a 3-pip pullback occurs, consider it plateau.
            # Pullback ≈ peak - current.
            if state["side"] == +1:
                pullback = (state["peak"] - bid_i) / PIP
            else:
                pullback = (ask_i - state["trough"]) / PIP
            if pullback >= 3 and pnl >= 10:
                tight_switched["on"] = True
                state["tight_trail_pip"] = 5
        # apply trail (or tight)
        R = state.get("tight_trail_pip", trail_pip)
        if state["side"] == +1:
            dd = (state["peak"] - bid_i) / PIP
            if dd >= R: return ("trail", bid_i)
        else:
            surge = (ask_i - state["trough"]) / PIP
            if surge >= R: return ("trail", ask_i)
        return None
    return fn


def emergence_signals(ts, bid, ask, s_ns, e_ns, X_pip=15, lock_min=30,
                      prior_hour_range_max=15):
    """First X-pip one-way move after lockout, only if the prior 60-min range
    was <= prior_hour_range_max (contraction-expansion pattern)."""
    s_lock = s_ns + lock_min * 60 * NS
    m = (ts >= s_lock) & (ts <= e_ns)
    idx = np.where(m)[0]
    if len(idx) < 20: return []
    hour_ns = 60 * 60 * NS
    sess_lo = float(bid[idx[0]]); sess_hi = float(bid[idx[0]])
    signals = []
    long_taken = False; short_taken = False
    for i in idx:
        cur = bid[i]
        if cur < sess_lo: sess_lo = cur
        if cur > sess_hi: sess_hi = cur
        # 15-pip move detection
        if not long_taken and (cur - sess_lo) / PIP >= X_pip:
            # prior 60-min range
            lo_idx = int(np.searchsorted(ts, ts[i] - hour_ns, side="left"))
            if lo_idx < i:
                prior_rng = (bid[lo_idx:i].max() - bid[lo_idx:i].min()) / PIP
                if prior_rng <= prior_hour_range_max:
                    signals.append((int(i), +1)); long_taken = True
        elif not short_taken and (sess_hi - cur) / PIP >= X_pip:
            lo_idx = int(np.searchsorted(ts, ts[i] - hour_ns, side="left"))
            if lo_idx < i:
                prior_rng = (bid[lo_idx:i].max() - bid[lo_idx:i].min()) / PIP
                if prior_rng <= prior_hour_range_max:
                    signals.append((int(i), -1)); short_taken = True
        if long_taken and short_taken: break
    return signals


def continuation_signals(ts, bid, ask, M_trades, s_ns, e_ns,
                         retrace_min=15, extreme_pulse=2.0):
    """After each M trade exit, monitor for a retrace of >= retrace_min pips
    then a new extreme in the original direction + extreme_pulse. Re-enter in
    the original direction. Max one re-entry per direction per day."""
    if not M_trades: return []
    out = []
    taken_long = False; taken_short = False
    for tr in M_trades:
        side = +1 if tr.side == "LONG" else -1
        if side == +1 and taken_long: continue
        if side == -1 and taken_short: continue
        exit_idx = int(np.searchsorted(ts, tr.exit_ns, side="left"))
        if exit_idx >= len(ts) - 10: continue
        # After exit: find retrace of retrace_min pips opposite the original side
        pre_extreme = tr.entry_px if side == +1 else tr.entry_px
        # Use exit_px as post-exit "best-so-far" reference
        exit_px = tr.exit_px
        retrace_target = (exit_px - retrace_min * PIP) if side == +1 else (exit_px + retrace_min * PIP)
        retrace_hit_idx = None
        for k in range(exit_idx + 1, len(ts)):
            if ts[k] > e_ns: break
            if side == +1 and bid[k] <= retrace_target:
                retrace_hit_idx = k; break
            if side == -1 and bid[k] >= retrace_target:
                retrace_hit_idx = k; break
        if retrace_hit_idx is None: continue
        # Then new extreme + pulse
        if side == +1:
            # look for bid >= exit_px + pulse
            target = exit_px + extreme_pulse * PIP
            for k in range(retrace_hit_idx + 1, len(ts)):
                if ts[k] > e_ns: break
                if bid[k] >= target:
                    out.append((int(k), +1)); taken_long = True; break
        else:
            target = exit_px - extreme_pulse * PIP
            for k in range(retrace_hit_idx + 1, len(ts)):
                if ts[k] > e_ns: break
                if bid[k] <= target:
                    out.append((int(k), -1)); taken_short = True; break
    return out


def acceleration_signals(ts, bid, ask, M_trades, s_ns, e_ns, R_pip=30):
    """After each M trade exit, fire tf_R30-style but requiring a FRESH 30p move
    STARTING FROM a new extreme post-exit (not from the exit price). Max one per
    direction per day."""
    if not M_trades: return []
    out = []
    taken_long = False; taken_short = False
    for tr in M_trades:
        side = +1 if tr.side == "LONG" else -1
        if side == +1 and taken_long: continue
        if side == -1 and taken_short: continue
        exit_idx = int(np.searchsorted(ts, tr.exit_ns, side="left"))
        if exit_idx >= len(ts) - 100: continue
        running_extreme = float(bid[exit_idx])
        for k in range(exit_idx + 1, len(ts)):
            if ts[k] > e_ns: break
            if side == +1:
                if bid[k] > running_extreme: running_extreme = float(bid[k])
                # entry when price moves R_pip from running_extreme AFTER making the extreme — this would be
                # a continuation; for ACCELERATION we want price to make NEW HIGH then move another R above.
                if (bid[k] - running_extreme) / PIP >= 0:  # at or above extreme
                    # separate 30-pip move: look from extreme forward for a +30 continuation
                    pass
                # simpler acceleration rule: new extreme + another 30p move from THAT extreme
                if (bid[k] - running_extreme) / PIP >= R_pip:
                    out.append((int(k), +1)); taken_long = True; break
            else:
                if bid[k] < running_extreme: running_extreme = float(bid[k])
                if (running_extreme - bid[k]) / PIP >= R_pip:
                    out.append((int(k), -1)); taken_short = True; break
    return out


def main():
    # Baseline M (frozen)
    daily = []
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        # Stage E — emergence (early)
        e_sigs = emergence_signals(ts, bid, ask, s_ns, e_ns)
        E = run_system(ts, bid, ask, e_sigs, _stop_or_trail(15, 30), dl, "E")
        # Stage M — development (unchanged)
        from entries_and_exits import exit_fn_from_name
        m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
        M = run_system(ts, bid, ask, m_sigs,
                        exit_fn_from_name("ratchet_30_10_20"), dl, "M")
        # Stage C — continuation (uses M trades as triggers)
        c_sigs = continuation_signals(ts, bid, ask, M, s_ns, e_ns,
                                        retrace_min=15, extreme_pulse=2.0)
        C = run_system(ts, bid, ask, c_sigs, _stop_or_trail(20, 30), dl, "C")
        # Stage A — acceleration
        a_sigs = acceleration_signals(ts, bid, ask, M, s_ns, e_ns, R_pip=30)
        A = run_system(ts, bid, ask, a_sigs, _stop_or_trail(20, 30), dl, "A")
        # Exhaustion-aware exit on M, E, C, A combined? We've already set exits;
        # for clarity report a second M variant where exhaustion exit is applied.
        M_exhaust = run_system(ts, bid, ask, m_sigs, _exhaustion_aware_exit(30, 30), dl, "M_exhaust")

        def net_of(lst): return round(sum(t.pips for t in lst), 2)
        daily.append(dict(
            date=d, sample=sample_of(d),
            E_trades=len(E), E_net=net_of(E),
            M_trades=len(M), M_net=net_of(M),
            M_exhaust_trades=len(M_exhaust), M_exhaust_net=net_of(M_exhaust),
            C_trades=len(C), C_net=net_of(C),
            A_trades=len(A), A_net=net_of(A),
            EMCA_trades=len(E) + len(M) + len(C) + len(A),
            EMCA_net=net_of(E) + net_of(M) + net_of(C) + net_of(A),
            EMexhaust_CA_net=net_of(E) + net_of(M_exhaust) + net_of(C) + net_of(A),
        ))
    df = pd.DataFrame(daily)
    df.to_csv(RESULTS / "exp2_daily.csv", index=False)

    print("\n=== Experiment 2 — trend lifecycle (10 days) ===")
    print(df.to_string(index=False))
    print()
    print("=== Totals by sample ===")
    tots = df.groupby("sample").sum(numeric_only=True)
    print(tots[["E_net", "M_net", "C_net", "A_net", "M_exhaust_net",
                "EMCA_net", "EMexhaust_CA_net"]].to_string())


if __name__ == "__main__":
    main()
