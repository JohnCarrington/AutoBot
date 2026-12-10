"""Combined single-unit evaluation: M (tf_R30 + ratchet) + v2 ML (h20 τ=0.6).

Uses mgmt variant F_15_18_10_30 (best in the sweep for τ=0.6).

Writes: results/retrained_ml_combined_v2_tau06.csv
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
from entries_and_exits import tf_momentum, run_system, exit_fn_from_name
from exp_F_original_ml import manage_trade

RESULTS = HERE.parent / "results"

MGMTS = [
    ("h20_05_F", "h20", 0.5, dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)),
    ("h20_06_F", "h20", 0.6, dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)),
    ("h20_05_C", "h20", 0.5, dict(init_sl=12, protect_at=12, protect_lock=6,  trail_pip=20)),
    ("h30_05_A", "h30", 0.5, dict(init_sl=15, protect_at=25, protect_lock=10, trail_pip=30)),
]


def _ml_trades_for(day_ts, day_bid, day_ask, day_fires_sorted, e_ns, mgmt):
    trades = []; busy = -1
    for _, row in day_fires_sorted.iterrows():
        sig_ns = int(row["sig_ns"])
        if sig_ns < busy: continue
        idx = int(np.searchsorted(day_ts, sig_ns, side="left"))
        if idx >= len(day_ts): continue
        tr = manage_trade(day_ts, day_bid, day_ask, idx, int(row["side"]), e_ns, **mgmt)
        if tr is None: continue
        trades.append(tr); busy = int(tr.exit_ns)
    return trades


def main():
    rec = pd.read_csv(RESULTS / "retrained_ml_recognition_v2.csv")
    daily = []
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        # M alone
        m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
        M = run_system(ts, bid, ask, m_sigs, exit_fn_from_name("ratchet_30_10_20"),
                        dl, "M")
        m_net = sum(t.pips for t in M)
        row = dict(date=d, sample=sample_of(d), M_trades=len(M),
                    M_net=round(m_net, 2))
        for (lab, hor, tau, mgmt) in MGMTS:
            cell = rec[(rec.horizon == hor) & (rec.tau == tau)]
            day_fires = cell[cell.date == d].sort_values("sig_ns")
            ml_trades = _ml_trades_for(ts, bid, ask, day_fires, e_ns, mgmt)
            ml_net = sum(t.pips for t in ml_trades)
            merged = sorted(M + ml_trades, key=lambda t: t.entry_ns)
            final = []; busy = -1
            for t in merged:
                if t.entry_ns < busy: continue
                final.append(t); busy = int(t.exit_ns)
            combo_net = sum(t.pips for t in final)
            row[f"{lab}_trades"] = len(ml_trades)
            row[f"{lab}_net"] = round(ml_net, 2)
            row[f"{lab}_combo_net"] = round(combo_net, 2)
        daily.append(row)
    df = pd.DataFrame(daily)
    df.to_csv(RESULTS / "retrained_ml_combined_v2_tau06.csv", index=False)
    print(df.to_string(index=False))
    print("\n=== Totals ===")
    cols = ["M_net"]
    for (lab, *_rest) in MGMTS:
        cols.extend([f"{lab}_net", f"{lab}_combo_net"])
    for col in cols:
        orig = df[df["sample"] == "orig5"][col].sum()
        nxt = df[df["sample"] == "next5"][col].sum()
        print(f"  {col:22s}  orig5={orig:+7.2f}  next5={nxt:+7.2f}  total={orig+nxt:+7.2f}")


if __name__ == "__main__":
    main()
