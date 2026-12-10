"""Second pass on the five-day sample — correct the shortcomings of the first iteration.

Observations from per_day_analysis.py:
  * Trend-follow R=10p K=30min generates hundreds of trades on trend days and loses
    badly to noise (2026-01-23: 347 trades, -246p despite +125p net direction).
  * ML fires are sparse (1-7/day) and barely positive on big-opportunity days.
  * Prior-hour high/low break does NOT identify swing starts (0/10 across all days).
  * Oracle shows 30-192p available per day — the directional moves are real.

Corrections tested here (same five-day sample — no external parameter tuning beyond
the ones the operator left as reference):

  TF1.  Trend-follow with widened trigger & trail: R in {15, 20, 30} pips, K=60 min,
        and a session-opening lockout (wait until 07:30 UTC) to avoid the opening-noise
        storm. Still causal, still one position at a time.

  OR1.  Opening-range breakout: track the 07:00-09:00 UTC range; on a break of either
        extreme, enter in the break direction; exit on a R-pip retrace OR at 18:00 UTC.

  SWING1. Alternative swing precursor detector: a rolling 30-minute net move >= 15p
          and the move's path-efficiency >= 0.6 marks a "developing swing"; enter in
          the dominant direction once both conditions hold for 5 consecutive minutes.

Every approach is evaluated causally (no future information). Results per-day are
reported alongside the oracle ceiling. The question answered is: *does any causal
approach, with no new strategy machinery, get meaningfully closer to the oracle than
the baselines did?*
"""
from __future__ import annotations
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from per_day_analysis import (CACHE_DIR, PIP, NS, SLIP, load_day, uk_window,
                                 oracle_one_pos_long, oracle_one_pos_short,
                                 zigzag_swings)

RESULTS = HERE.parent / "results"


def _session_open_lock(ts, s_ns, delay_min=30):
    return s_ns + delay_min * 60 * NS


def tf_wide(bid, ask, ts, s_ns, e_ns, R_pip: float, K_min: int, lock_min: int = 30):
    """Trend-follow with session-open lockout. Enter after R pips in preceding K min;
    trail-stop at R pips from running peak; close at window end minus 5 min."""
    s_ns_lock = _session_open_lock(ts, s_ns, lock_min)
    m = (ts >= s_ns_lock) & (ts <= e_ns)
    idx = np.where(m)[0]
    if len(idx) < 20: return []
    k_ns = K_min * 60 * NS
    trades = []
    running = None
    for i in idx:
        price = bid[i]
        if running is None:
            lo_idx = int(np.searchsorted(ts, ts[i] - k_ns, side="left"))
            lo_idx = max(lo_idx, int(idx[0]))
            if lo_idx >= i: continue
            lookback_min = bid[lo_idx:i].min()
            lookback_max = bid[lo_idx:i].max()
            if (price - lookback_min) / PIP >= R_pip:
                running = (+1, int(i), float(ask[i]), float(bid[i]))
            elif (lookback_max - price) / PIP >= R_pip:
                running = (-1, int(i), float(bid[i]), float(bid[i]))
        else:
            side, e_idx, entry_px, peak = running
            cur = bid[i]
            if side == +1:
                peak = max(peak, cur); draw = (peak - cur) / PIP
                if draw >= R_pip or ts[i] >= e_ns - int(5 * 60 * NS):
                    pips = (cur - entry_px) / PIP - SLIP
                    trades.append(dict(system=f"tf_R{int(R_pip)}_K{K_min}", side="LONG",
                                        entry_ns=int(ts[e_idx]), entry_px=entry_px,
                                        exit_ns=int(ts[i]), exit_px=float(cur),
                                        pips=round(pips, 2),
                                        reason="trail" if draw >= R_pip else "deadline"))
                    running = None
                else:
                    running = (side, e_idx, entry_px, peak)
            else:
                peak = min(peak, cur); draw = (cur - peak) / PIP
                if draw >= R_pip or ts[i] >= e_ns - int(5 * 60 * NS):
                    exit_ask = float(ask[i])
                    pips = (entry_px - exit_ask) / PIP - SLIP
                    trades.append(dict(system=f"tf_R{int(R_pip)}_K{K_min}", side="SHORT",
                                        entry_ns=int(ts[e_idx]), entry_px=entry_px,
                                        exit_ns=int(ts[i]), exit_px=exit_ask,
                                        pips=round(pips, 2),
                                        reason="trail" if draw >= R_pip else "deadline"))
                    running = None
                else:
                    running = (side, e_idx, entry_px, peak)
    # Close open position at window end
    if running is not None:
        side, e_idx, entry_px, _ = running
        last_i = int(idx[-1])
        if side == +1:
            pips = (bid[last_i] - entry_px) / PIP - SLIP
            trades.append(dict(system=f"tf_R{int(R_pip)}_K{K_min}", side="LONG",
                                entry_ns=int(ts[e_idx]), entry_px=entry_px,
                                exit_ns=int(ts[last_i]), exit_px=float(bid[last_i]),
                                pips=round(pips, 2), reason="window-end"))
        else:
            pips = (entry_px - ask[last_i]) / PIP - SLIP
            trades.append(dict(system=f"tf_R{int(R_pip)}_K{K_min}", side="SHORT",
                                entry_ns=int(ts[e_idx]), entry_px=entry_px,
                                exit_ns=int(ts[last_i]), exit_px=float(ask[last_i]),
                                pips=round(pips, 2), reason="window-end"))
    return trades


def opening_range_breakout(bid, ask, ts, date: str, exit_r_pip: float = 15):
    """07:00-09:00 UTC opening range; break of extremes triggers an entry; trail R-pip stop;
    deadline 18:00 UTC."""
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
    running = None
    for i in idx_tr:
        price = bid[i]
        if running is None:
            if price > or_hi + 0.5 * PIP:
                running = (+1, int(i), float(ask[i]), float(bid[i]))
            elif price < or_lo - 0.5 * PIP:
                running = (-1, int(i), float(bid[i]), float(bid[i]))
        else:
            side, e_idx, entry_px, peak = running
            cur = bid[i]
            if side == +1:
                peak = max(peak, cur); draw = (peak - cur) / PIP
                if draw >= exit_r_pip or ts[i] >= end_ns - int(5 * 60 * NS):
                    pips = (cur - entry_px) / PIP - SLIP
                    trades.append(dict(system=f"OR_R{int(exit_r_pip)}", side="LONG",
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
                    trades.append(dict(system=f"OR_R{int(exit_r_pip)}", side="SHORT",
                                        entry_ns=int(ts[e_idx]), entry_px=entry_px,
                                        exit_ns=int(ts[i]), exit_px=exit_ask,
                                        pips=round(pips, 2),
                                        reason="trail" if draw >= exit_r_pip else "deadline"))
                    running = None
    return trades


def developing_swing_detector(bid, ask, ts, s_ns, e_ns, net_pip=15.0, pe_min=0.6,
                                hold_min=5, exit_r_pip=15):
    """Fires when rolling 30-min net move >= 15p AND path-efficiency >= 0.6 persists
    for 5 consecutive minutes. Enter in the direction of the net move; trail-stop at R pips."""
    s_ns_lock = _session_open_lock(ts, s_ns, 30)
    m = (ts >= s_ns_lock) & (ts <= e_ns)
    idx = np.where(m)[0]
    if len(idx) < 20: return []
    win_ns = 30 * 60 * NS
    trades = []
    running = None
    consec_min_up = 0; consec_min_down = 0
    last_min_ns = -1
    for i in idx:
        cur_min = ts[i] // (60 * NS)
        if cur_min == last_min_ns: continue
        last_min_ns = cur_min
        lo_idx = int(np.searchsorted(ts, ts[i] - win_ns, side="left"))
        if lo_idx >= i: continue
        b_lb = bid[lo_idx:i]
        net = (bid[i] - b_lb[0]) / PIP
        path = float(np.abs(np.diff(b_lb)).sum()) / PIP + 1e-9
        pe = abs(net) / path
        if pe >= pe_min and net >= net_pip:
            consec_min_up += 1; consec_min_down = 0
            if consec_min_up >= hold_min and running is None:
                running = (+1, int(i), float(ask[i]), float(bid[i]))
        elif pe >= pe_min and net <= -net_pip:
            consec_min_down += 1; consec_min_up = 0
            if consec_min_down >= hold_min and running is None:
                running = (-1, int(i), float(bid[i]), float(bid[i]))
        else:
            consec_min_up = 0; consec_min_down = 0
        if running is not None:
            side, e_idx, entry_px, peak = running
            cur = bid[i]
            if side == +1:
                peak = max(peak, cur); draw = (peak - cur) / PIP
                if draw >= exit_r_pip or ts[i] >= e_ns - int(5 * 60 * NS):
                    pips = (cur - entry_px) / PIP - SLIP
                    trades.append(dict(system="swing_detector", side="LONG",
                                        entry_ns=int(ts[e_idx]), entry_px=entry_px,
                                        exit_ns=int(ts[i]), exit_px=float(cur),
                                        pips=round(pips, 2),
                                        reason="trail" if draw >= exit_r_pip else "deadline"))
                    running = None; consec_min_up = consec_min_down = 0
                else:
                    running = (side, e_idx, entry_px, peak)
            else:
                peak = min(peak, cur); draw = (cur - peak) / PIP
                if draw >= exit_r_pip or ts[i] >= e_ns - int(5 * 60 * NS):
                    exit_ask = float(ask[i])
                    pips = (entry_px - exit_ask) / PIP - SLIP
                    trades.append(dict(system="swing_detector", side="SHORT",
                                        entry_ns=int(ts[e_idx]), entry_px=entry_px,
                                        exit_ns=int(ts[i]), exit_px=exit_ask,
                                        pips=round(pips, 2),
                                        reason="trail" if draw >= exit_r_pip else "deadline"))
                    running = None; consec_min_up = consec_min_down = 0
    return trades


def main():
    picked = pd.read_csv(RESULTS / "picked_days.csv")
    dates = picked.date.astype(str).tolist()

    rows = []
    configs = [("tf_R15", lambda b, a, t, s, e: tf_wide(b, a, t, s, e, 15, 60, 30)),
                ("tf_R20", lambda b, a, t, s, e: tf_wide(b, a, t, s, e, 20, 60, 30)),
                ("tf_R30", lambda b, a, t, s, e: tf_wide(b, a, t, s, e, 30, 60, 30)),
                ("OR_R15", lambda b, a, t, s, e, d=None: opening_range_breakout(b, a, t, "<date>", 15)),
                ("OR_R20", lambda b, a, t, s, e, d=None: opening_range_breakout(b, a, t, "<date>", 20)),
                ("swing_det", lambda b, a, t, s, e: developing_swing_detector(b, a, t, s, e,
                                                                                  15, 0.6, 5, 15))]
    print(f"{'date':12s} {'system':12s} {'trades':>7s} {'net':>8s} {'wins':>6s} {'losses':>7s}")
    per_day_results: list[dict] = []
    for d in dates:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20)
        # oracle recap
        orc_long = oracle_one_pos_long(bid, ask, ts, s_ns, e_ns)
        orc_short = oracle_one_pos_short(bid, ask, ts, s_ns, e_ns)
        orc_best = max((orc_long or {}).get("pips", -1e9), (orc_short or {}).get("pips", -1e9))
        day_trades: dict[str, list] = {}
        # TFs
        for name, Rp in (("tf_R15", 15), ("tf_R20", 20), ("tf_R30", 30)):
            day_trades[name] = tf_wide(bid, ask, ts, s_ns, e_ns, Rp, 60, 30)
        # Opening range
        day_trades["OR_R15"] = opening_range_breakout(bid, ask, ts, d, 15)
        day_trades["OR_R20"] = opening_range_breakout(bid, ask, ts, d, 20)
        # Developing swing detector
        day_trades["swing_det"] = developing_swing_detector(bid, ask, ts, s_ns, e_ns)

        for name, trs in day_trades.items():
            net = sum(float(t["pips"]) for t in trs)
            wins = sum(1 for t in trs if t["pips"] > 0)
            losses = sum(1 for t in trs if t["pips"] < 0)
            rows.append(dict(date=d, system=name, oracle=round(orc_best, 1),
                              trades=len(trs), net=round(net, 2), wins=wins, losses=losses))
            print(f"{d:12s} {name:12s} {len(trs):7d} {net:+7.1f}p {wins:>6d} {losses:>7d}")
        per_day_results.append({"date": d, "oracle": orc_best, **{n: day_trades[n] for n in day_trades}})

    summary = pd.DataFrame(rows)
    summary.to_csv(RESULTS / "iterate_results.csv", index=False)
    print(f"\nWrote {RESULTS / 'iterate_results.csv'}")

    # Pivot: per-system totals
    piv = summary.pivot_table(index="system", values=["trades", "net", "wins", "losses"],
                                aggfunc="sum")
    print("\nPer-system totals across the 5 days:")
    print(piv.to_string())


if __name__ == "__main__":
    main()
