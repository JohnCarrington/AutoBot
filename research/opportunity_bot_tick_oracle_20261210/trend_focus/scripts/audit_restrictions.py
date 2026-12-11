"""Quantify every restriction in the research system by measuring raw signal
counts under progressively relaxed constraints.

For each strategy, we probe:
  (a) Raw strategy recognition only (cooldown and hour windows removed)
  (b) + internal cooldown  (strategy-level)
  (c) + hour window        (strategy-level)
  (d) + warmup             (strategy-level)
  (e) + min_room / other   (strategy-level)
  (f) + single-unit admission (engine-level)

And we report the counts admitted at each stage. Not an evaluation — just
counts. Pips effects are measured in part 23 (concurrent) and earlier parts.
"""
from __future__ import annotations
import sys
from pathlib import Path
import pandas as pd
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "experiments_v2" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "v2"))

from common_10d import TEN_DAYS
from common import load_day, uk_window, NS
from entries_and_exits import tf_momentum
from session_extreme_fakeout import session_extreme_fakeout_signals
from compression_breakout_multi import compression_breakout_multi_signals
from local_swing_reversal import local_swing_reversal_signals


def count_with_cfg(fn, ts, bid, ask, **kwargs):
    """Run a signal fn with the given kwargs, return count."""
    try:
        sigs = fn(bid, ts, **kwargs)
        return len(sigs)
    except TypeError:
        return None


def main():
    results = []
    for d in TEN_DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20)

        row = {"date": d}

        # ============ M (tf_momentum) ============
        # Current: tf_momentum(R=30, K=60, lock_min=30)
        # Vary lock_min to see impact
        for lock in (0, 10, 20, 30, 60):
            sigs = tf_momentum(ts, bid, ask, s_ns, e_ns, 30, 60, lock)
            row[f"M_lock{lock}"] = len(sigs)

        # ============ SEF ============
        # Default: K=8, W=10, G=60, cd=1800, min_room=15, 7-18h
        # Baseline
        row["SEF_default"] = len(session_extreme_fakeout_signals(
            bid, ts, retreat_pip=8, watch_min=10, warmup_min=60,
            cooldown_s=1800, session_start_h=7, session_end_h=18,
            min_room_pip=15))
        # Remove cooldown
        row["SEF_nocooldown"] = len(session_extreme_fakeout_signals(
            bid, ts, retreat_pip=8, watch_min=10, warmup_min=60,
            cooldown_s=1, session_start_h=7, session_end_h=18, min_room_pip=15))
        # Remove warmup
        row["SEF_nowarmup"] = len(session_extreme_fakeout_signals(
            bid, ts, retreat_pip=8, watch_min=10, warmup_min=0,
            cooldown_s=1800, session_start_h=7, session_end_h=18, min_room_pip=15))
        # Remove hour window (5-20)
        row["SEF_wideH"] = len(session_extreme_fakeout_signals(
            bid, ts, retreat_pip=8, watch_min=10, warmup_min=60,
            cooldown_s=1800, session_start_h=5, session_end_h=20, min_room_pip=15))
        # Remove min_room
        row["SEF_noroom"] = len(session_extreme_fakeout_signals(
            bid, ts, retreat_pip=8, watch_min=10, warmup_min=60,
            cooldown_s=1800, session_start_h=7, session_end_h=18, min_room_pip=0))
        # Remove ALL restrictions
        row["SEF_allrestrictionsOFF"] = len(session_extreme_fakeout_signals(
            bid, ts, retreat_pip=8, watch_min=10, warmup_min=0,
            cooldown_s=1, session_start_h=5, session_end_h=20, min_room_pip=0))

        # ============ CB_pre (multi-window) ============
        # Default: T=10, R=8, B=3, G=3, cd=600, 05-07
        row["CB_default"] = len(compression_breakout_multi_signals(
            bid, ts, compress_min=10, compress_rng_pip=8, break_pip=3,
            break_gap_min=3, cooldown_s=600, hours_start_a=5, hours_end_a=7,
            hours_start_b=5, hours_end_b=5))
        row["CB_nocooldown"] = len(compression_breakout_multi_signals(
            bid, ts, compress_min=10, compress_rng_pip=8, break_pip=3,
            break_gap_min=3, cooldown_s=1, hours_start_a=5, hours_end_a=7,
            hours_start_b=5, hours_end_b=5))
        row["CB_wideH"] = len(compression_breakout_multi_signals(
            bid, ts, compress_min=10, compress_rng_pip=8, break_pip=3,
            break_gap_min=3, cooldown_s=600, hours_start_a=5, hours_end_a=20,
            hours_start_b=5, hours_end_b=5))
        row["CB_allRestrictionsOFF"] = len(compression_breakout_multi_signals(
            bid, ts, compress_min=10, compress_rng_pip=8, break_pip=3,
            break_gap_min=3, cooldown_s=1, hours_start_a=5, hours_end_a=20,
            hours_start_b=5, hours_end_b=5))

        # ============ LSR ============
        # Default: C=30, R=15, K=4, W=15, cd=1800, 7-18
        row["LSR_default"] = len(local_swing_reversal_signals(
            bid, ts, compress_min=30, compress_rng_pip=15, retreat_pip=4,
            watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
            hours_start=7, hours_end=18))
        row["LSR_nocooldown"] = len(local_swing_reversal_signals(
            bid, ts, compress_min=30, compress_rng_pip=15, retreat_pip=4,
            watch_min=15, touch_tol_pip=0.5, cooldown_s=1,
            hours_start=7, hours_end=18))
        row["LSR_wideH"] = len(local_swing_reversal_signals(
            bid, ts, compress_min=30, compress_rng_pip=15, retreat_pip=4,
            watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
            hours_start=5, hours_end=20))
        row["LSR_allRestrictionsOFF"] = len(local_swing_reversal_signals(
            bid, ts, compress_min=30, compress_rng_pip=15, retreat_pip=4,
            watch_min=15, touch_tol_pip=0.5, cooldown_s=1,
            hours_start=5, hours_end=20))

        results.append(row)

    df = pd.DataFrame(results)
    df.to_csv(HERE.parent / "results" / "audit_restrictions_counts.csv", index=False)
    print(df.to_string(index=False))

    print("\n=== Totals across 10 days ===")
    for col in df.columns:
        if col == "date": continue
        print(f"  {col:30s}  {int(df[col].sum())}")

    # Summary deltas
    print("\n=== Suppression counts per restriction ===")
    print(f"  M lock_min=30 restriction suppresses: "
          f"{int(df['M_lock0'].sum() - df['M_lock30'].sum())}  "
          f"(lock=0 → {int(df['M_lock0'].sum())}, lock=30 → {int(df['M_lock30'].sum())})")
    print(f"  SEF cooldown=1800s suppresses: "
          f"{int(df['SEF_nocooldown'].sum() - df['SEF_default'].sum())}  "
          f"(nocooldown → {int(df['SEF_nocooldown'].sum())}, default → {int(df['SEF_default'].sum())})")
    print(f"  SEF warmup=60min suppresses: "
          f"{int(df['SEF_nowarmup'].sum() - df['SEF_default'].sum())}  "
          f"(nowarmup → {int(df['SEF_nowarmup'].sum())}, default → {int(df['SEF_default'].sum())})")
    print(f"  SEF hour-window 7-18 suppresses: "
          f"{int(df['SEF_wideH'].sum() - df['SEF_default'].sum())}")
    print(f"  SEF min_room=15 suppresses: "
          f"{int(df['SEF_noroom'].sum() - df['SEF_default'].sum())}")
    print(f"  SEF all restrictions off: "
          f"{int(df['SEF_allrestrictionsOFF'].sum() - df['SEF_default'].sum())}")
    print(f"  CB cooldown=600 suppresses: "
          f"{int(df['CB_nocooldown'].sum() - df['CB_default'].sum())}")
    print(f"  CB hours 05-07 suppresses: "
          f"{int(df['CB_wideH'].sum() - df['CB_default'].sum())}")
    print(f"  CB all restrictions off: "
          f"{int(df['CB_allRestrictionsOFF'].sum() - df['CB_default'].sum())}")
    print(f"  LSR cooldown=1800 suppresses: "
          f"{int(df['LSR_nocooldown'].sum() - df['LSR_default'].sum())}")
    print(f"  LSR hours 7-18 suppresses: "
          f"{int(df['LSR_wideH'].sum() - df['LSR_default'].sum())}")
    print(f"  LSR all restrictions off: "
          f"{int(df['LSR_allRestrictionsOFF'].sum() - df['LSR_default'].sum())}")


if __name__ == "__main__":
    main()
