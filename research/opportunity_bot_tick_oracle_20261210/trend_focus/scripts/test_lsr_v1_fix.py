"""Parity test for LSR v1_fix: on all 50 research days, every v1 signal
has a matching v1_fix signal at the SAME tick index.  Directions match
on every non-ambiguous tick.  Ambiguous ticks may differ.

Satisfies the operator requirement:
    "Verify that every non-ambiguous raw signal remains identical to v1."
"""
from __future__ import annotations
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "experiments_v2" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "v2"))

from common_10d import TEN_DAYS
from common import load_day
from local_swing_reversal import local_swing_reversal_signals
from local_swing_reversal_v1_fix import local_swing_reversal_v1_fix_signals

LSR_CFG = dict(compress_min=30, compress_rng_pip=15, retreat_pip=4,
               watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
               hours_start=7, hours_end=18)


def main():
    oos = (HERE.parent / "results" / "validation_dates.txt").read_text().strip().split("\n")
    fresh = (HERE.parent / "results" / "fresh_validation_dates.txt").read_text().strip().split("\n")

    all_dates = list(TEN_DAYS) + oos + fresh

    total_v1 = 0
    total_vf = 0
    total_ambig = 0
    non_amb_mismatches = 0
    index_mismatches = 0
    ambig_v1_short_count = 0   # v1 always emits SHORT on ambiguous ticks (via `continue`)

    for d in all_dates:
        ts, bid, _ = load_day(d)
        v1 = local_swing_reversal_signals(bid, ts, **LSR_CFG)
        vf = local_swing_reversal_v1_fix_signals(bid, ts, **LSR_CFG)

        v1_idx = [s[0] for s in v1]
        vf_idx = [s[0] for s in vf]
        if v1_idx != vf_idx:
            index_mismatches += 1
            print(f"  INDEX MISMATCH on {d}: v1 n={len(v1_idx)} vf n={len(vf_idx)}")
            continue
        total_v1 += len(v1); total_vf += len(vf)

        for (vs, fs) in zip(v1, vf):
            # vs = (idx, side, hi, lo) ; fs = (idx, side, hi, lo, ambig)
            if fs[4] == 1:
                total_ambig += 1
                # v1's branch choice on ambiguity is always SHORT (via `continue`)
                if vs[1] == -1:
                    ambig_v1_short_count += 1
                continue
            if vs[1] != fs[1]:
                non_amb_mismatches += 1
                print(f"  NON-AMB MISMATCH {d} idx={vs[0]}: v1={vs[1]} vf={fs[1]}")

    print("=" * 76)
    print("LSR v1_fix 50-day parity summary")
    print("=" * 76)
    print(f"  days                         : {len(all_dates)}")
    print(f"  v1 raw signals               : {total_v1}")
    print(f"  v1_fix raw signals           : {total_vf}")
    print(f"  ambiguous ticks              : {total_ambig}  "
          f"({100*total_ambig/max(total_vf,1):.1f}% of signals)")
    print(f"  on ambiguous ticks v1=SHORT  : {ambig_v1_short_count}/{total_ambig}  "
          f"(expected 100% — v1 always picks SHORT via `continue`)")
    print(f"  fire-index mismatches        : {index_mismatches}  (must be 0)")
    print(f"  non-amb direction mismatches : {non_amb_mismatches}  (must be 0)")

    assert index_mismatches == 0, "fire indices must be identical between v1 and v1_fix"
    assert non_amb_mismatches == 0, "non-ambiguous directions must be identical to v1"
    assert total_v1 == total_vf, f"raw signal counts differ: v1={total_v1} vf={total_vf}"
    assert ambig_v1_short_count == total_ambig, (
        f"v1 should always emit SHORT on ambiguous ticks; got "
        f"{ambig_v1_short_count}/{total_ambig}")
    print("\nALL PARITY CHECKS PASS.")


if __name__ == "__main__":
    main()
