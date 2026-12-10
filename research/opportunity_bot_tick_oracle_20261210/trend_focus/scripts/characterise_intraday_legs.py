"""Phase 2 — characterise successful intraday 20-60p legs.

For each ≥20p zig-zag leg on all 10 days whose START timestamp is inside
07:00-18:00 UTC (intraday), measure the pre-leg tick-level state and the
in-leg dynamics. Build empirical distributions to parameterise the new
intraday CB detector.

For each leg i:
  pre-leg features (end at leg_start_tick - 0):
    - 10, 15, 20, 30, 45, 60-min window range (pips)
    - Narrowest sub-window range (which window minimised range?)
  breakout features (price at leg_start vs pre-leg window hi/lo):
    - leg-start price vs pre-leg window hi (direction of breakout)
    - leg-start_delta = (leg_start_px - window_hi) in pips (if LONG)
                        or (window_lo - leg_start_px) if SHORT
  persistence features (next N seconds after leg-start):
    - Did price hold above window hi/lo for 60/120/300s continuously?
  entry noise:
    - 5-min MAE after leg start (how deep was the initial pullback)
    - time-to-reach +10p, +15p, +20p

Writes:
  results/intraday_leg_characteristics.csv
  Summary tables printed.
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

from common_10d import TEN_DAYS
from common import load_day, uk_window, PIP, NS
from exp_F_original_ml import zigzag_legs

RESULTS = HERE.parent / "results"
INTRADAY_HOURS = (7, 18)


def window_range_pips(bid, ts, i_center, minutes_back):
    """Range over [i_center-minutes_back .. i_center-1]."""
    cutoff = int(ts[i_center]) - int(minutes_back * 60 * NS)
    k = i_center - 1
    while k > 0 and ts[k] > cutoff:
        k -= 1
    # window [k .. i_center-1]
    if i_center - 1 <= k: return None, None, None
    sub = bid[k:i_center]
    hi = float(sub.max()); lo = float(sub.min())
    return hi, lo, (hi - lo) / PIP


def forward_window(bid, ts, i, seconds_forward):
    end_ns = int(ts[i]) + int(seconds_forward * NS)
    j = int(np.searchsorted(ts, end_ns, side="left"))
    return max(i+1, j)


def leg_dynamics(bid, ts, i_start, i_end, side, pre_hi, pre_lo):
    start_px = float(bid[i_start])
    # 5-min MAE after start
    j5 = forward_window(bid, ts, i_start, 5*60)
    if side == +1:
        mae_5min = (start_px - bid[i_start:j5].min()) / PIP
    else:
        mae_5min = (bid[i_start:j5].max() - start_px) / PIP

    # Time-to-reach +10/+15/+20
    def tt_reach(target_pip):
        targ = start_px + target_pip * PIP if side == +1 else start_px - target_pip * PIP
        for k in range(i_start, i_end + 1):
            if (side == +1 and bid[k] >= targ) or (side == -1 and bid[k] <= targ):
                return (ts[k] - ts[i_start]) / NS
        return None

    tt10 = tt_reach(10); tt15 = tt_reach(15); tt20 = tt_reach(20)

    # Persistence check at leg-start: did price hold beyond pre-leg window hi/lo
    # for N seconds continuously after i_start?
    def held_beyond(seconds, delta_pip):
        """Return 1 if price stayed >= pre_hi + delta (for longs) or
           <= pre_lo - delta (for shorts) continuously over [i_start, i_start+seconds]."""
        if pre_hi is None: return None
        end_ns = int(ts[i_start]) + int(seconds * NS)
        j = int(np.searchsorted(ts, end_ns, side="left"))
        if side == +1:
            threshold = pre_hi + delta_pip * PIP
            for k in range(i_start, j + 1):
                if bid[k] < threshold: return 0
            return 1
        else:
            threshold = pre_lo - delta_pip * PIP
            for k in range(i_start, j + 1):
                if bid[k] > threshold: return 0
            return 1

    held_60_B0 = held_beyond(60, 0)
    held_60_B2 = held_beyond(60, 2)
    held_120_B2 = held_beyond(120, 2)

    return dict(mae_5min=round(float(mae_5min), 1),
                 tt_10p_s=tt10, tt_15p_s=tt15, tt_20p_s=tt20,
                 held_60s_0p=held_60_B0,
                 held_60s_2p=held_60_B2,
                 held_120s_2p=held_120_B2)


def main():
    rows = []
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20)
        legs = zigzag_legs(bid, ts, s_ns, e_ns, min_pip=20)
        for li, (start_ns, end_ns, dirn, pips_leg) in enumerate(legs):
            i_start = int(np.searchsorted(ts, start_ns, side="left"))
            i_end = int(np.searchsorted(ts, end_ns, side="left"))
            h = pd.Timestamp(start_ns, unit="ns", tz="UTC").hour
            if h < INTRADAY_HOURS[0] or h >= INTRADAY_HOURS[1]: continue
            if i_start < 2000: continue  # need history

            row = dict(date=d, leg_idx=li, side=("LONG" if dirn == 1 else "SHORT"),
                        pips=pips_leg,
                        start_time=pd.Timestamp(start_ns, unit="ns", tz="UTC").strftime("%H:%M:%S"),
                        hour=h)
            # Multi-window pre-leg ranges
            for w in (10, 15, 20, 30, 45, 60):
                hi, lo, rng = window_range_pips(bid, ts, i_start, w)
                row[f"rng_{w}m"] = round(rng, 1) if rng is not None else None
                row[f"hi_{w}m"] = hi
                row[f"lo_{w}m"] = lo
            # Breakout delta at leg start — compare bid[i_start] to pre-leg window hi/lo
            start_px = float(bid[i_start])
            # Use 20-min window as reference for breakout delta (common)
            hi20 = row.get("hi_20m"); lo20 = row.get("lo_20m")
            if dirn == 1 and hi20 is not None:
                row["break_delta_20m"] = round((start_px - hi20) / PIP, 2)
            elif dirn == -1 and lo20 is not None:
                row["break_delta_20m"] = round((lo20 - start_px) / PIP, 2)
            # Leg dynamics
            pre_hi = row["hi_20m"]; pre_lo = row["lo_20m"]
            dyn = leg_dynamics(bid, ts, i_start, i_end, dirn, pre_hi, pre_lo)
            row.update(dyn)
            rows.append(row)

    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "intraday_leg_characteristics.csv", index=False)
    print(f"Intraday ≥20p legs found: {len(df)}")
    if len(df) == 0: return

    print("\n=== Pre-leg range distribution (pips) across windows ===")
    for w in (10, 15, 20, 30, 45, 60):
        col = f"rng_{w}m"
        if col in df.columns:
            print(f"  rng_{w:2d}m: median={df[col].median():.1f}  "
                  f"p25={df[col].quantile(0.25):.1f}  p75={df[col].quantile(0.75):.1f}  "
                  f"p90={df[col].quantile(0.90):.1f}  max={df[col].max():.1f}")

    print("\n=== Breakout delta at leg-start (price beyond 20-min window extreme) ===")
    print(f"  median={df['break_delta_20m'].median():.1f}  "
          f"p25={df['break_delta_20m'].quantile(0.25):.1f}  "
          f"p75={df['break_delta_20m'].quantile(0.75):.1f}")
    print(f"  Count with break_delta > 0 (price already past level): "
          f"{(df['break_delta_20m'] > 0).sum()} / {len(df)}")
    print(f"  Count with break_delta > 3 (clear break):             "
          f"{(df['break_delta_20m'] > 3).sum()} / {len(df)}")
    print(f"  Count with break_delta > 5 (strong break):            "
          f"{(df['break_delta_20m'] > 5).sum()} / {len(df)}")

    print("\n=== 5-min MAE after leg start (how much adverse before taking off) ===")
    print(f"  median={df['mae_5min'].median():.1f}  p75={df['mae_5min'].quantile(0.75):.1f}  "
          f"p90={df['mae_5min'].quantile(0.90):.1f}  max={df['mae_5min'].max():.1f}")

    print("\n=== Time to reach +10/+15/+20 pips (seconds) ===")
    for tcol in ("tt_10p_s", "tt_15p_s", "tt_20p_s"):
        v = df[tcol].dropna()
        if len(v):
            print(f"  {tcol}: n={len(v)} median={v.median():.0f}  "
                  f"p75={v.quantile(0.75):.0f}  max={v.max():.0f}")

    print("\n=== Persistence (held beyond 20-min window hi/lo after entry) ===")
    for col in ("held_60s_0p", "held_60s_2p", "held_120s_2p"):
        v = df[col].dropna()
        if len(v):
            print(f"  {col}: {int(v.sum())} / {len(v)} ({v.mean()*100:.0f}%)")

    print("\n=== Full leg list ===")
    cols = ["date", "start_time", "hour", "side", "pips", "rng_15m", "rng_20m", "rng_30m",
            "break_delta_20m", "mae_5min", "tt_15p_s", "held_60s_2p"]
    print(df[cols].to_string(index=False))


if __name__ == "__main__":
    main()
