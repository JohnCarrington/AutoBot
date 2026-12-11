"""Full-pipeline SG filter sweep (not matched-admissions sweep).
Tests multiple filter formulations through the actual single-unit
admission pipeline, so counts and pips reflect reality.

Filters tested:
  v1:        original — no filter
  pos_240_X: position in 240m range filter (upper/lower frac X)
  pos_120_X: same with 120m window
  slow_pv:   10p slow-pivot direction must agree with fast direction
  mom60_X:   60m net move in fire direction >= X pips
  combo_*:   combinations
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

from common_10d import TEN_DAYS
from common import load_day, uk_window, PIP, NS
from exp_F_original_ml import manage_trade
from structural_trend import manage_structural_trade

RESULTS = HERE.parent / "results"
SG_MGMT = dict(init_sl=15, protect_at=14, protect_lock=10,
                structural_buffer=2, pivot_confirm_pip=5, hard_trail_pip=40)


def gen_sg_signals_filtered(ts, bid, ask, s_ns, e_ns,
                              filter_fn=None,
                              pivot_confirm_pip=5):
    """Generate SG signals with an optional filter that takes
    (fire_tick_idx, side, H1, H2, L1, L2, piv_h_slow, piv_l_slow, bid, ts) and
    returns True to admit, False to reject."""
    n = len(ts)
    confirm_fast = pivot_confirm_pip * PIP
    confirm_slow = 10.0 * PIP

    rmax_f = bid[0]; rmax_f_idx = 0
    rmin_f = bid[0]; rmin_f_idx = 0
    seek_f = "high"
    piv_h_fast = []; piv_l_fast = []

    rmax_s = bid[0]; rmax_s_idx = 0
    rmin_s = bid[0]; rmin_s_idx = 0
    seek_s = "high"
    piv_h_slow = []; piv_l_slow = []

    last_fired_dir = 0
    signals = []

    for i in range(1, n):
        if ts[i] < s_ns or ts[i] > e_ns: continue
        b = bid[i]
        if seek_s == "high":
            if b > rmax_s: rmax_s = b; rmax_s_idx = i
            elif rmax_s - b >= confirm_slow:
                piv_h_slow.append((rmax_s_idx, rmax_s))
                rmin_s = b; rmin_s_idx = i; seek_s = "low"
        else:
            if b < rmin_s: rmin_s = b; rmin_s_idx = i
            elif b - rmin_s >= confirm_slow:
                piv_l_slow.append((rmin_s_idx, rmin_s))
                rmax_s = b; rmax_s_idx = i; seek_s = "high"

        fire = None
        if seek_f == "high":
            if b > rmax_f: rmax_f = b; rmax_f_idx = i
            elif rmax_f - b >= confirm_fast:
                piv_h_fast.append((rmax_f_idx, rmax_f))
                rmin_f = b; rmin_f_idx = i; seek_f = "low"
                if (len(piv_h_fast) >= 2 and len(piv_l_fast) >= 2 and
                    piv_h_fast[-1][1] < piv_h_fast[-2][1] and
                    piv_l_fast[-1][1] < piv_l_fast[-2][1] and
                    last_fired_dir != -1):
                    fire = -1
        else:
            if b < rmin_f: rmin_f = b; rmin_f_idx = i
            elif b - rmin_f >= confirm_fast:
                piv_l_fast.append((rmin_f_idx, rmin_f))
                rmax_f = b; rmax_f_idx = i; seek_f = "high"
                if (len(piv_h_fast) >= 2 and len(piv_l_fast) >= 2 and
                    piv_l_fast[-1][1] > piv_l_fast[-2][1] and
                    piv_h_fast[-1][1] > piv_h_fast[-2][1] and
                    last_fired_dir != +1):
                    fire = +1

        if fire is not None:
            H1 = piv_h_fast[-2][1]; H2 = piv_h_fast[-1][1]
            L1 = piv_l_fast[-2][1]; L2 = piv_l_fast[-1][1]
            if filter_fn is None or filter_fn(i, fire, H1, H2, L1, L2,
                                                piv_h_slow, piv_l_slow, bid, ts):
                if fire == +1:
                    signals.append((int(i), +1, float(L2)))
                else:
                    signals.append((int(i), -1, float(H2)))
                last_fired_dir = fire
    return signals


def window_range(bid, ts, end_i, minutes_back):
    cutoff = int(ts[end_i]) - int(minutes_back * 60 * NS)
    j = int(np.searchsorted(ts, cutoff, side="left"))
    if j >= end_i: return 0.0, 0.0
    sub = bid[j:end_i+1]
    return float(sub.max()), float(sub.min())


def momentum_60m(bid, ts, end_i):
    cutoff = int(ts[end_i]) - int(60 * 60 * NS)
    j = int(np.searchsorted(ts, cutoff, side="left"))
    if j >= end_i: return 0.0
    return (bid[end_i] - bid[j]) / PIP


# Filter builders
def fn_no_filter(*a, **k): return True


def fn_pos_window(window_min, upper_frac):
    def f(i, fire, H1, H2, L1, L2, piv_h_slow, piv_l_slow, bid, ts):
        hi, lo = window_range(bid, ts, i, window_min)
        rng = hi - lo
        if rng <= 0: return False
        pos = (float(bid[i]) - lo) / rng
        if fire == +1: return pos >= upper_frac
        return pos <= (1 - upper_frac)
    return f


def fn_slow_pivot_agree():
    def f(i, fire, H1, H2, L1, L2, piv_h_slow, piv_l_slow, bid, ts):
        if len(piv_h_slow) < 2 or len(piv_l_slow) < 2: return False
        if fire == +1:
            return (piv_h_slow[-1][1] > piv_h_slow[-2][1] and
                    piv_l_slow[-1][1] > piv_l_slow[-2][1])
        return (piv_h_slow[-1][1] < piv_h_slow[-2][1] and
                piv_l_slow[-1][1] < piv_l_slow[-2][1])
    return f


def fn_momentum_60m(min_pip):
    def f(i, fire, H1, H2, L1, L2, piv_h_slow, piv_l_slow, bid, ts):
        m = momentum_60m(bid, ts, i)
        if fire == +1: return m >= min_pip
        return m <= -min_pip
    return f


def fn_and(*fns):
    def f(*a, **k):
        return all(fn(*a, **k) for fn in fns)
    return f


def fn_or(*fns):
    def f(*a, **k):
        return any(fn(*a, **k) for fn in fns)
    return f


def run_sg(signals, ts, bid, ask, dl):
    trades = []; busy = -1
    for (si, sd, pop) in signals:
        if int(ts[si]) < busy: continue
        tr = manage_structural_trade(ts, bid, ask, si, sd, dl,
                                       pivot_opposite_price=pop, **SG_MGMT)
        if tr is None: continue
        tr.opened_by = "SG"
        trades.append(tr); busy = int(tr.exit_ns)
    return trades


def eval_filter(name, filter_fn, dates_dev, dates_oos):
    dev_pips = 0.0; dev_n = 0
    oos_pips = 0.0; oos_n = 0
    for d in dates_dev + dates_oos:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        sigs = gen_sg_signals_filtered(ts, bid, ask, s_ns, e_ns, filter_fn)
        trades = run_sg(sigs, ts, bid, ask, dl)
        total = sum(t.pips for t in trades)
        if d in dates_dev:
            dev_pips += total; dev_n += len(trades)
        else:
            oos_pips += total; oos_n += len(trades)
    return dev_n, dev_pips, oos_n, oos_pips


def main():
    oos_dates = (RESULTS / "validation_dates.txt").read_text().strip().split("\n")

    filters = [
        ("v1 (no filter)",         fn_no_filter),
        ("pos_240 >= 0.60",        fn_pos_window(240, 0.60)),
        ("pos_240 >= 0.67",        fn_pos_window(240, 0.67)),
        ("pos_240 >= 0.75",        fn_pos_window(240, 0.75)),
        ("pos_120 >= 0.60",        fn_pos_window(120, 0.60)),
        ("pos_120 >= 0.67",        fn_pos_window(120, 0.67)),
        ("pos_120 >= 0.75",        fn_pos_window(120, 0.75)),
        ("pos_60 >= 0.60",         fn_pos_window(60, 0.60)),
        ("pos_60 >= 0.75",         fn_pos_window(60, 0.75)),
        ("slow_pivot_agree",       fn_slow_pivot_agree()),
        ("mom_60m >= 3p in dir",   fn_momentum_60m(3)),
        ("mom_60m >= 5p",          fn_momentum_60m(5)),
        ("mom_60m >= 10p",         fn_momentum_60m(10)),
        ("mom_60m >= 15p",         fn_momentum_60m(15)),
        ("slow OR pos_240>=0.75",  fn_or(fn_slow_pivot_agree(), fn_pos_window(240, 0.75))),
        ("slow OR mom60>=10",      fn_or(fn_slow_pivot_agree(), fn_momentum_60m(10))),
        ("mom60>=5 AND pos_120>=0.60",
             fn_and(fn_momentum_60m(5), fn_pos_window(120, 0.60))),
        ("mom60>=10 AND pos_120>=0.60",
             fn_and(fn_momentum_60m(10), fn_pos_window(120, 0.60))),
        ("mom60>=5 AND pos_240>=0.60",
             fn_and(fn_momentum_60m(5), fn_pos_window(240, 0.60))),
    ]

    print(f"{'filter':40s}  {'dev_n':5s}  {'dev_pips':10s}  {'oos_n':5s}  "
          f"{'oos_pips':10s}  {'total':10s}  {'dev_pd':8s}  {'oos_pd':8s}")
    print("-" * 110)
    for name, fn in filters:
        dev_n, dev_pips, oos_n, oos_pips = eval_filter(name, fn, TEN_DAYS, oos_dates)
        tot = dev_pips + oos_pips
        print(f"{name:40s}  {dev_n:5d}  {dev_pips:+10.2f}  {oos_n:5d}  "
              f"{oos_pips:+10.2f}  {tot:+10.2f}  {dev_pips/10:+8.2f}  "
              f"{oos_pips/20:+8.2f}")


if __name__ == "__main__":
    main()
