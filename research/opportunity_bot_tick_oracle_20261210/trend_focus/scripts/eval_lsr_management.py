"""Evaluate LSR trade-management independently of selection.

For the best few recognition cells from eval_lsr_recognition.py, run standalone
LSR trades through manage_trade with several management profiles:
  F     init_sl=15 protect_at=18 protect_lock=10 trail=30 (SEF/CB profile)
  F-slow init_sl=15 protect_at=15 protect_lock=10 trail=40 (slower trail)
  G     init_sl=10 protect_at=12 protect_lock=6  trail=25 (tighter stop)
  H     init_sl=15 protect_at=25 protect_lock=10 trail=30 (wait for +25 protect)
  I     init_sl=18 protect_at=20 protect_lock=10 trail=35 (looser everything)

Report:
  trades count, win %, win pips, loss pips, PF, net
  per-day breakdown for best combo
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
from local_swing_reversal import local_swing_reversal_signals

RESULTS = HERE.parent / "results"

RECOG_CELLS = [
    ("C20_R15_K4_W10", dict(compress_min=20, compress_rng_pip=15, retreat_pip=4,
                               watch_min=10, touch_tol_pip=0.5, cooldown_s=1800,
                               hours_start=7, hours_end=18)),
    ("C30_R15_K4_W15", dict(compress_min=30, compress_rng_pip=15, retreat_pip=4,
                               watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
                               hours_start=7, hours_end=18)),
    ("C15_R12_K3_W5",  dict(compress_min=15, compress_rng_pip=12, retreat_pip=3,
                               watch_min=5,  touch_tol_pip=0.5, cooldown_s=1200,
                               hours_start=7, hours_end=18)),
    # Longer cooldown variants for selectivity
    ("C20_R15_K5_W10_cd3600", dict(compress_min=20, compress_rng_pip=15, retreat_pip=5,
                                       watch_min=10, touch_tol_pip=0.5, cooldown_s=3600,
                                       hours_start=7, hours_end=18)),
    ("C30_R15_K5_W10_cd3600", dict(compress_min=30, compress_rng_pip=15, retreat_pip=5,
                                       watch_min=10, touch_tol_pip=0.5, cooldown_s=3600,
                                       hours_start=7, hours_end=18)),
]
MGMT_PROFILES = [
    ("F",       dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)),
    ("F-slow",  dict(init_sl=15, protect_at=15, protect_lock=10, trail_pip=40)),
    ("G",       dict(init_sl=10, protect_at=12, protect_lock=6,  trail_pip=25)),
    ("H",       dict(init_sl=15, protect_at=25, protect_lock=10, trail_pip=30)),
    ("I",       dict(init_sl=18, protect_at=20, protect_lock=10, trail_pip=35)),
    ("J-wide",  dict(init_sl=15, protect_at=15, protect_lock=8,  trail_pip=45)),
]


def stats(trades):
    if not trades: return dict(n=0, wins=0, net=0.0, pf=None)
    wins = [t for t in trades if t.pips > 0]; losses = [t for t in trades if t.pips < 0]
    net = sum(t.pips for t in trades)
    pf = (sum(t.pips for t in wins) / -sum(t.pips for t in losses)) if losses else None
    return dict(n=len(trades), wins=len(wins),
                 net=round(net, 2), pf=round(pf, 3) if pf is not None else None,
                 win_pips=round(sum(t.pips for t in wins), 2),
                 loss_pips=round(sum(t.pips for t in losses), 2))


def sim_trades(ts, bid, ask, sigs, e_ns, mgmt):
    trades = []; busy = -1
    for (fire_idx, side, hi, lo) in sigs:
        if int(ts[fire_idx]) < busy: continue
        tr = manage_trade(ts, bid, ask, fire_idx, side, e_ns, **mgmt)
        if tr is None: continue
        trades.append(tr); busy = int(tr.exit_ns)
    return trades


def main():
    per_day = {}
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20)
        per_day[d] = (ts, bid, ask, s_ns, e_ns)

    rows = []
    for (recog_lab, recog_cfg) in RECOG_CELLS:
        for (mgmt_lab, mgmt) in MGMT_PROFILES:
            all_trades = []
            orig5_net = 0.0; next5_net = 0.0
            for d in TEN_DAYS:
                ts, bid, ask, s_ns, e_ns = per_day[d]
                sigs = local_swing_reversal_signals(bid, ts, **recog_cfg)
                trs = sim_trades(ts, bid, ask, sigs, e_ns, mgmt)
                all_trades.extend(trs)
                day_net = sum(t.pips for t in trs)
                if sample_of(d) == "orig5": orig5_net += day_net
                else: next5_net += day_net
            s = stats(all_trades)
            rows.append(dict(recog=recog_lab, mgmt=mgmt_lab,
                              n=s["n"], wins=s["wins"],
                              win_pips=s["win_pips"], loss_pips=s["loss_pips"],
                              net=s["net"], pf=s["pf"],
                              orig5=round(orig5_net, 2), next5=round(next5_net, 2)))
    df = pd.DataFrame(rows)
    df = df.sort_values("net", ascending=False)
    df.to_csv(RESULTS / "lsr_management_sweep.csv", index=False)
    print("\n=== LSR management sweep (standalone, sorted by net) ===")
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
