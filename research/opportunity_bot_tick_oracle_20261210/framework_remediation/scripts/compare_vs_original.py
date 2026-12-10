"""Produce the comparison tables required by the remediation directive.

  * Original-vs-corrected over the 162-day intersection (original COMPLETE universe).
  * Full remediated results on the 194-day remediated universe.
  * Newly-eligible-only (dates in remediated but not in original).

Uses:
  - framework_remediation/results/trades_remediated.csv
  - framework_remediation/results/summary_remediated.csv
  - results/simple_profit_capture_trades.pre-5h-20261210.csv    (original 162-day run, uncorrected TZ)
  - results/session_classes.pre-5h-20261210.csv                 (original COMPLETE universe)
  - results/eligibility_2025_07_01_2026_03_31.csv               (remediated eligibility)

Writes:
  framework_remediation/results/compare_identical_dates.csv
  framework_remediation/results/compare_new_dates_only.csv
  framework_remediation/results/compare_summary.md
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from remediated_summarize import remediated_summary  # noqa: E402

ROOT = HERE.parent.parent
RESULTS = ROOT / "results"
REM_RESULTS = HERE.parent / "results"

PRIMARY = [("ML", "frozen", "20", "NONE"),
           ("ML", "frozen", "15", "NONE"),
           ("ML", "frozen", "30", "20"),
           ("session", "10_london",   "30", "NONE"),
           ("session", "14_new_york", "30", "NONE"),
           ("session", "06_grind",    "30", "NONE"),
           ("session", "16_reversal", "30", "NONE"),
           ("session", "all_four",    "30", "NONE")]


def main():
    # Load remediated eligibility
    elig_rem = pd.read_csv(REM_RESULTS / "eligibility_2025_07_01_2026_03_31.csv")
    rem_dates = elig_rem.loc[elig_rem["any_checkpoint"], "date"].astype(str).tolist()

    # Original COMPLETE universe
    orig_sess = pd.read_csv(RESULTS / "session_classes.pre-5h-20261210.csv")
    orig_mask = (orig_sess.date >= "2025-07-01") & (orig_sess.date <= "2026-03-31") & \
                (orig_sess.session_class == "COMPLETE")
    orig_dates = sorted(orig_sess.loc[orig_mask, "date"].astype(str).unique())
    intersect = sorted(set(rem_dates) & set(orig_dates))
    new_dates = sorted(set(rem_dates) - set(orig_dates))
    dropped   = sorted(set(orig_dates) - set(rem_dates))
    print(f"Original COMPLETE in window: {len(orig_dates)}")
    print(f"Remediated eligible (any checkpoint): {len(rem_dates)}")
    print(f"Intersection: {len(intersect)}  New: {len(new_dates)}  Dropped: {len(dropped)}")

    # Load trades
    tr_rem = pd.read_csv(REM_RESULTS / "trades_remediated.csv")
    tr_orig = pd.read_csv(RESULTS / "simple_profit_capture_trades.pre-5h-20261210.csv")
    for df in (tr_rem, tr_orig):
        df["entry_ns"] = df["entry_ns"].astype(np.int64)
        df["exit_ns"]  = df["exit_ns"].astype(np.int64)
        df["end_quote_limited"] = df["end_quote_limited"].astype(bool)

    # Rebuild eligibility DataFrame limited to intersection for direct comparison.
    elig_int = elig_rem.copy()
    # On the intersection, the eligibility denominator is len(intersect) for ML/session.
    for col in ("ML_tradeable", "06_grind", "10_london", "14_new_york", "16_reversal", "any_session", "any_checkpoint"):
        elig_int[col] = elig_int["date"].isin(intersect) & elig_int[col]

    sum_int_rem = remediated_summary(tr_rem, elig_int, PRIMARY, modes=("independent", "one_position"),
                                     buckets=("all",))
    sum_int_rem["source"] = "remediated"

    # For the ORIGINAL trades, build a pseudo-eligibility with all 162 days marked eligible for every family.
    elig_orig_int = pd.DataFrame([
        {"date": d, "ML_tradeable": True, "06_grind": True, "10_london": True,
         "14_new_york": True, "16_reversal": True, "any_session": True,
         "any_checkpoint": True} for d in intersect])
    sum_int_orig = remediated_summary(tr_orig, elig_orig_int, PRIMARY, modes=("independent", "one_position"),
                                       buckets=("all",))
    sum_int_orig["source"] = "original"

    comp = pd.concat([sum_int_orig, sum_int_rem], ignore_index=True)
    comp.to_csv(REM_RESULTS / "compare_identical_dates.csv", index=False)

    # Newly eligible only (remediated results restricted to new_dates)
    elig_new = elig_rem.copy()
    for col in ("ML_tradeable", "06_grind", "10_london", "14_new_york", "16_reversal", "any_session", "any_checkpoint"):
        elig_new[col] = elig_new["date"].isin(new_dates) & elig_new[col]
    sum_new = remediated_summary(tr_rem, elig_new, PRIMARY, modes=("independent",), buckets=("all",))
    sum_new["source"] = "remediated-new-only"
    sum_new.to_csv(REM_RESULTS / "compare_new_dates_only.csv", index=False)

    # Print short summary
    print("\n=== ORIGINAL vs REMEDIATED on identical dates (independent) ===")
    view = comp[(comp["mode"] == "independent") & (comp["bucket"] == "all")]
    out_rows = []
    for family, label, target, stop in PRIMARY:
        orig = view[(view.source == "original") & (view.family == family) & (view.label == label) &
                    (view.target == target) & (view["stop"] == stop)]
        rem  = view[(view.source == "remediated") & (view.family == family) & (view.label == label) &
                    (view.target == target) & (view["stop"] == stop)]
        if orig.empty or rem.empty: continue
        orig = orig.iloc[0]; rem = rem.iloc[0]
        out_rows.append({
            "family": family, "label": label, "tp": target, "sl": stop,
            "orig_trades": int(orig.trades), "rem_trades": int(rem.trades),
            "orig_net": orig.net, "rem_net": rem.net, "delta_net": round(rem.net - orig.net, 2),
            "orig_per_day": orig.net_per_day, "rem_per_day": rem.net_per_day,
            "rem_incomplete": int(rem.trades_incomplete),
            "orig_PF": orig.profit_factor, "rem_PF": rem.profit_factor,
            "orig_ge100": int(orig.days_ge_100), "rem_ge100": int(rem.days_ge_100),
        })
    out_df = pd.DataFrame(out_rows)
    print(out_df.to_string(index=False))

    # Newly eligible
    print("\n=== REMEDIATED on NEWLY ELIGIBLE DATES ONLY (independent) ===")
    view_new = sum_new[(sum_new["mode"] == "independent") & (sum_new["bucket"] == "all")]
    for row in view_new.itertuples(index=False):
        print(f"  {row.family:8s} {row.label:12s} tp={row.target:>4s} sl={row.stop:>4s} "
              f"days={row.days_in_denom:3d} trades={row.trades:4d} "
              f"net={row.net:+9.2f} /day={row.net_per_day if row.net_per_day is not None else 0:+6.2f}  "
              f"incomplete={row.trades_incomplete:3d}")

    # Full remediated universe (already in summary_remediated.csv) — just print primary all
    print("\n=== REMEDIATED FULL UNIVERSE (bucket=all; eligible days per family) ===")
    rem_all = pd.read_csv(REM_RESULTS / "summary_remediated.csv")
    v = rem_all[(rem_all.bucket_scheme == "all") & (rem_all["mode"] == "independent")].copy()
    v = v.set_index(["family", "label", "target", "stop"])
    for key in PRIMARY:
        if key not in v.index: continue
        row = v.loc[key]
        if isinstance(row, pd.DataFrame): row = row.iloc[0]
        print(f"  {key[0]:8s} {key[1]:12s} tp={key[2]:>4s} sl={key[3]:>4s} "
              f"days={int(row.days_in_denom):3d} trades={int(row.trades):4d} "
              f"complete={int(row.trades_complete):4d} incomplete={int(row.trades_incomplete):4d}  "
              f"net={row.net:+9.2f} /day={row.net_per_day:+6.2f} PF={row.profit_factor if row.profit_factor else 0:.3f} "
              f">=100p={int(row.days_ge_100)}")

    print(f"\nWrote: compare_identical_dates.csv, compare_new_dates_only.csv")


if __name__ == "__main__":
    main()
