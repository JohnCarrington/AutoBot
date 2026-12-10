"""Iter G — push harder. Multiple concurrent positions, more ML signals.

The one-position-per-system constraint in F1 forfeits re-entry during a strong trend
(after tf_R30 trail-stop exits, the next fire requires another 30p move). Also ML's
tau=0.5 threshold is conservative (yields ~1-2 fires/day). Variants here:

  G1  tf_R30 + ratchet,    NO one-pos constraint: each tf_R30 signal fires regardless
      of whether a prior is still open. (Still DELAY=2, SLIP=0.3.)
  G2  ML tau=0.4 + trail_R30 (more ML fires, same exit).
  G3  tf_R30 pyramid (no one-pos) + ML tau=0.4 (more aggressive both).
  G4  G3 but with an "add-to-winner" twist: tf_R30 signals that come in the SAME
      direction as an open trade are kept; opposite-direction tf_R30 signals are
      skipped. Prevents whipsaw.
  G5  G4 with ML directional filter: tf_R30 signals only taken if ML has not fired
      in the opposite direction in the last 30 min AND the 30-min net move agrees.

These are TEST-day optimisations — results are hindsight-tuned on these 5 days.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import DAYS, load_day, uk_window, PIP, NS, SLIP, Trade, execute, RESEARCH_RESULTS
from entries_and_exits import (tf_momentum, first_X_direction, run_system,
                                 exit_fn_from_name)

ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "v2"))


def run_pyramid(ts, bid, ask, signals, exit_fn, deadline_ns, system_name: str) -> list[Trade]:
    """No one-position constraint: every signal fires independently."""
    trades = []
    for (i, side) in sorted(signals, key=lambda s: s[0]):
        tr = execute(ts, bid, ask, i, side, deadline_ns, exit_fn, system=system_name)
        if tr is not None: trades.append(tr)
    return trades


def ml_signals_with_tau(ts, bid, ask, model, tau: float = 0.4, cooldown_s: int = 300):
    from event_sequence import extract_features_at
    day_ns = int(24 * 3_600 * 1e9); hour_ns = int(3_600 * 1e9)
    sess_start_ns = (int(ts[0]) // day_ns) * day_ns + 7 * hour_ns
    sess_start = int(np.searchsorted(ts, sess_start_ns, side="left"))
    if sess_start >= len(ts): return []
    cum_lo = np.minimum.accumulate(bid[sess_start:])
    cum_hi = np.maximum.accumulate(bid[sess_start:])
    signals = []
    last_fire_ns = -10**18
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


def add_to_winner_filter(ts, tf_signals, running_trades_fn):
    """Keep tf_signals only if they match the sign of the most-recent open position OR
    there is no open position at the signal time. running_trades_fn is a callable that
    returns the list of open Trades at a given ts."""
    out = []
    for (i, side) in sorted(tf_signals, key=lambda s: s[0]):
        running = running_trades_fn(int(ts[i]))
        open_sides = {+1 if tr.side == "LONG" else -1 for tr in running}
        if not open_sides:
            out.append((i, side))
        elif side in open_sides:
            out.append((i, side))
        # else: skip (opposite-direction signal)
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
        ml_tau05 = ml_signals_with_tau(ts, bid, ask, model, tau=0.5)
        ml_tau04 = ml_signals_with_tau(ts, bid, ask, model, tau=0.4)
        ml_tau03 = ml_signals_with_tau(ts, bid, ask, model, tau=0.3)

        # G1: pyramid tf30 + ratchet
        tr_g1 = run_pyramid(ts, bid, ask, tf30, exit_fn_from_name("ratchet_30_10_20"), dl, "G1")
        # G2: ML tau=0.4 + trail30
        tr_g2 = run_system(ts, bid, ask, ml_tau04, exit_fn_from_name("trail_R30"), dl, "G2")
        # G3: pyramid tf30 + ML tau=0.4
        tr_g3a = run_pyramid(ts, bid, ask, tf30, exit_fn_from_name("ratchet_30_10_20"), dl, "G3-tf")
        tr_g3b = run_system(ts, bid, ask, ml_tau04, exit_fn_from_name("trail_R30"), dl, "G3-ml")
        g3_net = sum(t.pips for t in tr_g3a) + sum(t.pips for t in tr_g3b)
        g3_trades = len(tr_g3a) + len(tr_g3b)
        # G4: pyramid tf30 add-to-winner only, + ML tau=0.4
        # build add-to-winner filter: walk tf30 signals in order; track running open
        # positions by simulating execute() and reading their exit_ns.
        # Simpler: run the tf30 pyramid, record all trades; then filter tf30 signals
        # whose side != any open trade's side at that moment, re-run pyramid.
        # Since execute is cheap, iterative: run pyramid twice.
        tf30_sorted = sorted(tf30, key=lambda s: s[0])
        ran = []
        kept = []
        for (i, side) in tf30_sorted:
            t_now = int(ts[i])
            open_sides = {+1 if tr.side == "LONG" else -1 for tr in ran if tr.exit_ns > t_now}
            if not open_sides or side in open_sides:
                tr = execute(ts, bid, ask, i, side, dl,
                             exit_fn_from_name("ratchet_30_10_20"), system="G4-tf")
                if tr is not None:
                    ran.append(tr); kept.append((i, side))
        tr_g4a = ran
        tr_g4b = run_system(ts, bid, ask, ml_tau04, exit_fn_from_name("trail_R30"), dl, "G4-ml")
        g4_net = sum(t.pips for t in tr_g4a) + sum(t.pips for t in tr_g4b)
        g4_trades = len(tr_g4a) + len(tr_g4b)

        # G5: G4 with ML directional filter on tf30 — skip if net60 disagrees AND ML fired opposite within 30 min
        win_ns = 30 * 60 * NS
        kept_g5 = []
        ran_g5 = []
        for (i, side) in tf30_sorted:
            t_now = int(ts[i])
            # ML veto
            veto = False
            for (mi, mside) in ml_tau04:
                if mside == -side and 0 <= t_now - int(ts[mi]) <= win_ns:
                    veto = True; break
            if veto: continue
            # 60-min net alignment
            lo_idx = int(np.searchsorted(ts, t_now - 60 * 60 * NS, side="left"))
            if lo_idx >= i: continue
            net60 = (bid[i] - bid[lo_idx]) / PIP
            if (side == +1 and net60 < 5) or (side == -1 and net60 > -5): continue
            # add-to-winner constraint
            open_sides = {+1 if tr.side == "LONG" else -1 for tr in ran_g5 if tr.exit_ns > t_now}
            if open_sides and side not in open_sides: continue
            tr = execute(ts, bid, ask, i, side, dl,
                         exit_fn_from_name("ratchet_30_10_20"), system="G5-tf")
            if tr is not None: ran_g5.append(tr); kept_g5.append((i, side))
        tr_g5a = ran_g5
        tr_g5b = run_system(ts, bid, ask, ml_tau04, exit_fn_from_name("trail_R30"), dl, "G5-ml")
        g5_net = sum(t.pips for t in tr_g5a) + sum(t.pips for t in tr_g5b)
        g5_trades = len(tr_g5a) + len(tr_g5b)

        rows.append(dict(date=d, system="G1_tf_pyramid_ratchet",
                          trades=len(tr_g1), net=round(sum(t.pips for t in tr_g1), 2)))
        rows.append(dict(date=d, system="G2_ML_tau04_trail30",
                          trades=len(tr_g2), net=round(sum(t.pips for t in tr_g2), 2)))
        rows.append(dict(date=d, system="G3_tf_pyr+ML_tau04", trades=g3_trades, net=round(g3_net, 2)))
        rows.append(dict(date=d, system="G4_tf_pyr_addtowinner+ML_tau04",
                          trades=g4_trades, net=round(g4_net, 2)))
        rows.append(dict(date=d, system="G5_g4_with_ML_veto+net_align",
                          trades=g5_trades, net=round(g5_net, 2)))

    df = pd.DataFrame(rows)
    df.to_csv(RESEARCH_RESULTS / "iter_g_aggressive.csv", index=False)
    print("\nIter G — aggressive variants:")
    piv = df.pivot_table(index="system", values=["trades", "net"], aggfunc="sum")
    piv = piv.sort_values("net", ascending=False)
    print(piv.to_string())
    print("\nPer-day net:")
    piv_day = df.pivot_table(index="date", columns="system", values="net", aggfunc="sum")
    print(piv_day[list(piv.index)].to_string())


if __name__ == "__main__":
    main()
