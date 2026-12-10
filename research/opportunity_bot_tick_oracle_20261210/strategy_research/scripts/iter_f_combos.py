"""Iter F — combined best-entry + best-exit (+/- ML ensemble).

Combinations tested:
  C1  tf_R30 + ratchet_30_10_20                 (Iter C winner exit on baseline entry)
  C2  first_X_20 + trail_R30                     (Iter B first_X_20 with baseline exit)
  C3  first_X_15 + ratchet_30_10_20              (earliest-good-entry + ratchet)
  E1  ML existing + trail_R30                    (Iter E winner)
  F1  C1 + E1 independent book (sum pnl; both systems trade separately, no one-pos constraint)
  F2  C3 + E1 independent book
  F3  C1 + E1 with ML-filter: only accept tf_R30 signals whose side matches the day's
      prior 60-min net move AND whose spread at signal is <= 0.8p (micro quality gate).
      ML signals pass through unchanged. Still two books.
  F4  C1 + E1 with cross-veto: when ML has recently fired in the opposite direction
      within the last 15 minutes, skip the tf_R30 signal (and vice versa).

Each combination reports per-day net, total net, and comparison to the +221.1p
tf_R30+trail30 one-book baseline. Independent-book sums represent what a two-book
trader would see if both ran in parallel (no inter-book coordination).
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import DAYS, load_day, uk_window, PIP, NS, SLIP, RESEARCH_RESULTS
from entries_and_exits import (tf_momentum, first_X_direction, run_system,
                                 exit_fn_from_name)

ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "v2"))


def _ml_signals_existing(ts, bid, ask, model):
    from event_sequence import extract_features_at
    day_ns = int(24 * 3_600 * 1e9); hour_ns = int(3_600 * 1e9)
    sess_start_ns = (int(ts[0]) // day_ns) * day_ns + 7 * hour_ns
    sess_start = int(np.searchsorted(ts, sess_start_ns, side="left"))
    if sess_start >= len(ts): return []
    cum_lo = np.minimum.accumulate(bid[sess_start:])
    cum_hi = np.maximum.accumulate(bid[sess_start:])
    signals = []
    last_fire_ns = -10**18
    tau = 0.5; cooldown_s = 300
    for i in range(sess_start + 100, len(ts) - 1):
        if ts[i] - last_fire_ns < cooldown_s * int(1e9): continue
        price = bid[i]
        k = i - sess_start
        at_lo = (price - cum_lo[k]) / PIP <= 1.0
        at_hi = (cum_hi[k] - price) / PIP <= 1.0
        if not (at_lo or at_hi): continue
        feat = extract_features_at(bid, ask, ts, i, 7)
        if np.isnan(feat).any(): continue
        score = float(model.predict(feat.reshape(1, -1))[0])
        if score < tau: continue
        dir_pred = int(feat[30])
        if dir_pred == 0: dir_pred = +1 if at_lo else -1
        signals.append((int(i), dir_pred))
        last_fire_ns = int(ts[i])
    return signals


def cross_veto_signals(ts, primary_signals, secondary_signals, window_min: int = 15):
    """Remove a primary signal if a secondary signal in the opposite direction fired
    within `window_min` minutes before it."""
    sec_by_time = sorted(secondary_signals, key=lambda s: s[0])
    out = []
    win_ns = window_min * 60 * NS
    for (pidx, pside) in primary_signals:
        p_ts = int(ts[pidx])
        veto = False
        for (sidx, sside) in sec_by_time:
            if sside == -pside and 0 <= p_ts - int(ts[sidx]) <= win_ns:
                veto = True; break
        if not veto:
            out.append((pidx, pside))
    return out


def main():
    import post_entry as pe
    print("Training existing entry model (deterministic)…", flush=True)
    model = pe.train_entry_model(offset_s=30)

    rows = []
    for d in DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS

        tf30 = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60)
        fx20 = first_X_direction(ts, bid, ask, s_ns, e_ns, 20)
        fx15 = first_X_direction(ts, bid, ask, s_ns, e_ns, 15)
        ml_sigs = _ml_signals_existing(ts, bid, ask, model)

        # C1
        tr_c1 = run_system(ts, bid, ask, tf30, exit_fn_from_name("ratchet_30_10_20"), dl, "C1")
        # C2
        tr_c2 = run_system(ts, bid, ask, fx20, exit_fn_from_name("trail_R30"), dl, "C2")
        # C3
        tr_c3 = run_system(ts, bid, ask, fx15, exit_fn_from_name("ratchet_30_10_20"), dl, "C3")
        # E1
        tr_e1 = run_system(ts, bid, ask, ml_sigs, exit_fn_from_name("trail_R30"), dl, "E1")
        # F1: C1 + E1 independent
        f1_net = sum(t.pips for t in tr_c1) + sum(t.pips for t in tr_e1)
        f1_trades = len(tr_c1) + len(tr_e1)
        # F2: C3 + E1 independent
        f2_net = sum(t.pips for t in tr_c3) + sum(t.pips for t in tr_e1)
        f2_trades = len(tr_c3) + len(tr_e1)
        # F3: filter tf30 signals by day's 60-min prior net alignment + spread quality;
        #   also run E1 unchanged.
        filtered_tf = []
        for (i, side) in tf30:
            # 60-min prior net
            lo_idx = int(np.searchsorted(ts, int(ts[i]) - 60 * 60 * NS, side="left"))
            if lo_idx >= i: continue
            net60 = (bid[i] - bid[lo_idx]) / PIP
            if (side == +1 and net60 < 10) or (side == -1 and net60 > -10): continue
            # spread quality at i
            spread_pip = (ask[i] - bid[i]) / PIP
            if spread_pip > 0.8: continue
            filtered_tf.append((i, side))
        tr_f3 = run_system(ts, bid, ask, filtered_tf, exit_fn_from_name("ratchet_30_10_20"), dl, "F3-tf")
        f3_net = sum(t.pips for t in tr_f3) + sum(t.pips for t in tr_e1)
        f3_trades = len(tr_f3) + len(tr_e1)
        # F4: cross-veto both ways (within 15-min window)
        tf_vetoed = cross_veto_signals(ts, tf30, ml_sigs)
        ml_vetoed = cross_veto_signals(ts, ml_sigs, tf30)
        tr_f4_tf = run_system(ts, bid, ask, tf_vetoed, exit_fn_from_name("ratchet_30_10_20"), dl, "F4-tf")
        tr_f4_ml = run_system(ts, bid, ask, ml_vetoed, exit_fn_from_name("trail_R30"), dl, "F4-ml")
        f4_net = sum(t.pips for t in tr_f4_tf) + sum(t.pips for t in tr_f4_ml)
        f4_trades = len(tr_f4_tf) + len(tr_f4_ml)

        for name, trades_or_net_tr in [
            ("C1_tf_R30+ratchet",  (sum(t.pips for t in tr_c1), len(tr_c1))),
            ("C2_fx20+trail_R30",  (sum(t.pips for t in tr_c2), len(tr_c2))),
            ("C3_fx15+ratchet",    (sum(t.pips for t in tr_c3), len(tr_c3))),
            ("E1_ML+trail_R30",    (sum(t.pips for t in tr_e1), len(tr_e1))),
            ("F1_C1+E1",           (f1_net, f1_trades)),
            ("F2_C3+E1",           (f2_net, f2_trades)),
            ("F3_C1filt+E1",       (f3_net, f3_trades)),
            ("F4_cross_veto",      (f4_net, f4_trades)),
        ]:
            net, nt = trades_or_net_tr
            rows.append(dict(date=d, system=name, trades=nt, net=round(net, 2)))

    df = pd.DataFrame(rows)
    df.to_csv(RESEARCH_RESULTS / "iter_f_combos.csv", index=False)
    print("\nIter F — combination totals across 5 days:")
    piv = df.pivot_table(index="system", values=["trades", "net"], aggfunc="sum")
    piv = piv.sort_values("net", ascending=False)
    print(piv.to_string())
    print("\nPer-day net by system (ranked by total):")
    piv_day = df.pivot_table(index="date", columns="system", values="net", aggfunc="sum")
    print(piv_day[list(piv.index)].to_string())
    print("\nBaseline tf_R30+trail_R30 = +221.1p (reference); target = +500p.")


if __name__ == "__main__":
    main()
