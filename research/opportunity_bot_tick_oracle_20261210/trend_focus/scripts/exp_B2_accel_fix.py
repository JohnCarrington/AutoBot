"""Experiment B2 — fix acceleration deficiency.

Diagnosis of previous A bug: the "fresh move from new extreme" code updated
the running extreme on the same tick, so the difference check was always 0.
Zero fires across 10 days.

Rewritten A rules tested here:
  A1  tf_R30 signal that fires AFTER an M-book exit in the same direction on
       the same day. One position per direction per day for A.
  A2  tf_R45 (stronger threshold) that fires once per side per day; captures
       days with exceptionally strong momentum.
  A3  Post-M-exit "new extreme + 10p pulse": after an M exit, track the
       highest bid (long) / lowest bid (short); fire when price exceeds that
       running extreme by 10p.

Each variant uses _stop_or_trail(20, 30) exit.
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

from common_10d import TEN_DAYS, sample_of
from common import load_day, uk_window, PIP, NS, SLIP
from entries_and_exits import tf_momentum, run_system, exit_fn_from_name
from experiment2_lifecycle import _stop_or_trail

RESULTS = HERE.parent / "results"


def acc_after_m_exit(ts, bid, ask, M_trades, s_ns, e_ns, R_pip):
    """A1: after any M-exit, allow a fresh tf_R? signal in the SAME direction
    (max 1 per direction per day)."""
    if not M_trades: return []
    # Collect ALL tf_R30 signals (base entries); keep only those after an M exit
    # and in the same direction as the just-exited M, and not after the first A
    # fire in that direction.
    base = tf_momentum(ts, bid, ask, s_ns, e_ns, R_pip, 60, 30)
    taken_long = False; taken_short = False
    # Build directed post-exit windows: for each M trade, [exit_ns, e_ns] is a
    # window during which a same-side A fire is allowed.
    allowed_long = []
    allowed_short = []
    for tr in M_trades:
        if tr.side == "LONG":
            allowed_long.append((tr.exit_ns, e_ns))
        else:
            allowed_short.append((tr.exit_ns, e_ns))
    out = []
    for (i, side) in base:
        t = int(ts[i])
        if side == +1 and not taken_long:
            if any(a <= t <= b for (a, b) in allowed_long):
                out.append((i, +1)); taken_long = True
        elif side == -1 and not taken_short:
            if any(a <= t <= b for (a, b) in allowed_short):
                out.append((i, -1)); taken_short = True
    return out


def acc_higher_threshold(ts, bid, ask, s_ns, e_ns, R_pip):
    """A2: higher-threshold tf; max 1 per side per day."""
    base = tf_momentum(ts, bid, ask, s_ns, e_ns, R_pip, 60, 30)
    taken_long = False; taken_short = False
    out = []
    for (i, side) in base:
        if side == +1 and not taken_long: out.append((i, +1)); taken_long = True
        if side == -1 and not taken_short: out.append((i, -1)); taken_short = True
        if taken_long and taken_short: break
    return out


def acc_new_extreme_pulse(ts, bid, ask, M_trades, s_ns, e_ns, pulse_pip=10):
    """A3: after an M exit, track running extreme in M's direction; fire when
    price exceeds that extreme by pulse_pip."""
    out = []
    taken_long = False; taken_short = False
    for tr in M_trades:
        side = +1 if tr.side == "LONG" else -1
        if side == +1 and taken_long: continue
        if side == -1 and taken_short: continue
        exit_idx = int(np.searchsorted(ts, tr.exit_ns, side="left"))
        if exit_idx >= len(ts) - 10: continue
        # track post-exit running extreme
        running_ext = float(bid[exit_idx])
        for k in range(exit_idx + 1, len(ts)):
            if ts[k] > e_ns: break
            if side == +1:
                # update the running HIGH; fire when NEW price goes pulse_pip ABOVE prior high
                if bid[k] > running_ext + pulse_pip * PIP:
                    out.append((k, +1)); taken_long = True; break
                if bid[k] > running_ext: running_ext = float(bid[k])
            else:
                if bid[k] < running_ext - pulse_pip * PIP:
                    out.append((k, -1)); taken_short = True; break
                if bid[k] < running_ext: running_ext = float(bid[k])
        if (side == +1 and taken_long) or (side == -1 and taken_short):
            continue
    return out


def main():
    rows = []
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
        M = run_system(ts, bid, ask, m_sigs, exit_fn_from_name("ratchet_30_10_20"), dl, "M")

        variants = {
            "A1_R30 post-M (same-side)":  acc_after_m_exit(ts, bid, ask, M, s_ns, e_ns, 30),
            "A1_R20 post-M (same-side)":  acc_after_m_exit(ts, bid, ask, M, s_ns, e_ns, 20),
            "A2_R45 (strong momentum)":   acc_higher_threshold(ts, bid, ask, s_ns, e_ns, 45),
            "A2_R60 (very strong)":       acc_higher_threshold(ts, bid, ask, s_ns, e_ns, 60),
            "A3_new_ext_pulse_10":        acc_new_extreme_pulse(ts, bid, ask, M, s_ns, e_ns, 10),
            "A3_new_ext_pulse_20":        acc_new_extreme_pulse(ts, bid, ask, M, s_ns, e_ns, 20),
        }
        for name, sigs in variants.items():
            trs = run_system(ts, bid, ask, sigs, _stop_or_trail(20, 30), dl, name)
            net = round(sum(t.pips for t in trs), 2)
            wins = sum(1 for t in trs if t.pips > 0)
            losses = sum(1 for t in trs if t.pips < 0)
            rows.append(dict(date=d, sample=sample_of(d), variant=name,
                              trades=len(trs), wins=wins, losses=losses, net=net))

    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "exp_B2_acceleration.csv", index=False)
    print("\n=== Acceleration variants (10 days) ===")
    agg = df.groupby(["variant", "sample"]).agg(
        trades=("trades", "sum"), net=("net", "sum"),
        wins=("wins", "sum"), losses=("losses", "sum")).reset_index()
    pt = agg.pivot_table(index="variant", columns="sample", values="net", aggfunc="sum").fillna(0)
    pt["total"] = pt.sum(axis=1)
    pt["trades"] = agg.groupby("variant")["trades"].sum().values
    pt["wins"] = agg.groupby("variant")["wins"].sum().values
    pt["losses"] = agg.groupby("variant")["losses"].sum().values
    pt = pt.sort_values("total", ascending=False)
    print(pt.to_string())


if __name__ == "__main__":
    main()
