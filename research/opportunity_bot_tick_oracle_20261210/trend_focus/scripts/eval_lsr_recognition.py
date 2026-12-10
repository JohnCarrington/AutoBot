"""Evaluate LSR RECOGNITION independently of management.

For each LSR fire on the 10 research days:
  - Record fire time, side, compressed window state
  - Compute forward MFE over 60 min in signal direction
  - Classify: hit_20p (fire achieved +20p later), hit_10p, no_follow
  - Did the fire land within ±10 min of a known ≥20p intraday leg (coverage)?
  - Among the 14 target intraday legs, how many are covered by at least one
    LSR fire within ±10 min BEFORE the leg start?

This separates "does the detector RECOGNISE the setups" from "does the
management turn recognition into pips".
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
from exp_F_original_ml import zigzag_legs
from local_swing_reversal import local_swing_reversal_signals

RESULTS = HERE.parent / "results"
INTRADAY_HOURS = (7, 18)


def sweep_cell(lsr_cfg, forward_min=60):
    recog_rows = []
    coverage_rows = []
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20)
        # Reference legs: intraday ≥20p zig-zag
        legs = zigzag_legs(bid, ts, s_ns, e_ns, min_pip=20)
        intraday_legs = []
        for start_ns, end_ns, dirn, lp in legs:
            h = pd.Timestamp(start_ns, unit="ns", tz="UTC").hour
            if INTRADAY_HOURS[0] <= h < INTRADAY_HOURS[1]:
                intraday_legs.append((start_ns, end_ns, dirn, lp))

        sigs = local_swing_reversal_signals(bid, ts, **lsr_cfg)
        # Signal-level recognition metrics
        for (fire_idx, side, hi, lo) in sigs:
            start_px = float(bid[fire_idx])
            # Forward MFE in signal direction
            end_ns = int(ts[fire_idx]) + forward_min * 60 * NS
            j = int(np.searchsorted(ts, end_ns, side="left"))
            sub = bid[fire_idx:j]
            if side == +1:
                mfe = (sub.max() - start_px) / PIP
                mae = (start_px - sub.min()) / PIP
            else:
                mfe = (start_px - sub.min()) / PIP
                mae = (sub.max() - start_px) / PIP
            # Coverage: did this fire precede any ≥20p intraday leg (in same
            # direction) by ≤10 min?
            win_ns = 10 * 60 * NS
            covered = None
            for (lstart_ns, lend_ns, ldirn, lp) in intraday_legs:
                if ldirn == side and 0 <= lstart_ns - int(ts[fire_idx]) <= win_ns:
                    covered = round(lp, 1)
                    break
            recog_rows.append(dict(
                date=d, sample=sample_of(d),
                sig_time=pd.Timestamp(int(ts[fire_idx]), unit="ns", tz="UTC").strftime("%H:%M:%S"),
                side="LONG" if side == +1 else "SHORT",
                hi_rng=round((hi - lo) / PIP, 1),
                mfe_60min=round(float(mfe), 1),
                mae_60min=round(float(mae), 1),
                covered_leg_pips=covered))
        # Per-leg coverage: did any LSR fire land within ±15 min of the leg
        # start (matching direction)? LSR fires AFTER the retreat so fire
        # typically falls AFTER leg_start by 60-600 seconds.
        for (lstart_ns, lend_ns, ldirn, lp) in intraday_legs:
            win_ns = 15 * 60 * NS
            hit = 0; hit_ts = None; hit_offset_s = None
            for (fire_idx, side, hi, lo) in sigs:
                if side == ldirn:
                    diff = int(ts[fire_idx]) - lstart_ns  # positive = fire AFTER leg start
                    if abs(diff) <= win_ns:
                        hit = 1
                        hit_ts = int(ts[fire_idx])
                        hit_offset_s = diff / NS
                        break
            coverage_rows.append(dict(
                date=d, sample=sample_of(d),
                leg_start=pd.Timestamp(lstart_ns, unit="ns", tz="UTC").strftime("%H:%M:%S"),
                side="LONG" if ldirn == 1 else "SHORT",
                pips=round(lp, 1),
                covered=hit,
                lsr_fire_time=(pd.Timestamp(hit_ts, unit="ns", tz="UTC").strftime("%H:%M:%S")
                                if hit_ts else None),
                fire_offset_s=(int(hit_offset_s) if hit_offset_s is not None else None)))
    return pd.DataFrame(recog_rows), pd.DataFrame(coverage_rows)


def main():
    cfgs = [
        ("C20_R15_K4_W10", dict(compress_min=20, compress_rng_pip=15, retreat_pip=4,
                                   watch_min=10, touch_tol_pip=0.5, cooldown_s=1800,
                                   hours_start=7, hours_end=18)),
        ("C20_R12_K4_W10", dict(compress_min=20, compress_rng_pip=12, retreat_pip=4,
                                   watch_min=10, touch_tol_pip=0.5, cooldown_s=1800,
                                   hours_start=7, hours_end=18)),
        ("C20_R18_K5_W10", dict(compress_min=20, compress_rng_pip=18, retreat_pip=5,
                                   watch_min=10, touch_tol_pip=0.5, cooldown_s=1800,
                                   hours_start=7, hours_end=18)),
        ("C30_R15_K4_W15", dict(compress_min=30, compress_rng_pip=15, retreat_pip=4,
                                   watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
                                   hours_start=7, hours_end=18)),
        ("C15_R12_K3_W5",  dict(compress_min=15, compress_rng_pip=12, retreat_pip=3,
                                   watch_min=5,  touch_tol_pip=0.5, cooldown_s=1200,
                                   hours_start=7, hours_end=18)),
        ("C20_R15_K3_W10", dict(compress_min=20, compress_rng_pip=15, retreat_pip=3,
                                   watch_min=10, touch_tol_pip=0.5, cooldown_s=1200,
                                   hours_start=7, hours_end=18)),
    ]
    all_results = []
    for (lab, cfg) in cfgs:
        rdf, cdf = sweep_cell(cfg)
        total_fires = len(rdf)
        hit20 = (rdf.mfe_60min >= 20).sum()
        hit10 = (rdf.mfe_60min >= 10).sum()
        covered_legs = cdf[cdf.covered == 1].pips.sum()
        n_covered = int(cdf.covered.sum())
        n_legs = len(cdf)
        print(f"\n=== {lab} ===  cfg={cfg}")
        print(f"  Fires total: {total_fires}")
        print(f"  Fires with MFE_60min >= 10p: {hit10} ({hit10*100/max(total_fires,1):.0f}%)")
        print(f"  Fires with MFE_60min >= 20p: {hit20} ({hit20*100/max(total_fires,1):.0f}%)")
        print(f"  Target intraday legs covered: {n_covered} / {n_legs} "
              f"({n_covered*100/max(n_legs,1):.0f}%)")
        print(f"  Sum pips of covered legs: {covered_legs:+.1f}")
        all_results.append(dict(cell=lab, fires=total_fires,
                                  mfe10=hit10, mfe20=hit20,
                                  legs_covered=n_covered, legs_total=n_legs,
                                  covered_pips=round(covered_legs, 1)))
        # Save detailed CSVs for the first cell only (reference)
        if lab == "C20_R15_K4_W10":
            rdf.to_csv(RESULTS / "lsr_recognition_fires.csv", index=False)
            cdf.to_csv(RESULTS / "lsr_recognition_coverage.csv", index=False)

    pd.DataFrame(all_results).to_csv(RESULTS / "lsr_recognition_sweep.csv", index=False)
    print("\n=== Sweep summary ===")
    print(pd.DataFrame(all_results).to_string(index=False))


if __name__ == "__main__":
    main()
