"""
Loss breakdown from exp_A_B_C_D_per_day.csv + exp_B_entries.csv + exp_C_entries.csv.

For each day, match every causal entry to at most one oracle leg
(greedy first-come first-matched, same side, causal entry within the leg's
time range). Then classify:

  MISSED_OPPORTUNITY  — oracle leg with no causal match. Loss = leg.A_pnl.
  LATE_ENTRY          — matched pair. Loss = leg.A_pnl − causal.B_pnl.
                        (How much profit was already gone by the time we fired.)
  EXIT_SHORTFALL      — matched pair. Loss = causal.B_pnl − causal.D_pnl.
                        (How much more we could have captured from our actual
                         entry if we had held better.)
  FALSE_POSITIVE_COST — unmatched causal entries. Loss = −causal.D_pnl summed.
                        (Negative D_pnl on FPs adds to loss; positive D_pnl
                         subtracts. Can be net positive = helpful.)

Check: A − D ≈ MISSED + LATE_ENTRY + EXIT_SHORTFALL + FALSE_POSITIVE_COST
(approximate because of EOD / window boundary interactions; residual
reported).

We also split by session_class (COMPLETE / PARTIAL / FRAGMENT) so results
for Sunday fragments and holiday half-days are reported separately.
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd

RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")


def match_and_score(day_leg_rows: pd.DataFrame, day_causal_rows: pd.DataFrame) -> dict:
    """Return per-day aggregates and a list of per-entry match rows."""
    # Build oracle leg time ranges — use leg's hindsight entry and exit idx (we do not
    # have these in exp_C; use the selected_legs.csv's entry_ns..exit_ns span).
    missed = 0.0
    late = 0.0
    exit_short = 0.0
    fp = 0.0

    # Oracle rows: date, entry_idx, entry_ns, side, A_pnl, C_pnl (causal exit from oracle entry)
    # Causal rows: date, entry_idx, entry_ns, side, B_pnl, D_pnl, D_reason

    # Need the oracle leg END time to define the matching window — the exp_C file has
    # entry_ns only. We'll merge with selected_legs for the end_ns.
    # Done by caller; here we expect day_leg_rows to have end_ns column.

    legs = day_leg_rows.sort_values("entry_ns").reset_index(drop=True)
    causals = day_causal_rows.sort_values("entry_ns").reset_index(drop=True)

    matched_leg_mask = np.zeros(len(legs), dtype=bool)
    matched_causal_mask = np.zeros(len(causals), dtype=bool)
    pairs: list[dict] = []

    for ci, c in causals.iterrows():
        c_side = int(c["side"]); c_ns = int(c["entry_ns"])
        for li, leg in legs.iterrows():
            if matched_leg_mask[li]: continue
            if int(leg["side"]) != c_side: continue
            if c_ns < int(leg["entry_ns"]): continue
            if c_ns > int(leg["exit_ns"]): continue
            # match
            matched_leg_mask[li] = True
            matched_causal_mask[ci] = True
            late_i = float(leg["A_pnl"] - c["B_pnl"])
            exit_i = float(c["B_pnl"] - c["D_pnl"])
            late += late_i
            exit_short += exit_i
            pairs.append({
                "date": c["date"],
                "leg_A": float(leg["A_pnl"]),
                "causal_B": float(c["B_pnl"]),
                "causal_D": float(c["D_pnl"]),
                "late_entry_loss": late_i,
                "exit_shortfall_loss": exit_i,
                "D_reason": int(c["D_reason"]),
            })
            break

    # Unmatched oracle legs -> MISSED
    for li, leg in legs.iterrows():
        if not matched_leg_mask[li]:
            missed += float(leg["A_pnl"])

    # Unmatched causal entries -> FALSE
    for ci, c in causals.iterrows():
        if not matched_causal_mask[ci]:
            fp += -float(c["D_pnl"])  # loss = -D_pnl so a losing FP contributes positive loss

    return {
        "missed": missed,
        "late_entry": late,
        "exit_shortfall": exit_short,
        "false_positive": fp,
        "matched_pairs": pairs,
        "n_legs": len(legs),
        "n_matched_legs": int(matched_leg_mask.sum()),
        "n_causal": len(causals),
        "n_matched_causal": int(matched_causal_mask.sum()),
    }


def main() -> int:
    day_df = pd.read_csv(RESULTS / "exp_A_B_C_D_per_day.csv")
    causal_df = pd.read_csv(RESULTS / "exp_B_entries.csv")
    oracle_df = pd.read_csv(RESULTS / "exp_C_entries.csv")
    legs_src = pd.read_csv(RESULTS / "selected_legs.csv")
    # oracle_df has entry_ns = tick timestamp; selected_legs has entry_ns = 5-min bar start.
    # Build a per-date-per-side leg list (with its bar-level time range) from selected_legs
    # and pair each oracle_df row (same date, same side, in order) with the corresponding leg.
    oracle_df = oracle_df.sort_values(["date", "entry_ns"]).reset_index(drop=True)
    legs_src = legs_src.sort_values(["date", "entry_bar"]).reset_index(drop=True)
    # Within each (date), both should have the same count — reverse_engineer emitted one
    # c_row per leg, in the same order. Pair positionally.
    oracle_df["leg_entry_ns"] = np.nan
    oracle_df["leg_exit_ns"] = np.nan
    # Group-wise positional pairing
    o_grp = oracle_df.groupby("date").cumcount()
    l_grp = legs_src.groupby("date").cumcount()
    oracle_df["_pos"] = o_grp
    legs_src["_pos"] = l_grp
    merged = oracle_df.merge(
        legs_src[["date", "_pos", "entry_ns", "exit_ns"]].rename(
            columns={"entry_ns": "leg_entry_ns_m", "exit_ns": "leg_exit_ns_m"}),
        on=["date", "_pos"], how="left",
    )
    oracle_df_m = merged.drop(columns=["_pos"])
    oracle_df_m["leg_entry_ns"] = oracle_df_m["leg_entry_ns_m"]
    oracle_df_m["leg_exit_ns"]  = oracle_df_m["leg_exit_ns_m"]
    # Session class
    sess = pd.read_csv(RESULTS / "session_classes.csv")[["date", "session_class"]]
    day_df = day_df.merge(sess, on="date", how="left")
    day_df["year"] = day_df["date"].str.slice(0, 4)

    agg_rows = []
    pair_rows = []
    for date in day_df["date"]:
        legs_today = oracle_df_m[oracle_df_m["date"] == date][
            ["leg_entry_ns", "leg_exit_ns", "side", "A_pnl"]
        ].dropna(subset=["leg_exit_ns"]).rename(
            columns={"leg_entry_ns": "entry_ns", "leg_exit_ns": "exit_ns"})
        causals_today = causal_df[causal_df["date"] == date][
            ["date", "entry_ns", "side", "B_pnl", "D_pnl", "D_reason"]
        ]
        if len(legs_today) == 0 and len(causals_today) == 0:
            continue
        r = match_and_score(legs_today, causals_today)
        agg_rows.append({
            "date": date,
            "missed_loss":        r["missed"],
            "late_entry_loss":    r["late_entry"],
            "exit_shortfall_loss":r["exit_shortfall"],
            "false_positive_loss":r["false_positive"],
            "n_oracle_legs":      r["n_legs"],
            "n_matched_legs":     r["n_matched_legs"],
            "n_causal_entries":   r["n_causal"],
            "n_matched_causal":   r["n_matched_causal"],
        })
        pair_rows.extend(r["matched_pairs"])

    agg = pd.DataFrame(agg_rows).merge(day_df[["date", "year", "session_class",
                                                  "A_total", "B_total", "C_total", "D_total"]],
                                         on="date", how="left")
    agg["check_sum"] = (agg["missed_loss"] + agg["late_entry_loss"]
                       + agg["exit_shortfall_loss"] + agg["false_positive_loss"])
    agg["A_minus_D"] = agg["A_total"] - agg["D_total"]
    agg["residual"]  = agg["A_minus_D"] - agg["check_sum"]
    agg.to_csv(RESULTS / "attribution_breakdown.csv", index=False)
    pd.DataFrame(pair_rows).to_csv(RESULTS / "attribution_pairs.csv", index=False)

    # Headline
    print("=" * 70)
    print("OPPORTUNITY-LOSS BREAKDOWN (mean pips/day)")
    print("=" * 70)
    cols = ["A_total", "B_total", "C_total", "D_total",
            "missed_loss", "late_entry_loss", "exit_shortfall_loss", "false_positive_loss",
            "A_minus_D", "check_sum", "residual"]
    print("\n--- by year ---")
    print(agg.groupby("year")[cols].mean().round(2).to_string())
    print("\n--- by session_class ---")
    print(agg.groupby("session_class")[cols].mean().round(2).to_string())
    print("\n--- by (year, session_class) ---")
    print(agg.groupby(["year", "session_class"])[cols].mean().round(2).to_string())

    # Match-rate
    print("\n--- matching statistics ---")
    agg["match_rate_legs"] = agg["n_matched_legs"] / agg["n_oracle_legs"].replace(0, np.nan)
    agg["match_rate_causal"] = agg["n_matched_causal"] / agg["n_causal_entries"].replace(0, np.nan)
    print(f"mean legs matched (out of produced):    {agg['match_rate_legs'].mean():.1%}")
    print(f"mean causal entries matched to a leg:   {agg['match_rate_causal'].mean():.1%}")

    # Exit-reason distribution
    pairs = pd.DataFrame(pair_rows)
    if len(pairs):
        print("\n--- exit reason of MATCHED causal trades ---")
        reason_map = {0: "TP", 1: "SL", 2: "EOD", 4: "SESSION_END"}
        pairs["reason_name"] = pairs["D_reason"].map(reason_map)
        print(pairs["reason_name"].value_counts().to_string())
        # Also non-matched causal trades' reasons
    all_causal = causal_df.copy()
    all_causal["matched"] = all_causal.apply(
        lambda r: any((p["date"] == r["date"]) for p in pair_rows), axis=1  # coarse
    )
    reason_map = {0: "TP", 1: "SL", 2: "EOD", 4: "SESSION_END"}
    all_causal["reason_name"] = all_causal["D_reason"].map(reason_map)
    print("\n--- exit reason of ALL causal trades ---")
    print(all_causal["reason_name"].value_counts().to_string())

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
