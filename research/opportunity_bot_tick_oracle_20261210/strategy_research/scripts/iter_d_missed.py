"""Iter D — missed-moves diagnosis per day.

For each day, enumerate the 20p+ directional swings (zig-zag) and determine which were
CAUGHT by tf_R30+trail_R30 and which were MISSED. For each missed swing, look at the
30-minute pre-swing window for observable precursors:
  prior_hour_hi_break   - price > max(bid[t-60m:t]) + 1p at start of swing
  prior_hour_lo_break   - price < min(bid[t-60m:t]) - 1p
  session_hi_test       - price within 2p of running session high (potential reversal)
  session_lo_test       - price within 2p of running session low (potential reversal)
  rapid_30min_move      - net 30-min change already >= 15p in the swing direction
  v_shape_pullback      - previous swing (opposite direction) completed within last 60 min
  round_number_touch    - price within 5p of a round half-handle (x.x500 or x.x000)

Report per-day: swings count, caught, missed, and precursor hit rate per missed swing.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import DAYS, load_day, uk_window, PIP, NS, RESEARCH_RESULTS
from entries_and_exits import tf_momentum, run_system, trail_stop

sys.path.insert(0, str(HERE.parent.parent / "five_day_research" / "scripts"))
from per_day_analysis import zigzag_swings


def swing_captured_by(trades, swing) -> bool:
    """Returns True if a trade covers at least 30% of the swing's time AND pip magnitude
    AND its side matches the swing direction."""
    s_st, s_et = swing["start_ns"], swing["end_ns"]
    s_dir = swing["dir"]; s_pips = abs(swing["pips"])
    for tr in trades:
        if tr.side == "LONG" and s_dir != +1: continue
        if tr.side == "SHORT" and s_dir != -1: continue
        tr_st, tr_et = tr.entry_ns, tr.exit_ns
        # overlap time
        overlap = max(0, min(s_et, tr_et) - max(s_st, tr_st))
        if overlap <= 0: continue
        time_ratio = overlap / max(1, s_et - s_st)
        if time_ratio >= 0.3 and tr.pips >= 0.25 * s_pips:
            return True
    return False


def precursor_signals(ts, bid, ask, swing) -> dict:
    s_t = swing["start_ns"]
    s_dir = swing["dir"]
    # 30-min before swing start
    look_30_ns = s_t - 30 * 60 * NS
    look_60_ns = s_t - 60 * 60 * NS
    i_now = int(np.searchsorted(ts, s_t, side="left"))
    i_30  = int(np.searchsorted(ts, look_30_ns, side="left"))
    i_60  = int(np.searchsorted(ts, look_60_ns, side="left"))
    if i_now <= i_60 + 10: return {"insufficient_history": True}
    b_now = float(bid[i_now - 1])
    b_60 = float(bid[i_60:i_now - 1].max())
    b_60_lo = float(bid[i_60:i_now - 1].min())
    net_30 = (b_now - float(bid[i_30])) / PIP
    sess_i = int(np.searchsorted(ts, int(pd.Timestamp(
        pd.Timestamp(s_t, unit="ns").strftime("%Y-%m-%d 06:00"), tz="Europe/London"
    ).value), side="left"))
    sess_hi = float(bid[sess_i:i_now - 1].max()); sess_lo = float(bid[sess_i:i_now - 1].min())
    # round number ends in .x500 or .x000
    r5 = round(b_now * 100000) / 100000.0
    nearest_hr = round(b_now * 2000) / 2000.0   # half-pip is too close, use half-figure 0.0050
    rn_dist = abs(b_now - round(b_now * 200) / 200.0) / PIP   # distance to x.xx50 or x.xx00 level (every 5 pips)
    return {
        "prior_hour_hi_break": bool(b_now >= b_60 - 1 * PIP),
        "prior_hour_lo_break": bool(b_now <= b_60_lo + 1 * PIP),
        "session_hi_test":     bool((sess_hi - b_now) / PIP <= 2),
        "session_lo_test":     bool((b_now - sess_lo) / PIP <= 2),
        "net_30min_in_dir_15": bool((s_dir == +1 and net_30 >= 15) or (s_dir == -1 and net_30 <= -15)),
        "round_number_touch_5p": bool(rn_dist <= 5),
    }


def main():
    rows = []
    for d in DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20)
        dl = e_ns - 5 * 60 * NS
        swings = zigzag_swings(bid, ts, s_ns, e_ns, 20.0)
        entries = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60)
        trades = run_system(ts, bid, ask, entries, trail_stop(30), dl, "tf_R30+trail30")
        print(f"\n=== {d} ===  swings={len(swings)}  trades={len(trades)}")
        for i, sw in enumerate(swings):
            caught = swing_captured_by(trades, sw)
            prec = precursor_signals(ts, bid, ask, sw)
            label = "CAUGHT" if caught else "MISSED"
            print(f"  {label}  swing#{i+1}: dir={'+' if sw['dir']==+1 else '-'}{int(abs(sw['pips']))}p "
                  f"start={pd.Timestamp(sw['start_ns'], unit='ns').strftime('%H:%M')}"
                  f"  end={pd.Timestamp(sw['end_ns'], unit='ns').strftime('%H:%M')}"
                  f"  precursors: "
                  f"HiBrk={'Y' if prec.get('prior_hour_hi_break') else '-'} "
                  f"LoBrk={'Y' if prec.get('prior_hour_lo_break') else '-'} "
                  f"SHi={'Y' if prec.get('session_hi_test') else '-'} "
                  f"SLo={'Y' if prec.get('session_lo_test') else '-'} "
                  f"Net30={'Y' if prec.get('net_30min_in_dir_15') else '-'} "
                  f"RN={'Y' if prec.get('round_number_touch_5p') else '-'}")
            rows.append(dict(date=d, swing_idx=i + 1,
                              swing_dir=sw['dir'], swing_pips=round(abs(sw['pips']), 1),
                              swing_start=pd.Timestamp(sw['start_ns'], unit='ns').strftime("%H:%M"),
                              swing_end=pd.Timestamp(sw['end_ns'], unit='ns').strftime("%H:%M"),
                              caught=caught, **prec))
    df = pd.DataFrame(rows)
    df.to_csv(RESEARCH_RESULTS / "iter_d_missed_swings.csv", index=False)
    print("\n=== Summary ===")
    print(f"Total swings across 5 days: {len(df)}")
    print(f"Caught by tf_R30+trail30: {int(df.caught.sum())}")
    print(f"Missed: {int((~df.caught).sum())}")
    missed = df[~df.caught]
    if len(missed):
        for col in ("prior_hour_hi_break", "prior_hour_lo_break", "session_hi_test",
                    "session_lo_test", "net_30min_in_dir_15", "round_number_touch_5p"):
            rate = missed[col].mean() if col in missed.columns else float('nan')
            print(f"  missed-swing precursor rate — {col}: {rate:.2%}")
    print(f"\nMissed pips total: {missed.swing_pips.sum():.1f}")
    print(f"Caught pips total: {df[df.caught].swing_pips.sum():.1f}")


if __name__ == "__main__":
    main()
