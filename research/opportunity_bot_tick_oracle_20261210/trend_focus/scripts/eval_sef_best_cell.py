"""Per-day decomposition for the best session-extreme fakeout cell.

Cell: K=8p, W=10min, G=60min, cooldown=1800s, min_room=15p.
Management F: init_sl=15, protect_at=18, protect_lock=10, trail=30.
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
from session_extreme_fakeout import session_extreme_fakeout_signals

RESULTS = HERE.parent / "results"

DET = dict(retreat_pip=8, watch_min=10, warmup_min=60, cooldown_s=1800, min_room_pip=15)
MGMT = dict(init_sl=15, protect_at=18, protect_lock=10, trail_pip=30)


def main():
    rows = []
    trade_rows = []
    totals = dict(m=0.0, det=0.0, combo=0.0)
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
        # M
        m_sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
        M = run_system(ts, bid, ask, m_sigs, exit_fn_from_name("ratchet_30_10_20"),
                        dl, "M")
        # SEF
        sigs = session_extreme_fakeout_signals(bid, ts, **DET)
        det_trades = []; busy = -1
        for (idx, side, extreme_px, retreat_px) in sigs:
            if int(ts[idx]) < busy: continue
            tr = manage_trade(ts, bid, ask, idx, side, e_ns, **MGMT)
            if tr is None: continue
            det_trades.append((tr, extreme_px, retreat_px, side))
            busy = int(tr.exit_ns)
        det_ts = [t for (t, *_rest) in det_trades]
        # Combined
        merged = sorted(M + det_ts, key=lambda t: t.entry_ns)
        combo = []; busy = -1
        for t in merged:
            if t.entry_ns < busy: continue
            combo.append(t); busy = int(t.exit_ns)
        m_net = sum(t.pips for t in M)
        det_net = sum(t.pips for t in det_ts)
        co_net = sum(t.pips for t in combo)
        rows.append(dict(date=d, sample=sample_of(d),
                           m_fires=len(M), m_net=round(m_net, 2),
                           sef_fires=len(sigs), sef_trades=len(det_ts),
                           sef_net=round(det_net, 2),
                           combo_trades=len(combo),
                           combo_net=round(co_net, 2),
                           combo_delta=round(co_net - m_net, 2)))
        totals["m"] += m_net; totals["det"] += det_net; totals["combo"] += co_net
        # Trade-level log for detector
        for (tr, ext, ret, side) in det_trades:
            trade_rows.append(dict(date=d, sample=sample_of(d),
                                     side="LONG" if side == +1 else "SHORT",
                                     entry_ns=tr.entry_ns, exit_ns=tr.exit_ns,
                                     entry_px=tr.entry_px, exit_px=tr.exit_px,
                                     extreme_px=ext, retreat_px=ret,
                                     pips=tr.pips, reason=tr.reason))
    df = pd.DataFrame(rows)
    td = pd.DataFrame(trade_rows)
    df.to_csv(RESULTS / "sef_best_cell_daily.csv", index=False)
    td.to_csv(RESULTS / "sef_best_cell_trades.csv", index=False)
    print(df.to_string(index=False))
    print(f"\n=== Totals ===")
    print(f"  M alone:  {totals['m']:+8.2f}")
    print(f"  SEF:      {totals['det']:+8.2f}")
    print(f"  Combined: {totals['combo']:+8.2f}  (delta vs M alone: {totals['combo']-totals['m']:+6.2f})")
    print(f"\n=== Per-sample ===")
    for samp in ("orig5", "next5"):
        sub = df[df["sample"] == samp]
        print(f"  {samp}: M={sub.m_net.sum():+6.2f}  SEF={sub.sef_net.sum():+6.2f}  "
              f"Combo={sub.combo_net.sum():+6.2f}  Δ={sub.combo_delta.sum():+6.2f}")
    print(f"\n=== Trade log sample ===")
    if len(td):
        print(td.head(10).to_string(index=False))


if __name__ == "__main__":
    main()
