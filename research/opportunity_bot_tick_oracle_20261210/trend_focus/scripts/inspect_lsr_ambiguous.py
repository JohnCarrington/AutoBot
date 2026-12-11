"""Inspect the 6 ambiguous raw signals across 50 days: why did none become
trades?  Confirm they are all busy-filtered by prior LSR trades.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "experiments_v2" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "v2"))

from common_10d import TEN_DAYS
from common import load_day, uk_window, NS
from exp_F_original_ml import manage_trade
from local_swing_reversal import local_swing_reversal_signals
from local_swing_reversal_v1_fix import local_swing_reversal_v1_fix_signals

RESULTS = HERE.parent / "results"
I_MGMT = dict(init_sl=18, protect_at=20, protect_lock=10, trail_pip=35)
LSR_CFG = dict(compress_min=30, compress_rng_pip=15, retreat_pip=4,
               watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
               hours_start=7, hours_end=18)


def main():
    oos = (RESULTS / "validation_dates.txt").read_text().strip().split("\n")
    fresh = (RESULTS / "fresh_validation_dates.txt").read_text().strip().split("\n")
    sets = [("dev-10", TEN_DAYS), ("OOS-20", oos), ("FRESH-20", fresh)]

    print("=" * 96)
    print("Ambiguous raw signals across all 50 days — trade-manager status")
    print("=" * 96)
    print(f"  {'sample':9s}  {'date':10s}  {'fire_idx':>8s}  {'fire_ts':>12s}  "
          f"{'v1_side':>7s}  {'vf_side':>7s}  {'busy_until_ns':>14s}  status")
    print("-" * 96)

    rows = []
    for sample, dates in sets:
        for d in dates:
            ts, bid, ask = load_day(d)
            s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS

            v1_sigs = local_swing_reversal_signals(bid, ts, **LSR_CFG)
            vf_sigs = local_swing_reversal_v1_fix_signals(bid, ts, **LSR_CFG)

            # Simulate the v1 trade pipeline, tracking busy window
            busy = -1
            busy_at_amb = {}  # fire_idx -> busy_until_ns at that tick
            for (si, sd, _, _) in v1_sigs:
                if int(ts[si]) < busy:
                    # busy-filtered; if ambiguous in vf, record busy window
                    for (f_si, f_sd, _, _, amb) in vf_sigs:
                        if f_si == si and amb == 1:
                            busy_at_amb[si] = busy
                    continue
                tr = manage_trade(ts, bid, ask, si, sd, dl, **I_MGMT)
                if tr is None: continue
                busy = int(tr.exit_ns)

            # Find all ambiguous signals from v1_fix
            for (f_si, f_sd, _, _, amb) in vf_sigs:
                if amb != 1: continue
                v1_sd = next((s[1] for s in v1_sigs if s[0] == f_si), None)
                status = "busy-filtered" if f_si in busy_at_amb else "fired"
                busy_ns = busy_at_amb.get(f_si, -1)
                ts_str = str(int(ts[f_si]))[-8:]
                busy_str = str(busy_ns)[-8:] if busy_ns > 0 else "-"
                print(f"  {sample:9s}  {d:10s}  {f_si:>8d}  ...{ts_str}  "
                      f"{v1_sd:>+7d}  {f_sd:>+7d}  ...{busy_str:>12s}  {status}")

    print()


if __name__ == "__main__":
    main()
