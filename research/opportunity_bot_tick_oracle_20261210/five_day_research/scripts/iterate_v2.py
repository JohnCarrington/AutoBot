"""Third iteration — correct the shortcomings observed in iterate_approaches.py.

Observations from pass 2:
  * tf_R30 (30p threshold + 60min lookback + 30min session lockout) is net +193.8p
    across the 5 days with just 12 trades — the first causal rule that isn't drowned
    by false signals. It is also the only rule that reliably stays out of chop (0 trades
    on 2025-08-15).
  * OR breakout spams hundreds of trades per day. The "once per direction per day"
    constraint has to be added — a single break of OR high is a REAL signal, not a
    tick-by-tick re-entry opportunity.
  * The swing_det path-efficiency filter is too tight at (15p + pe>=0.6 + 5 consecutive
    minutes); it never fires in the five-day sample.
  * ML fires once per day on big-trend days and often in the wrong direction. Need to
    look at WHAT it is seeing.

Corrections tested:

  OR_once   Opening range breakout, MAX 1 ENTRY PER SIDE PER DAY. Trail-stop 15 or 20p.
  first_X   First X-pip one-way move of the session (counted from 08:00 UTC = post-lockout).
            After the first X-pip move, enter in that direction with a trail-stop at X pips.
            X in {20, 30}. Still fires only once per direction per day.
  ML_report ML fires with alignment to the day's eventual direction — diagnostic.

No new strategy parameters. Reuses the trail-stop + 18:00 UTC deadline previously defined.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from per_day_analysis import (PIP, NS, SLIP, load_day, uk_window,
                                 oracle_one_pos_long, oracle_one_pos_short, ml_trades)

RESULTS = HERE.parent / "results"


def opening_range_once(bid, ask, ts, date: str, exit_r_pip: float = 20):
    """07:00-09:00 UTC range; first break of either extreme fires once; trail-stop R pips;
    then eligible again on break of OPPOSITE extreme (but still only once per side per day).
    """
    s_ns = int(pd.Timestamp(f"{date} 07:00", tz="UTC").value)
    or_end_ns = int(pd.Timestamp(f"{date} 09:00", tz="UTC").value)
    end_ns = int(pd.Timestamp(f"{date} 18:00", tz="UTC").value)
    m_or = (ts >= s_ns) & (ts <= or_end_ns)
    if not m_or.any(): return []
    or_hi = bid[m_or].max(); or_lo = bid[m_or].min()
    m_tr = (ts > or_end_ns) & (ts <= end_ns)
    idx_tr = np.where(m_tr)[0]
    if len(idx_tr) < 20: return []
    trades = []
    long_taken = False; short_taken = False
    running = None
    for i in idx_tr:
        price = bid[i]
        if running is None:
            if not long_taken and price > or_hi + 0.5 * PIP:
                running = (+1, int(i), float(ask[i]), float(bid[i])); long_taken = True
            elif not short_taken and price < or_lo - 0.5 * PIP:
                running = (-1, int(i), float(bid[i]), float(bid[i])); short_taken = True
        else:
            side, e_idx, entry_px, peak = running
            cur = bid[i]
            if side == +1:
                peak = max(peak, cur); draw = (peak - cur) / PIP
                if draw >= exit_r_pip or ts[i] >= end_ns - int(5 * 60 * NS):
                    pips = (cur - entry_px) / PIP - SLIP
                    trades.append(dict(system=f"OR_once_R{int(exit_r_pip)}", side="LONG",
                                       entry_ns=int(ts[e_idx]), entry_px=entry_px,
                                       exit_ns=int(ts[i]), exit_px=float(cur),
                                       pips=round(pips, 2),
                                       reason="trail" if draw >= exit_r_pip else "deadline"))
                    running = None
                else:
                    running = (side, e_idx, entry_px, peak)
            else:
                peak = min(peak, cur); draw = (cur - peak) / PIP
                if draw >= exit_r_pip or ts[i] >= end_ns - int(5 * 60 * NS):
                    exit_ask = float(ask[i])
                    pips = (entry_px - exit_ask) / PIP - SLIP
                    trades.append(dict(system=f"OR_once_R{int(exit_r_pip)}", side="SHORT",
                                       entry_ns=int(ts[e_idx]), entry_px=entry_px,
                                       exit_ns=int(ts[i]), exit_px=exit_ask,
                                       pips=round(pips, 2),
                                       reason="trail" if draw >= exit_r_pip else "deadline"))
                    running = None
    # Close any open position at window end
    if running is not None:
        side, e_idx, entry_px, _ = running
        last_i = int(idx_tr[-1])
        if side == +1:
            pips = (bid[last_i] - entry_px) / PIP - SLIP
            trades.append(dict(system=f"OR_once_R{int(exit_r_pip)}", side="LONG",
                               entry_ns=int(ts[e_idx]), entry_px=entry_px,
                               exit_ns=int(ts[last_i]), exit_px=float(bid[last_i]),
                               pips=round(pips, 2), reason="window-end"))
        else:
            pips = (entry_px - ask[last_i]) / PIP - SLIP
            trades.append(dict(system=f"OR_once_R{int(exit_r_pip)}", side="SHORT",
                               entry_ns=int(ts[e_idx]), entry_px=entry_px,
                               exit_ns=int(ts[last_i]), exit_px=float(ask[last_i]),
                               pips=round(pips, 2), reason="window-end"))
    return trades


def first_X_move(bid, ask, ts, s_ns, e_ns, X_pip: float = 20):
    """Enter in the direction of the FIRST X-pip one-way move of the session (defined
    as the first time price moves X pips from the running extreme in either direction).
    Trail-stop R = X pips. Max 1 entry per direction per day."""
    s_ns_lock = s_ns + 30 * 60 * NS   # 30-min lockout
    m = (ts >= s_ns_lock) & (ts <= e_ns)
    idx = np.where(m)[0]
    if len(idx) < 20: return []
    sess_lo = float(bid[idx[0]]); sess_hi = float(bid[idx[0]])
    trades = []
    long_taken = False; short_taken = False
    running = None
    for i in idx:
        cur = bid[i]
        if cur < sess_lo: sess_lo = cur
        if cur > sess_hi: sess_hi = cur
        if running is None:
            if not long_taken and (cur - sess_lo) / PIP >= X_pip:
                running = (+1, int(i), float(ask[i]), float(bid[i])); long_taken = True
            elif not short_taken and (sess_hi - cur) / PIP >= X_pip:
                running = (-1, int(i), float(bid[i]), float(bid[i])); short_taken = True
        else:
            side, e_idx, entry_px, peak = running
            if side == +1:
                peak = max(peak, cur); draw = (peak - cur) / PIP
                if draw >= X_pip or ts[i] >= e_ns - int(5 * 60 * NS):
                    pips = (cur - entry_px) / PIP - SLIP
                    trades.append(dict(system=f"first_X_{int(X_pip)}", side="LONG",
                                       entry_ns=int(ts[e_idx]), entry_px=entry_px,
                                       exit_ns=int(ts[i]), exit_px=float(cur),
                                       pips=round(pips, 2),
                                       reason="trail" if draw >= X_pip else "deadline"))
                    running = None
                else:
                    running = (side, e_idx, entry_px, peak)
            else:
                peak = min(peak, cur); draw = (cur - peak) / PIP
                if draw >= X_pip or ts[i] >= e_ns - int(5 * 60 * NS):
                    exit_ask = float(ask[i])
                    pips = (entry_px - exit_ask) / PIP - SLIP
                    trades.append(dict(system=f"first_X_{int(X_pip)}", side="SHORT",
                                       entry_ns=int(ts[e_idx]), entry_px=entry_px,
                                       exit_ns=int(ts[i]), exit_px=exit_ask,
                                       pips=round(pips, 2),
                                       reason="trail" if draw >= X_pip else "deadline"))
                    running = None
    return trades


def ml_direction_report(bid, ask, ts, date: str, model) -> dict:
    """Per-day ML diagnostic: for each fire, record predicted direction and the day's
    eventual close-vs-session-open direction. Does ML predict the day's trend?"""
    s_ns, e_ns = uk_window(date, 6, 20)
    sess_open = int(np.searchsorted(ts, s_ns, side="left"))
    sess_end = int(np.searchsorted(ts, e_ns, side="left")) - 1
    day_dir = +1 if bid[sess_end] > bid[sess_open] else -1
    trades = ml_trades(date, ts, bid, ask, model, target_pips=20.0)
    aligned = sum(1 for t in trades if
                  (t["side"] == "LONG" and day_dir == +1) or
                  (t["side"] == "SHORT" and day_dir == -1))
    return {"date": date, "day_direction": "UP" if day_dir == +1 else "DOWN",
            "ml_fires": len(trades), "aligned_with_day": aligned,
            "day_pips_net_eod": round((bid[sess_end] - bid[sess_open]) / PIP, 1)}


def main():
    picked = pd.read_csv(RESULTS / "picked_days.csv")
    dates = picked.date.astype(str).tolist()

    import post_entry as pe
    print("Training ML entry model (deterministic)…", flush=True)
    model = pe.train_entry_model(offset_s=30)

    rows = []
    ml_diag = []
    print(f"{'date':12s} {'system':14s} {'trades':>6s} {'net':>8s} {'wins':>5s} {'losses':>7s}")
    for d in dates:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20)
        orc_long = oracle_one_pos_long(bid, ask, ts, s_ns, e_ns)
        orc_short = oracle_one_pos_short(bid, ask, ts, s_ns, e_ns)
        orc_best = max((orc_long or {}).get("pips", -1e9), (orc_short or {}).get("pips", -1e9))

        day_trades = {
            "OR_once_R15":  opening_range_once(bid, ask, ts, d, 15),
            "OR_once_R20":  opening_range_once(bid, ask, ts, d, 20),
            "first_X_20":   first_X_move(bid, ask, ts, s_ns, e_ns, 20),
            "first_X_30":   first_X_move(bid, ask, ts, s_ns, e_ns, 30),
        }
        for name, trs in day_trades.items():
            net = sum(float(t["pips"]) for t in trs)
            w = sum(1 for t in trs if t["pips"] > 0); l = sum(1 for t in trs if t["pips"] < 0)
            rows.append(dict(date=d, system=name, oracle=round(orc_best, 1),
                              trades=len(trs), net=round(net, 2), wins=w, losses=l))
            print(f"{d:12s} {name:14s} {len(trs):6d} {net:+7.1f}p {w:>5d} {l:>7d}")
        ml_diag.append(ml_direction_report(bid, ask, ts, d, model))

    summary = pd.DataFrame(rows)
    summary.to_csv(RESULTS / "iterate_v2_results.csv", index=False)

    print("\nPer-system totals across the 5 days:")
    piv = summary.pivot_table(index="system", values=["trades", "net", "wins", "losses"],
                              aggfunc="sum")
    print(piv.to_string())

    ml_df = pd.DataFrame(ml_diag)
    ml_df.to_csv(RESULTS / "ml_direction_report.csv", index=False)
    print("\nML diagnostic (direction alignment with each day's eventual close):")
    print(ml_df.to_string(index=False))


if __name__ == "__main__":
    main()
