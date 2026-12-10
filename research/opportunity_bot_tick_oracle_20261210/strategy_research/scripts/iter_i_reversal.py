"""Iter I — reversal recognition on the 11 missed swings.

Iter D found 11 missed structural swings totalling 194 pips, concentrated at
session hi/lo rejection points with zero preceded by 30-min directional
buildup. A causal "reversal recognizer" must fire when the following is true
JUST BEFORE the swing starts:

  (a) Price is near running session extreme (within 2p of hi or lo).
  (b) The last K minutes show a stall (low path efficiency or small range).
  (c) The most recent 1-2 min show a small opposite-direction tick (rejection pulse).

Variants tested:
  I1  session-extreme touch + 1p rejection: when bid comes within 1p of running
      session hi and then prints a 2p drop within the next 60s, enter SHORT.
      Symmetric for lows.
  I2  I1 + 5-min range stall precondition (range in prior 5 min <= 6p).
  I3  I1 but with tighter rejection: 1p from extreme + 3p counter-pulse.

Exit: trail_R30 (baseline) OR ratchet_30_10_20.

Report per-day table.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import DAYS, load_day, uk_window, PIP, NS, SLIP, Trade, execute
from entries_and_exits import run_system, exit_fn_from_name
from day_report import per_day_stats

RESULTS = HERE.parent / "results"


def session_extreme_rejection(ts, bid, ask, s_ns, e_ns,
                                proximity_pip: float = 1.0,
                                rejection_pip: float = 2.0,
                                rejection_window_s: int = 60,
                                range_stall_min: int | None = None,
                                range_stall_pip: float = 6.0,
                                cooldown_min: int = 15) -> list[tuple[int, int]]:
    """Signal LONG when bid comes within `proximity_pip` of the running session LOW and
    then prints a `rejection_pip` upward within `rejection_window_s`. Mirror for SHORT."""
    s_lock = s_ns + 30 * 60 * NS
    m = (ts >= s_lock) & (ts <= e_ns)
    idx = np.where(m)[0]
    if len(idx) < 50: return []
    # running session hi/lo from the session-start tick
    day_ns = int(24 * 3_600 * 1e9); hour_ns = int(3_600 * 1e9)
    sess_start_ns = (int(ts[0]) // day_ns) * day_ns + 7 * hour_ns
    sess_i = int(np.searchsorted(ts, sess_start_ns, side="left"))
    signals = []
    last_signal_ns = -10**18
    rej_ns = rejection_window_s * NS
    for i in idx:
        # Running extremes up to i-1
        if i <= sess_i: continue
        running_hi = float(bid[sess_i:i].max())
        running_lo = float(bid[sess_i:i].min())
        # proximity
        at_hi = (running_hi - bid[i]) / PIP <= proximity_pip
        at_lo = (bid[i] - running_lo) / PIP <= proximity_pip
        if not (at_hi or at_lo): continue
        # look forward (strictly causal: we DON'T know rejection yet; we must WAIT)
        # To keep it causal, we instead convert this into a confirmation-based rule:
        # signal fires at the tick where the rejection has already occurred, i.e.
        # the current bid is >= running_hi - proximity AND at some tick within
        # the last `rejection_window_s` the bid was >= running_hi.
        # Reformulate:
        lo_t = ts[i] - rej_ns
        lo_idx = int(np.searchsorted(ts, lo_t, side="left"))
        if lo_idx >= i: continue
        past_window = bid[lo_idx:i + 1]
        if (past_window.max() - bid[i]) / PIP >= rejection_pip and \
           (past_window.max() >= running_hi - proximity_pip * PIP):
            # SHORT signal: rejection from HIGH
            if ts[i] - last_signal_ns > cooldown_min * 60 * NS:
                signals.append((int(i), -1))
                last_signal_ns = int(ts[i])
                continue
        if (bid[i] - past_window.min()) / PIP >= rejection_pip and \
           (past_window.min() <= running_lo + proximity_pip * PIP):
            if ts[i] - last_signal_ns > cooldown_min * 60 * NS:
                signals.append((int(i), +1))
                last_signal_ns = int(ts[i])
        if range_stall_min is not None:
            # add stall precondition: range over previous `range_stall_min` <= range_stall_pip
            stall_lo = int(np.searchsorted(ts, ts[i] - range_stall_min * 60 * NS, side="left"))
            if stall_lo >= i: continue
            recent_range = (bid[stall_lo:i].max() - bid[stall_lo:i].min()) / PIP
            if recent_range > range_stall_pip:
                # undo last signal if just appended
                if signals and signals[-1][0] == i:
                    signals.pop()
                    last_signal_ns = -10**18
    return signals


def main():
    variants = {
        "I0_baseline (no reversal)":        dict(prox=0, rej=0, stall=None, exit="trail_R30", rej_w=0),
        "I1_rej2p_60s+trail30":              dict(prox=1.0, rej=2.0, stall=None, exit="trail_R30", rej_w=60),
        "I1_rej2p_60s+ratchet":              dict(prox=1.0, rej=2.0, stall=None, exit="ratchet_30_10_20", rej_w=60),
        "I2_rej2p_60s_stall5m6p+trail30":    dict(prox=1.0, rej=2.0, stall=5,    exit="trail_R30", rej_w=60),
        "I3_rej3p_60s+trail30":              dict(prox=1.0, rej=3.0, stall=None, exit="trail_R30", rej_w=60),
        "I3_rej3p_60s+ratchet":              dict(prox=1.0, rej=3.0, stall=None, exit="ratchet_30_10_20", rej_w=60),
    }
    all_rows = []
    for name, cfg in variants.items():
        day_rows = []
        for d in DAYS:
            ts, bid, ask = load_day(d)
            s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
            if cfg["prox"] == 0:
                sigs = []
            else:
                sigs = session_extreme_rejection(ts, bid, ask, s_ns, e_ns,
                                                  proximity_pip=cfg["prox"],
                                                  rejection_pip=cfg["rej"],
                                                  rejection_window_s=cfg["rej_w"],
                                                  range_stall_min=cfg["stall"])
            trades = run_system(ts, bid, ask, sigs, exit_fn_from_name(cfg["exit"]), dl, name)
            stats = per_day_stats(trades)
            day_rows.append(dict(date=d, **stats))
        df = pd.DataFrame(day_rows); df.insert(0, "system", name)
        total = df.drop(columns=["system", "date"]).sum(numeric_only=True)
        total["max_drawdown"] = df["max_drawdown"].max()
        df_full = pd.concat([df, pd.DataFrame([{"system": name, "date": "TOTAL", **total.to_dict()}])],
                             ignore_index=True)
        print(f"\n=== {name} ===")
        print(df_full.to_string(index=False))
        all_rows.append(df_full)
    out = pd.concat(all_rows, ignore_index=True)
    out.to_csv(RESULTS / "iter_i_reversal.csv", index=False)


if __name__ == "__main__":
    main()
