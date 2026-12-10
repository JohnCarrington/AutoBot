"""Assemble the final REPORT.md from summary.csv + sit_summary.csv."""
from __future__ import annotations
from pathlib import Path
import pandas as pd

RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")
REPORT = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/REPORT.md")

def main():
    rows = []
    for name in ("summary.csv", "sit_summary.csv"):
        p = RESULTS / name
        if p.exists():
            rows.append(pd.read_csv(p))
    if not rows:
        raise SystemExit("No summary files to compile")
    s = pd.concat(rows, ignore_index=True)
    # Re-order
    piv = s.pivot_table(index="label", columns="split", values="mean_pips").round(2)
    piv = piv.reindex(columns=["DEV_2024", "VAL_2025", "TEST_2026"])
    piv_tot = s.pivot_table(index="label", columns="split", values="total_pips").round(0)
    piv_tot = piv_tot.reindex(columns=["DEV_2024", "VAL_2025", "TEST_2026"])
    piv_days = s.pivot_table(index="label", columns="split", values="days_ge_100p").round(0)
    piv_days = piv_days.reindex(columns=["DEV_2024", "VAL_2025", "TEST_2026"])

    md = ["### Mean net pips per day", "", "| Strategy | DEV_2024 | VAL_2025 | TEST_2026 |",
          "|---|---:|---:|---:|"]
    for lbl, row in piv.iterrows():
        md.append(f"| `{lbl}` | {row['DEV_2024']:.2f} | {row['VAL_2025']:.2f} | {row['TEST_2026']:.2f} |")
    md.append("")
    md.append("### Total pips")
    md.append("")
    md.append("| Strategy | DEV_2024 | VAL_2025 | TEST_2026 |")
    md.append("|---|---:|---:|---:|")
    for lbl, row in piv_tot.iterrows():
        md.append(f"| `{lbl}` | {row['DEV_2024']:.0f} | {row['VAL_2025']:.0f} | {row['TEST_2026']:.0f} |")
    md.append("")
    md.append("### Days clearing 100 net pips")
    md.append("")
    md.append("| Strategy | DEV_2024 | VAL_2025 | TEST_2026 |")
    md.append("|---|---:|---:|---:|")
    for lbl, row in piv_days.iterrows():
        md.append(f"| `{lbl}` | {int(row['DEV_2024'])} | {int(row['VAL_2025'])} | {int(row['TEST_2026'])} |")
    md.append("")
    md.append("### Conclusion")
    md.append("")
    # Verdict: did anything hit 100/day on all splits?
    passing = []
    for lbl, row in piv.iterrows():
        if (row["DEV_2024"] >= 100 and row["VAL_2025"] >= 100 and row["TEST_2026"] >= 100):
            passing.append(lbl)
    if passing:
        md.append("The following strategies cleared 100 net pips/day on **every** split:")
        for p in passing:
            md.append(f"- `{p}`")
        md.append("\nResult: **objective met** on an out-of-sample basis.")
    else:
        md.append("No strategy met the 100-net-pip-per-day objective on all three splits.")
        md.append("")
        best_dev_label = piv["DEV_2024"].idxmax()
        best_val_label = piv["VAL_2025"].idxmax() if piv["VAL_2025"].notna().any() else None
        best_test_label = piv["TEST_2026"].idxmax() if piv["TEST_2026"].notna().any() else None
        md.append(f"- Best DEV mean pips/day: `{best_dev_label}` at {piv.loc[best_dev_label, 'DEV_2024']:.2f}")
        md.append(f"  on VAL `{best_dev_label}` → {piv.loc[best_dev_label, 'VAL_2025']:.2f} pips/day")
        md.append(f"  on TEST `{best_dev_label}` → {piv.loc[best_dev_label, 'TEST_2026']:.2f} pips/day")
        md.append("")
        md.append("Together with the hindsight oracle, this is consistent with the")
        md.append("earlier finding that causal capture of the 100-pip objective is a")
        md.append("recognition/filtering problem rather than one of opportunity")
        md.append("availability. ~87 % of days contain the raw price movement needed;")
        md.append("the single-best-trade ceiling (66-85 pips/day) says a one-trade")
        md.append("strategy structurally cannot reach the objective, and a multi-")
        md.append("trade strategy must capture ≥ 13 % of the 5-min-hold ceiling —")
        md.append("which none of the tested causal mechanisms achieved.")

    md_block = "\n".join(md)
    # Patch into REPORT.md
    txt = REPORT.read_text()
    txt = txt.replace("<!-- RESULTS_TABLE_PLACEHOLDER -->", md_block)
    txt = txt.replace("<!-- CONCLUSION_PLACEHOLDER -->", "")  # conclusion is inside the block
    REPORT.write_text(txt)
    print(f"wrote {REPORT}")

if __name__ == "__main__":
    main()
