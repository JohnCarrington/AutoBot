"""Reverse-engineer the 10 uncovered pre-London/early-London directional legs.

For each uncovered ≥20p leg, examine:
  - Pre-leg window state across multiple timeframes (5, 10, 15, 20, 30, 60 min)
  - Whether the leg starts at a compressed-window extreme (LSR trigger shape)
    or breaks out of a compressed range (CB trigger shape)
  - Time of day vs existing strategy hour windows
  - What parameter change (if any) would admit the leg under LSR or CB_pre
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

from common import load_day, uk_window, PIP, NS
from exp_F_original_ml import zigzag_legs

RESULTS = HERE.parent / "results"


def pre_leg_window(bid, ts, i_start, lookback_min):
    """Hi/lo/range over last `lookback_min` minutes ENDING at i_start."""
    cutoff = int(ts[i_start]) - int(lookback_min * 60 * NS)
    k = i_start
    while k > 0 and ts[k - 1] >= cutoff:
        k -= 1
    if k >= i_start: return None, None, None, 0
    sub = bid[k:i_start+1]
    return float(sub.max()), float(sub.min()), float(sub.max() - sub.min()) / PIP, i_start - k + 1


def leg_start_position(start_px, pre_hi, pre_lo, side):
    """How far is leg_start from pre-window extremes, in pips?"""
    if pre_hi is None: return None, None
    dist_from_hi = (pre_hi - start_px) / PIP
    dist_from_lo = (start_px - pre_lo) / PIP
    return round(dist_from_hi, 1), round(dist_from_lo, 1)


def main():
    # Reload the leg census to find uncovered legs
    df = pd.read_csv(RESULTS / "leg_census.csv")
    uncov = df[df.n_strategies_covering == 0].copy()
    print(f"Uncovered legs: {len(uncov)}")
    print(uncov[["date", "start_time", "slot", "side", "leg_pips",
                   "achievable_exit_pips"]].to_string(index=False))

    print("\n=== Tick-level characterisation of each uncovered leg ===")
    rows = []
    for _, row in uncov.iterrows():
        d = row["date"]
        ts, bid, ask = load_day(d)
        legs = zigzag_legs(bid, ts, *uk_window(d, 6, 20), min_pip=20)
        for (lstart_ns, lend_ns, ldir, lp) in legs:
            # Match by start_time
            st = pd.Timestamp(lstart_ns, unit="ns", tz="UTC").strftime("%H:%M:%S")
            if st != row["start_time"]: continue
            i_start = int(np.searchsorted(ts, lstart_ns, side="left"))
            start_px = float(bid[i_start])
            print(f"\n{d} {st} {row['side']} leg={lp:.1f}p (achievable={row['achievable_exit_pips']}p)")
            cols_this = {"date": d, "time": st, "side": row["side"],
                          "leg_pips": lp}
            for lb in (5, 10, 15, 20, 30, 45, 60):
                hi, lo, rng, nt = pre_leg_window(bid, ts, i_start, lb)
                dhi, dlo = leg_start_position(start_px, hi, lo, ldir)
                cols_this[f"rng_{lb}m"] = round(rng, 1) if rng else None
                cols_this[f"dhi_{lb}m"] = dhi
                cols_this[f"dlo_{lb}m"] = dlo
                print(f"  {lb:3d}min: rng={rng:5.1f}p  dist_from_hi={dhi:+5.1f}  dist_from_lo={dlo:+5.1f}  n_ticks={nt}")
            # LSR-style check: pre-leg window extreme touched + direction = reversal from touched extreme
            # For LONG leg: did the price touch the pre-window LOW near leg_start?
            # Already given by dlo_30m. If dlo is small (close to lo), it's an LSR setup.
            # CB-style check: for LONG leg, is price past the pre-window HI by B pips?
            # dhi > 0 means below hi; dhi < 0 means above (breakout).
            # Direction-confirming pattern:
            if ldir == +1:
                # LONG: LSR fires if dlo_30m ≈ 0 (at window low)
                # CB fires if dhi_30m < 0 (above window high)
                if cols_this["dlo_30m"] is not None and cols_this["dlo_30m"] <= 3:
                    print(f"  → LONG at window LOW (LSR-style setup)")
                if cols_this["dhi_30m"] is not None and cols_this["dhi_30m"] < 0:
                    print(f"  → LONG breakout above window HIGH (CB-style setup)")
            else:
                if cols_this["dhi_30m"] is not None and cols_this["dhi_30m"] <= 3:
                    print(f"  → SHORT at window HIGH (LSR-style setup)")
                if cols_this["dlo_30m"] is not None and cols_this["dlo_30m"] < 0:
                    print(f"  → SHORT breakout below window LOW (CB-style setup)")
            rows.append(cols_this)

    pd.DataFrame(rows).to_csv(RESULTS / "uncovered_legs_characterisation.csv", index=False)


if __name__ == "__main__":
    main()
