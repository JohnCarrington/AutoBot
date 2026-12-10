"""Reuse the saved v2 recognition fires and sweep over trade-management
parameters to find a setting that respects the shorter v2 lead-times.

Reads: results/retrained_ml_recognition_v2.csv
Writes: results/retrained_ml_mgmt_sweep_v2.csv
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
from common import load_day, uk_window, NS
from exp_F_original_ml import manage_trade

RESULTS = HERE.parent / "results"


def stats(trades):
    if not trades: return dict(trades=0, net=0.0, PF=None, wins=0, losses=0,
                                 win_pips=0.0, loss_pips=0.0)
    wins = [t for t in trades if t.pips > 0]; losses = [t for t in trades if t.pips < 0]
    pf = (sum(t.pips for t in wins) / -sum(t.pips for t in losses)) if losses else None
    return dict(trades=len(trades), net=round(sum(t.pips for t in trades), 2),
                 PF=round(pf, 3) if pf is not None else None,
                 wins=len(wins), losses=len(losses),
                 win_pips=round(sum(t.pips for t in wins), 2),
                 loss_pips=round(sum(t.pips for t in losses), 2))


def simulate_signals(signals_df: pd.DataFrame, mgmt: dict) -> list:
    """For each fire in signals_df, resolve its tick idx on that day and run
    manage_trade. Strict single-unit: later fires skipped if current trade
    still open."""
    trades = []
    for d, grp in signals_df.sort_values(["date", "sig_ns"]).groupby("date", sort=False):
        ts, bid, ask = load_day(d)
        _, e_ns = uk_window(d, 6, 20)
        busy_until = -1
        for _, row in grp.iterrows():
            sig_ns = int(row["sig_ns"]); side = int(row["side"])
            if sig_ns < busy_until: continue
            idx = int(np.searchsorted(ts, sig_ns, side="left"))
            if idx >= len(ts): continue
            tr = manage_trade(ts, bid, ask, idx, side, e_ns, **mgmt)
            if tr is None: continue
            trades.append((d, tr))
            busy_until = int(tr.exit_ns)
    return trades


def main():
    rec = pd.read_csv(RESULTS / "retrained_ml_recognition_v2.csv")
    # Focus on best recognition cells
    cells = [
        ("h20", 0.5),
        ("h20", 0.6),
        ("h30", 0.5),
    ]
    mgmts = [
        # (label, init_sl, protect_at, protect_lock, trail_pip)
        ("A_15_25_10_30", dict(init_sl=15, protect_at=25, protect_lock=10, trail_pip=30)),   # current baseline
        ("B_15_15_8_25",  dict(init_sl=15, protect_at=15, protect_lock=8,  trail_pip=25)),   # tighter protect
        ("C_12_12_6_20",  dict(init_sl=12, protect_at=12, protect_lock=6,  trail_pip=20)),   # tight + narrow trail
        ("D_15_15_8_40",  dict(init_sl=15, protect_at=15, protect_lock=8,  trail_pip=40)),   # tight protect, wide trail
        ("E_10_10_5_15",  dict(init_sl=10, protect_at=10, protect_lock=5,  trail_pip=15)),   # aggressive scalp
        ("F_15_18_10_30", dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)),   # moderate
    ]
    rows = []
    for (h, tau) in cells:
        sub = rec[(rec.horizon == h) & (rec.tau == tau)]
        print(f"\n=== cell {h} τ={tau}  fires={len(sub)} ===")
        for mlabel, mkwargs in mgmts:
            trades = simulate_signals(sub, mkwargs)
            # Per-day
            per_day = {}
            for d, tr in trades:
                per_day.setdefault(d, []).append(tr)
            net = sum(tr.pips for (_, tr) in trades)
            s = stats([tr for (_, tr) in trades])
            orig5_net = sum(tr.pips for d, tr in trades if sample_of(d) == "orig5")
            next5_net = sum(tr.pips for d, tr in trades if sample_of(d) == "next5")
            rows.append(dict(horizon=h, tau=tau, mgmt=mlabel,
                              trades=s["trades"], wins=s["wins"], losses=s["losses"],
                              net=round(net, 2), PF=s["PF"],
                              orig5=round(orig5_net, 2), next5=round(next5_net, 2)))
            print(f"  {mlabel:18s}  trades={s['trades']:3d}  net={net:+7.2f}  "
                  f"PF={s['PF']}  orig5={orig5_net:+6.2f}  next5={next5_net:+6.2f}")
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "retrained_ml_mgmt_sweep_v2.csv", index=False)
    print(f"\nWrote {RESULTS / 'retrained_ml_mgmt_sweep_v2.csv'}")


if __name__ == "__main__":
    main()
