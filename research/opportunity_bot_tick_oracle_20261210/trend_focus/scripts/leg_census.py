"""Phase A — leg census and strategy coverage audit.

For every ≥20p zig-zag leg across the 10 research days:
  leg_ns (start), leg_end_ns, direction, total_pips
  realistic earliest entry: first tick where leg direction is "apparent" —
    we use the point where price has moved 5p from the leg-start extreme
  entry_to_peak_pips: max extension from realistic entry
  entry_mae_pips: max adverse from realistic entry (first 5 min)
  exhaustion_ns: tick where leg peak is reached (= leg_end for zig-zag)
  achievable_exit_pips: peak_pips - 3p (realistic exit after exhaustion recognised)

Strategy coverage: for each strategy (M, SEF, CB_pre, LSR) record whether
any raw signal fired within ±15 min of leg start in matching direction.

Writes:
  results/leg_census.csv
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
from exp_F_original_ml import zigzag_legs
from session_extreme_fakeout import session_extreme_fakeout_signals
from compression_breakout_multi import compression_breakout_multi_signals
from local_swing_reversal import local_swing_reversal_signals

RESULTS = HERE.parent / "results"

SEF_CFG = dict(retreat_pip=8, watch_min=10, warmup_min=60, cooldown_s=1800, min_room_pip=15)
CBPRE_CFG = dict(compress_min=10, compress_rng_pip=8, break_pip=3, break_gap_min=3,
                  cooldown_s=600, hours_start_a=5, hours_end_a=7,
                  hours_start_b=5, hours_end_b=5)
LSR_CFG = dict(compress_min=30, compress_rng_pip=15, retreat_pip=4,
                watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
                hours_start=7, hours_end=18)


def session_slot(ns):
    h = pd.Timestamp(ns, unit="ns", tz="UTC").hour
    if h < 7: return "pre_London_5-7"
    if h < 11: return "London_morning_7-11"
    if h < 13: return "overlap_11-13"
    if h < 16: return "NY_13-16"
    return "late_NY_16-18"


def earliest_recognisable_entry(bid, ts, i_start, side, confirm_pip=5.0):
    """First tick after leg_start where price has moved confirm_pip in leg
    direction (crude realistic-entry proxy)."""
    start_px = float(bid[i_start])
    thresh = start_px + confirm_pip * PIP if side == +1 else start_px - confirm_pip * PIP
    for k in range(i_start + 1, min(len(ts), i_start + 50000)):
        if (side == +1 and bid[k] >= thresh) or (side == -1 and bid[k] <= thresh):
            return k
    return None


def leg_dynamics_from_entry(bid, ts, i_entry, i_end, side):
    """From entry index to leg end, compute MAE, max extension, time to peak."""
    start_px = float(bid[i_entry])
    sub = bid[i_entry:i_end + 1]
    if side == +1:
        peak_rel = (sub.max() - start_px) / PIP
        mae_overall = (start_px - sub.min()) / PIP
    else:
        peak_rel = (start_px - sub.min()) / PIP
        mae_overall = (sub.max() - start_px) / PIP
    # MAE first 5 min
    end_ns = int(ts[i_entry]) + 5*60*NS
    j = min(int(np.searchsorted(ts, end_ns, side="left")), i_end)
    sub5 = bid[i_entry:j+1]
    if side == +1:
        mae_5min = (start_px - sub5.min()) / PIP if len(sub5) > 1 else 0
    else:
        mae_5min = (sub5.max() - start_px) / PIP if len(sub5) > 1 else 0
    return float(peak_rel), float(mae_overall), float(mae_5min)


def main():
    rows = []
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20)

        # Legs
        legs = zigzag_legs(bid, ts, s_ns, e_ns, min_pip=20)

        # Raw signals from each strategy
        m_sigs_raw = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, 30)
        sef_sigs_raw = session_extreme_fakeout_signals(bid, ts, **SEF_CFG)
        cbpre_sigs_raw = compression_breakout_multi_signals(bid, ts, **CBPRE_CFG)
        lsr_sigs_raw = local_swing_reversal_signals(bid, ts, **LSR_CFG)

        def sig_ts_side(raws, kind):
            out = []
            for r in raws:
                if kind == "M":
                    out.append((int(ts[r[0]]), int(r[1])))
                else:
                    out.append((int(ts[r[0]]), int(r[1])))
            return out

        m_ts_side = sig_ts_side(m_sigs_raw, "M")
        sef_ts_side = sig_ts_side(sef_sigs_raw, "SEF")
        cbpre_ts_side = sig_ts_side(cbpre_sigs_raw, "CB_pre")
        lsr_ts_side = sig_ts_side(lsr_sigs_raw, "LSR")

        for li, (lstart, lend, ldir, lp) in enumerate(legs):
            i_start = int(np.searchsorted(ts, lstart, side="left"))
            i_end = int(np.searchsorted(ts, lend, side="left"))
            # Realistic earliest entry: 5p into leg
            i_entry = earliest_recognisable_entry(bid, ts, i_start, ldir)
            if i_entry is None or i_entry > i_end: continue
            # Dynamics from realistic entry to leg end
            peak_rel, mae_overall, mae_5min = leg_dynamics_from_entry(
                bid, ts, i_entry, i_end, ldir)
            entry_delay_s = float(ts[i_entry] - ts[i_start]) / NS
            achievable_exit_pips = max(0.0, peak_rel - 3.0)
            # Duration
            duration_min = (int(ts[i_end]) - int(ts[i_entry])) / (60 * NS)

            # Coverage: did any signal fire within ±15 min of leg START in
            # matching direction?
            win_ns = 15 * 60 * NS
            covered_by = []
            for (sig_ts, sig_side) in m_ts_side:
                if sig_side == ldir and abs(sig_ts - lstart) <= win_ns:
                    covered_by.append("M"); break
            for (sig_ts, sig_side) in sef_ts_side:
                if sig_side == ldir and abs(sig_ts - lstart) <= win_ns:
                    covered_by.append("SEF"); break
            for (sig_ts, sig_side) in cbpre_ts_side:
                if sig_side == ldir and abs(sig_ts - lstart) <= win_ns:
                    covered_by.append("CB_pre"); break
            for (sig_ts, sig_side) in lsr_ts_side:
                if sig_side == ldir and abs(sig_ts - lstart) <= win_ns:
                    covered_by.append("LSR"); break
            cov_str = "+".join(covered_by) if covered_by else ""

            rows.append(dict(
                date=d, sample=sample_of(d),
                leg_idx=li, side=("LONG" if ldir == 1 else "SHORT"),
                start_time=pd.Timestamp(lstart, unit="ns", tz="UTC").strftime("%H:%M:%S"),
                end_time=pd.Timestamp(lend, unit="ns", tz="UTC").strftime("%H:%M:%S"),
                slot=session_slot(lstart),
                leg_pips=round(lp, 1),
                duration_min=round(duration_min, 1),
                entry_delay_s=round(entry_delay_s, 0),
                peak_from_realistic_entry_pips=round(peak_rel, 1),
                mae_5min=round(mae_5min, 1),
                mae_overall=round(mae_overall, 1),
                achievable_exit_pips=round(achievable_exit_pips, 1),
                covered_by=cov_str,
                n_strategies_covering=len(covered_by),
            ))

    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "leg_census.csv", index=False)

    print(f"Total legs ≥20p across 10 days: {len(df)}")
    print(f"\n=== Legs by slot ===")
    print(df.groupby("slot").agg(n=("leg_pips", "count"),
                                     total_pips=("leg_pips", "sum"),
                                     achievable=("achievable_exit_pips", "sum")).to_string())

    print(f"\n=== Coverage ===")
    print(f"Uncovered legs (no strategy fires in direction within ±15 min of start):")
    uncov = df[df.n_strategies_covering == 0]
    print(f"  count={len(uncov)}  achievable_sum={uncov.achievable_exit_pips.sum():.1f}p")
    print(f"\nCovered-by-one-strategy only:")
    one_cov = df[df.n_strategies_covering == 1]
    print(f"  count={len(one_cov)}  achievable_sum={one_cov.achievable_exit_pips.sum():.1f}p")
    print(f"\nCovered by 2+ strategies:")
    multi = df[df.n_strategies_covering >= 2]
    print(f"  count={len(multi)}  achievable_sum={multi.achievable_exit_pips.sum():.1f}p")

    print(f"\n=== Covered-by breakdown ===")
    cov_counts = df.covered_by.value_counts()
    print(cov_counts.to_string())

    print(f"\n=== Theoretical maximum (sum of achievable_exit_pips) ===")
    print(f"  All legs: {df.achievable_exit_pips.sum():.1f}p (perfect play)")
    print(f"  Covered: {df[df.n_strategies_covering>0].achievable_exit_pips.sum():.1f}p")
    print(f"  Uncovered: {df[df.n_strategies_covering==0].achievable_exit_pips.sum():.1f}p")

    print(f"\n=== Entry delay stats ===")
    print(f"  median: {df.entry_delay_s.median():.0f}s  p75: {df.entry_delay_s.quantile(0.75):.0f}s  max: {df.entry_delay_s.max():.0f}s")

    print(f"\n=== MAE after realistic entry ===")
    print(f"  mae_5min: median={df.mae_5min.median():.1f}p  p75={df.mae_5min.quantile(0.75):.1f}  p90={df.mae_5min.quantile(0.9):.1f}  max={df.mae_5min.max():.1f}")

    print(f"\n=== All legs ===")
    print(df[["date", "start_time", "slot", "side", "leg_pips",
               "peak_from_realistic_entry_pips", "mae_5min", "mae_overall",
               "achievable_exit_pips", "covered_by"]].to_string(index=False))


if __name__ == "__main__":
    main()
