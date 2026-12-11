"""Diagnose next5 underperformance by scanning each next5 day for
sustained, low-adverse directional moves that M misses.

A "slow grind" candidate is: over a rolling 60-min window, net move
>= 15p (below M's 30p threshold) AND max adverse from window-start <= 5p.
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
from common import load_day, uk_window, PIP, NS
from entries_and_exits import tf_momentum


def grind_scan(bid, ts, s_ns, e_ns, window_min=60, net_pip=15, max_adv_pip=5):
    """Find ticks where a slow-grind condition is first satisfied (edge).
    Returns list of (ts_ns, side, net_pip, max_adverse_pip)."""
    k_ns = window_min * 60 * NS
    prev_long = False; prev_short = False
    out = []
    m = (ts >= s_ns) & (ts <= e_ns)
    idx = np.where(m)[0]
    for i in idx:
        lo_idx = int(np.searchsorted(ts, ts[i] - k_ns, side="left"))
        if lo_idx >= i: continue
        window_bid = bid[lo_idx:i+1]
        start_px = window_bid[0]
        net = (bid[i] - start_px) / PIP
        adv_long = (start_px - window_bid.min()) / PIP   # how far below start
        adv_short = (window_bid.max() - start_px) / PIP  # how far above start
        cur_long = net >= net_pip and adv_long <= max_adv_pip
        cur_short = net <= -net_pip and adv_short <= max_adv_pip
        if cur_long and not prev_long:
            out.append((int(ts[i]), +1, round(net, 1), round(adv_long, 1)))
        if cur_short and not prev_short:
            out.append((int(ts[i]), -1, round(-net, 1), round(adv_short, 1)))
        prev_long = cur_long; prev_short = cur_short
    return out


def main():
    print("=== Slow-grind candidates per day (net >=15p, max_adv <=5p, 60min window) ===")
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20)
        grinds = grind_scan(bid, ts, s_ns, e_ns)
        m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
        m_times = [int(ts[idx]) for (idx, sd) in m_sigs]
        print(f"\n{d} ({sample_of(d)}): {len(grinds)} grinds, {len(m_sigs)} M fires")
        for (t_ns, side, net, adv) in grinds[:15]:
            t_s = pd.Timestamp(t_ns, unit="ns", tz="UTC").strftime("%H:%M:%S")
            side_s = "LONG" if side == +1 else "SHORT"
            # Was M also firing within ±15 min same direction?
            m_coincident = any(abs(mt - t_ns) <= 15*60*NS for mt in m_times)
            print(f"  {t_s}  {side_s:5s}  net={net:+5.1f}  max_adv={adv:.1f}  "
                  f"M_near={'yes' if m_coincident else 'no'}")
        if len(grinds) > 15:
            print(f"  ... and {len(grinds)-15} more")


if __name__ == "__main__":
    main()
