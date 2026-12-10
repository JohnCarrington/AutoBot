"""Experiment B — fix the broken lifecycle stages.

Previous Exp 2 findings:
  C — continuation: +9.6 total (−34 orig / +44 next). Diverges strongly.
  A — acceleration: 0 trades. Rule too strict.
  X — exhaustion exit: lost 44p on M (exits too early).

This experiment:
  B.1  C diagnosis — enumerate every C trade and classify why it won/lost.
  B.2  C variants — explore pullback depth and resumption trigger alternatives.
  B.3  A variants — loosen the fresh-30-pip rule to actually fire.
  B.4  X variants — redesign exhaustion to confirm first (not exit on first 3p pullback).

Report per-variant across 10 days, orig5 vs next5 split.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "experiments_v2" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))

from common_10d import TEN_DAYS, IN_SAMPLE, OOS, sample_of
from common import load_day, uk_window, PIP, NS, SLIP, Trade, execute
from entries_and_exits import tf_momentum, run_system, trail_stop, exit_fn_from_name
from experiment2_lifecycle import (emergence_signals, continuation_signals,
                                     acceleration_signals, _stop_or_trail)

RESULTS = HERE.parent / "results"


# ----- C diagnosis ----- #
def c_diagnosis(ts, bid, ask, M_trades, s_ns, e_ns, retrace_min, pulse):
    """Return each continuation trade's verdict and the entry mechanics."""
    diag = []
    occupied_until_long = occupied_until_short = -1
    for tr in M_trades:
        side = +1 if tr.side == "LONG" else -1
        if side == +1 and occupied_until_long > 0: continue
        if side == -1 and occupied_until_short > 0: continue
        exit_idx = int(np.searchsorted(ts, tr.exit_ns, side="left"))
        if exit_idx >= len(ts) - 10: continue
        exit_px = tr.exit_px
        retrace_target = (exit_px - retrace_min * PIP) if side == +1 else (exit_px + retrace_min * PIP)
        retrace_hit_idx = None
        for k in range(exit_idx + 1, len(ts)):
            if ts[k] > e_ns: break
            if side == +1 and bid[k] <= retrace_target:
                retrace_hit_idx = k; break
            if side == -1 and bid[k] >= retrace_target:
                retrace_hit_idx = k; break
        if retrace_hit_idx is None:
            diag.append(dict(from_M_entry_ns=tr.entry_ns, side=tr.side,
                              outcome="NO_RETRACE", c_entry_ns=None,
                              c_exit_ns=None, c_pips=None))
            continue
        if side == +1:
            target = exit_px + pulse * PIP
        else:
            target = exit_px - pulse * PIP
        c_entry = None
        for k in range(retrace_hit_idx + 1, len(ts)):
            if ts[k] > e_ns: break
            if side == +1 and bid[k] >= target:
                c_entry = k; break
            if side == -1 and bid[k] <= target:
                c_entry = k; break
        if c_entry is None:
            diag.append(dict(from_M_entry_ns=tr.entry_ns, side=tr.side,
                              outcome="RETRACE_NO_RESUMPTION",
                              c_entry_ns=None, c_exit_ns=None, c_pips=None))
            continue
        # fire a continuation trade
        c_trade = execute(ts, bid, ask, c_entry, side, e_ns - 5 * 60 * NS,
                           _stop_or_trail(20, 30), system="C_diag")
        if c_trade is None:
            diag.append(dict(from_M_entry_ns=tr.entry_ns, side=tr.side,
                              outcome="SIGNAL_TOO_LATE", c_entry_ns=None,
                              c_exit_ns=None, c_pips=None))
            continue
        if side == +1: occupied_until_long = int(c_trade.exit_ns)
        else: occupied_until_short = int(c_trade.exit_ns)
        diag.append(dict(from_M_entry_ns=tr.entry_ns, side=tr.side,
                          outcome=("WIN" if c_trade.pips > 0 else "LOSS"),
                          c_entry_ns=c_trade.entry_ns,
                          c_exit_ns=c_trade.exit_ns,
                          c_pips=round(c_trade.pips, 2)))
    return diag


def run_c_variant(ts, bid, ask, M_trades, s_ns, e_ns, retrace_min, pulse,
                   exit_fn, name):
    sigs = continuation_signals(ts, bid, ask, M_trades, s_ns, e_ns,
                                  retrace_min=retrace_min, extreme_pulse=pulse)
    return run_system(ts, bid, ask, sigs, exit_fn, e_ns - 5 * 60 * NS, name)


# ----- A loosen ----- #
def acceleration_signals_variant(ts, bid, ask, M_trades, s_ns, e_ns, R_pip):
    return acceleration_signals(ts, bid, ask, M_trades, s_ns, e_ns, R_pip)


# ----- X exhaustion: confirmation-based ----- #
def exhaustion_exit_v2(initial_sl, protect_at, protect_lock, trail_pip,
                        plateau_bars_min: int = 60, plateau_range_pip: float = 4.0,
                        plateau_require_pnl: float = 20.0):
    """Keep base protect-plus-trail. Also: if pnl >= plateau_require_pnl AND the
    last `plateau_bars_min` ticks' bid range <= plateau_range_pip, tighten trail
    to 5p once (permanent)."""
    def fn(i, bid_i, ask_i, ts_i, state):
        pnl = state["running_pnl_pip"]
        # protect activation
        if not state.get("protected") and pnl >= protect_at:
            if pnl - protect_lock >= 10:
                state["protected"] = True; state["lock_at"] = protect_lock
        if state.get("protected"):
            if pnl <= state["lock_at"]:
                return ("protect_hit", bid_i if state["side"] == +1 else ask_i)
        else:
            if pnl <= -initial_sl:
                return ("initial_stop", bid_i if state["side"] == +1 else ask_i)
        # plateau detection via peak-range proxy
        if pnl >= plateau_require_pnl and not state.get("tight_trail"):
            # Simple proxy: if we've been in trade for many bars AND current pullback
            # from peak is < plateau_range_pip, consider it plateau
            if state.get("bars_in_trade", 0) >= plateau_bars_min:
                if state["side"] == +1:
                    pullback = (state["peak"] - bid_i) / PIP
                else:
                    pullback = (ask_i - state["trough"]) / PIP
                # must have had enough movement already (peak ≥ 2*trail_pip from entry)
                peak_pnl = (state["peak"] - state["entry_px"]) / PIP if state["side"] == +1 \
                            else (state["entry_px"] - state["trough"]) / PIP
                if pullback <= plateau_range_pip and peak_pnl >= plateau_require_pnl + 5:
                    state["tight_trail"] = True
        R = 5 if state.get("tight_trail") else trail_pip
        if state["side"] == +1:
            dd = (state["peak"] - bid_i) / PIP
            if dd >= R: return ("trail_hit_tight" if R == 5 else "trail_hit", bid_i)
        else:
            surge = (ask_i - state["trough"]) / PIP
            if surge >= R: return ("trail_hit_tight" if R == 5 else "trail_hit", ask_i)
        return None
    return fn


def book_m_frozen(ts, bid, ask, s_ns, e_ns, dl):
    m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
    return run_system(ts, bid, ask, m_sigs, exit_fn_from_name("ratchet_30_10_20"), dl, "M")


def summ(trades, name, date):
    net = round(sum(t.pips for t in trades), 2)
    w = sum(1 for t in trades if t.pips > 0); l = sum(1 for t in trades if t.pips < 0)
    return dict(date=date, sample=sample_of(date), variant=name,
                 trades=len(trades), wins=w, losses=l, net=net)


def main():
    rows = []
    c_diag_rows = []
    # Build daily M (frozen) across 10 days once
    days = {}
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        M = book_m_frozen(ts, bid, ask, s_ns, e_ns, dl)
        days[d] = dict(ts=ts, bid=bid, ask=ask, s_ns=s_ns, e_ns=e_ns, dl=dl, M=M)

    # B.1 — C diagnosis (baseline retrace_min=15, pulse=2)
    for d in TEN_DAYS:
        day = days[d]
        c_diag = c_diagnosis(day["ts"], day["bid"], day["ask"], day["M"],
                              day["s_ns"], day["e_ns"], retrace_min=15, pulse=2)
        for rec in c_diag:
            c_diag_rows.append(dict(date=d, sample=sample_of(d), **rec))
    pd.DataFrame(c_diag_rows).to_csv(RESULTS / "exp_B_c_diagnosis.csv", index=False)

    # B.2 — C variants
    c_variants = [
        ("C0_15_2 baseline (trail30)",    15, 2, trail_stop(30)),
        ("C1_20_3 (deeper retrace)",       20, 3, trail_stop(30)),
        ("C2_25_5 (deeper+bigger pulse)",  25, 5, trail_stop(30)),
        ("C3_10_1 (shallower)",            10, 1, trail_stop(30)),
        ("C4_15_2 + sl20 trail30",         15, 2, _stop_or_trail(20, 30)),
    ]
    for (name, retr, pulse, exit_fn) in c_variants:
        for d in TEN_DAYS:
            day = days[d]
            trs = run_c_variant(day["ts"], day["bid"], day["ask"], day["M"],
                                 day["s_ns"], day["e_ns"], retr, pulse, exit_fn, name)
            rows.append(summ(trs, name, d))

    # B.3 — A variants
    a_variants = [(f"A_R{r}", r) for r in (10, 15, 20, 25, 30)]
    for (name, Rp) in a_variants:
        for d in TEN_DAYS:
            day = days[d]
            sigs = acceleration_signals_variant(day["ts"], day["bid"], day["ask"],
                                                  day["M"], day["s_ns"], day["e_ns"], Rp)
            trs = run_system(day["ts"], day["bid"], day["ask"], sigs,
                              _stop_or_trail(20, 30), day["dl"], name)
            rows.append(summ(trs, name, d))

    # B.4 — Exhaustion-exit variants applied to M entries
    x_variants = [
        ("M_X0 frozen ratchet", exit_fn_from_name("ratchet_30_10_20")),
        ("M_X1 Exhaust v2 20/60bars/4p", exhaustion_exit_v2(30, 20, 10, 30, 60, 4.0, 20)),
        ("M_X2 Exhaust v2 30/120/3p",    exhaustion_exit_v2(30, 20, 10, 30, 120, 3.0, 30)),
        ("M_X3 Exhaust v2 15/90/5p",     exhaustion_exit_v2(30, 20, 10, 30, 90, 5.0, 15)),
    ]
    for (name, exit_fn) in x_variants:
        for d in TEN_DAYS:
            day = days[d]
            m_sigs = tf_momentum(day["ts"], day["bid"], day["ask"], day["s_ns"],
                                   day["e_ns"], 30, 60, 30)
            trs = run_system(day["ts"], day["bid"], day["ask"], m_sigs, exit_fn,
                              day["dl"], name)
            rows.append(summ(trs, name, d))

    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "exp_B_lifecycle.csv", index=False)

    print("\n=== C diagnosis (baseline) — outcomes ===")
    cd = pd.DataFrame(c_diag_rows)
    print(cd.groupby(["sample", "outcome"]).size().unstack(fill_value=0).to_string())

    print("\n=== Variant totals (orig5 / next5) ===")
    pt = df.groupby(["variant", "sample"]).net.sum().unstack(fill_value=0)
    pt["total"] = pt.sum(axis=1)
    pt = pt.sort_values("total", ascending=False)
    print(pt.to_string())


if __name__ == "__main__":
    main()
