"""Lifecycle v2 — keep management close to F baseline (trail=30 captures +101.7
runners); the adaptive element is the GATE, not the exit kernel.

Three sources of lift tested:
  (1) Exhaustion gate on F mgmt: trail_hit = exhaustion → block same-direction
      re-entries for `exh_cd_s` seconds.
  (2) Adaptive-wide trail on bigger wins: trail widens once peak exceeds X.
  (3) Both.

Isolates management delta from gate delta.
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
sys.path.insert(0, str(HERE.parent.parent / "v2"))

from common_10d import TEN_DAYS, sample_of
from common import load_day, uk_window, PIP, NS, SLIP, execute
from entries_and_exits import tf_momentum, exit_fn_from_name
from exp_F_original_ml import manage_trade
from session_extreme_fakeout import session_extreme_fakeout_signals
from compression_breakout_multi import compression_breakout_multi_signals
from common_execution_engine import run_common_engine_tracked
from common_engine_lifecycle import run_lifecycle_engine

RESULTS = HERE.parent / "results"
M_EXIT = exit_fn_from_name("ratchet_30_10_20")
SEF_CFG = dict(retreat_pip=8, watch_min=10, warmup_min=60, cooldown_s=1800, min_room_pip=15)
CBPRE_CFG = dict(compress_min=10, compress_rng_pip=8, break_pip=3, break_gap_min=3,
                  cooldown_s=600, hours_start_a=5, hours_end_a=7,
                  hours_start_b=5, hours_end_b=5)
F_MGMT = dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)


# Wrapper around manage_trade that tags trail_hit as "exhaustion"
def f_mgmt_tag_exhaustion(ts, bid, ask, idx, side, dl, source, **mgmt_kwargs):
    tr = manage_trade(ts, bid, ask, idx, side, dl, **mgmt_kwargs)
    if tr is not None:
        tr.opened_by = source
        if tr.reason == "trail_hit":
            tr.reason = "stall"   # map to exhaustion-class reason
    return tr


# Adaptive trail: start at base_trail; widen once peak_pips exceeds threshold
def manage_trade_widening_trail(ts, bid, ask, entry_idx, side, deadline_ns,
                                  init_sl=15.0, protect_at=18.0, protect_lock=10.0,
                                  base_trail=30.0, peak_threshold=50.0,
                                  peak_ratio=0.5, broker_min_stop=4.0, delay=2):
    """Trail = base_trail until peak_pips > peak_threshold, then
    trail = max(base_trail, peak_pips * peak_ratio)."""
    if entry_idx + delay >= len(ts): return None
    e = entry_idx + delay
    if ts[e] >= deadline_ns: return None
    entry_px = float(ask[e] if side == +1 else bid[e])
    peak_px = float(bid[e])
    stop_px = (entry_px - init_sl * PIP) if side == +1 else (entry_px + init_sl * PIP)
    protected = False
    for i in range(e + 1, len(ts)):
        if ts[i] >= deadline_ns:
            exit_idx = i - 1
            exit_px = float(bid[exit_idx] if side == +1 else ask[exit_idx])
            pnl = ((exit_px - entry_px) if side == +1 else (entry_px - exit_px)) / PIP - SLIP
            return _mkret(side, e, ts, exit_idx, bid, ask, entry_px, round(pnl, 2), "deadline",
                           peak_px, entry_px)
        b = bid[i]
        if side == +1 and b > peak_px: peak_px = float(b)
        elif side == -1 and b < peak_px: peak_px = float(b)
        if side == +1: pnl = (bid[i] - entry_px) / PIP
        else: pnl = (entry_px - ask[i]) / PIP
        if not protected and pnl >= protect_at:
            if pnl - protect_lock >= broker_min_stop:
                protected = True
                stop_px = (entry_px + protect_lock * PIP) if side == +1 \
                          else (entry_px - protect_lock * PIP)
        # peak in pips
        peak_pips = ((peak_px - entry_px) if side == +1 else (entry_px - peak_px)) / PIP
        # adaptive trail width
        trail = base_trail if peak_pips < peak_threshold else max(base_trail, peak_pips * peak_ratio)
        exit_reason = None; exit_px_raw = None
        if not protected:
            if pnl <= -init_sl:
                exit_reason = "initial_stop"; exit_px_raw = float(bid[i] if side == +1 else ask[i])
        else:
            if side == +1 and bid[i] <= stop_px:
                exit_reason = "protect_hit"; exit_px_raw = float(bid[i])
            elif side == -1 and ask[i] >= stop_px:
                exit_reason = "protect_hit"; exit_px_raw = float(ask[i])
        if exit_reason is None:
            if side == +1:
                dd = (peak_px - bid[i]) / PIP
                if dd >= trail:
                    exit_reason = "stall"    # exhaustion-tagged
                    exit_px_raw = float(bid[i])
            else:
                surge = (ask[i] - peak_px) / PIP
                if surge >= trail:
                    exit_reason = "stall"
                    exit_px_raw = float(ask[i])
        if exit_reason is not None:
            x_idx = min(i + delay, len(ts) - 1)
            exit_px = float(bid[x_idx] if side == +1 else ask[x_idx])
            pnl = ((exit_px - entry_px) if side == +1 else (entry_px - exit_px)) / PIP - SLIP
            return _mkret(side, e, ts, x_idx, bid, ask, entry_px, round(pnl, 2),
                           exit_reason, peak_px, entry_px)
    last = len(ts) - 1
    exit_px = float(bid[last] if side == +1 else ask[last])
    pnl = ((exit_px - entry_px) if side == +1 else (entry_px - exit_px)) / PIP - SLIP
    return _mkret(side, e, ts, last, bid, ask, entry_px, round(pnl, 2), "end-of-ticks",
                   peak_px, entry_px)


class _Trade:
    def __init__(self, side, entry_ns, entry_px, exit_ns, exit_px, pips, reason, peak_pips):
        self.side = side; self.entry_ns = entry_ns; self.entry_px = entry_px
        self.exit_ns = exit_ns; self.exit_px = exit_px; self.pips = pips
        self.reason = reason; self.peak_pips = peak_pips
        self.opened_by = ""


def _mkret(side, e, ts, exit_idx, bid, ask, entry_px, pips, reason, peak_px, entry_pxE):
    peak_pips = ((peak_px - entry_pxE) if side == +1 else (entry_pxE - peak_px)) / PIP
    exit_px = float(bid[exit_idx] if side == +1 else ask[exit_idx])
    return _Trade("LONG" if side == +1 else "SHORT",
                    int(ts[e]), entry_px,
                    int(ts[exit_idx]), exit_px,
                    pips, reason, round(float(peak_pips), 2))


def m_exe_baseline(ts, bid, ask, idx, side, dl):
    tr = execute(ts, bid, ask, idx, side, dl, M_EXIT, system="M")
    return tr


def m_exe_tagged_exhaust(ts, bid, ask, idx, side, dl):
    """M via execute() with ratchet; then re-classify 'trail' → 'stall'."""
    tr = execute(ts, bid, ask, idx, side, dl, M_EXIT, system="M")
    if tr is not None and tr.reason == "trail":
        tr.reason = "stall"
    return tr


def make_f_exe(source):
    def _exe(ts, bid, ask, idx, side, dl):
        return f_mgmt_tag_exhaustion(ts, bid, ask, idx, side, dl, source, **F_MGMT)
    return _exe


def make_widening_exe(source, base_trail=30.0, peak_threshold=50.0, peak_ratio=0.5):
    def _exe(ts, bid, ask, idx, side, dl):
        tr = manage_trade_widening_trail(ts, bid, ask, idx, side, dl,
                                           init_sl=15.0, protect_at=18.0, protect_lock=10.0,
                                           base_trail=base_trail,
                                           peak_threshold=peak_threshold,
                                           peak_ratio=peak_ratio)
        if tr is not None: tr.opened_by = source
        return tr
    return _exe


def collect_sigs(ts, bid, ask, s_ns, e_ns, m_exe_fn, sef_exe, cb_exe):
    sigs = []
    for (si, sd) in tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30):
        sigs.append((int(ts[si]), int(si), "M", int(sd), m_exe_fn))
    for (si, sd, _, _) in session_extreme_fakeout_signals(bid, ts, **SEF_CFG):
        sigs.append((int(ts[si]), int(si), "SEF", int(sd), sef_exe))
    for (si, sd, _, _) in compression_breakout_multi_signals(bid, ts, **CBPRE_CFG):
        sigs.append((int(ts[si]), int(si), "CB_pre", int(sd), cb_exe))
    return sigs


def main():
    per_day = {}
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        per_day[d] = (ts, bid, ask, s_ns, e_ns, dl)

    # Case A: baseline (F mgmt, no gate) — produces +400.7
    bl_tot = 0.0
    for d in TEN_DAYS:
        ts, bid, ask, s_ns, e_ns, dl = per_day[d]
        sigs = collect_sigs(ts, bid, ask, s_ns, e_ns,
                              m_exe_baseline, make_f_exe("SEF"), make_f_exe("CB_pre"))
        # Use the plain common engine (no exhaustion awareness)
        ex, _ = run_common_engine_tracked(sigs, ts, bid, ask, dl)
        bl_tot += sum(e.trade.pips for e in ex)
    print(f"A. Baseline M+SEF+CB_pre with F mgmt: {bl_tot:+.2f}")

    # Case B: F mgmt WITH exhaustion gate (tag trail_hit → exhaustion)
    print("\n=== B. F mgmt + exhaustion gate (sweep cooldown) ===")
    for exh_cd in (300, 600, 900, 1200, 1800, 2400, 3600):
        tot = 0.0; exh_blocks_total = 0
        for d in TEN_DAYS:
            ts, bid, ask, s_ns, e_ns, dl = per_day[d]
            sigs = collect_sigs(ts, bid, ask, s_ns, e_ns,
                                  m_exe_tagged_exhaust,
                                  make_f_exe("SEF"), make_f_exe("CB_pre"))
            ex, _, exh = run_lifecycle_engine(sigs, ts, bid, ask, dl,
                                                 exhaustion_cooldown_s=exh_cd)
            tot += sum(e.trade.pips for e in ex)
            exh_blocks_total += len(exh)
        print(f"  cd={exh_cd:4d}s  total={tot:+.2f}  Δ={tot - bl_tot:+.2f}  blocks={exh_blocks_total}")

    # Case C: widening-trail mgmt (no gate)
    print("\n=== C. Widening-trail mgmt, no gate (sweep peak_threshold × peak_ratio) ===")
    for pt in (30, 40, 50, 60, 70):
        for pr in (0.3, 0.4, 0.5, 0.6):
            tot = 0.0
            for d in TEN_DAYS:
                ts, bid, ask, s_ns, e_ns, dl = per_day[d]
                sigs = collect_sigs(ts, bid, ask, s_ns, e_ns,
                                      m_exe_baseline,
                                      make_widening_exe("SEF", 30, pt, pr),
                                      make_widening_exe("CB_pre", 30, pt, pr))
                ex, _ = run_common_engine_tracked(sigs, ts, bid, ask, dl)
                tot += sum(e.trade.pips for e in ex)
            print(f"  peak_thresh={pt}  peak_ratio={pr}  total={tot:+.2f}  Δ={tot - bl_tot:+.2f}")

    # Case D: widening-trail + gate
    print("\n=== D. Widening-trail + exhaustion gate (best combo) ===")
    for pt in (40, 50, 60):
        for pr in (0.4, 0.5):
            for exh_cd in (900, 1800, 2400, 3600):
                tot = 0.0; exh_total = 0
                for d in TEN_DAYS:
                    ts, bid, ask, s_ns, e_ns, dl = per_day[d]
                    sigs = collect_sigs(ts, bid, ask, s_ns, e_ns,
                                          m_exe_tagged_exhaust,
                                          make_widening_exe("SEF", 30, pt, pr),
                                          make_widening_exe("CB_pre", 30, pt, pr))
                    ex, _, exh = run_lifecycle_engine(sigs, ts, bid, ask, dl,
                                                         exhaustion_cooldown_s=exh_cd)
                    tot += sum(e.trade.pips for e in ex)
                    exh_total += len(exh)
                print(f"  pt={pt} pr={pr} cd={exh_cd:4d}  total={tot:+.2f}  Δ={tot - bl_tot:+.2f}  blocks={exh_total}")


if __name__ == "__main__":
    main()
