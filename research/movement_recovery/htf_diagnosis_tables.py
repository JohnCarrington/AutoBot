"""Markdown evidence tables from out/htf_diagnosis/htf_diagnosis.json (htf_diagnosis.py). Diagnosis only; post hoc.

    python htf_diagnosis_tables.py OUT_DIR
"""
from __future__ import annotations

import json
import statistics as stx
import sys
from datetime import datetime
from pathlib import Path

BLOCKS = {"1d": [("D-A", "2026-03-02", "2026-06-29"), ("D-B", "2026-06-29", "2026-10-30T22")],
          "1w": [("W-A", "2023-01-01", "2023-12-31"), ("W-B", "2026-03-01", "2026-10-30T22")]}
SHORT = {"dominant_reversal": "REV", "correction": "corr", "minor_swing": "minor", "continuation": "trend",
         "no_prior_structure": "no-hist", "no_c1_campaign": "no-C1", "open_at_data_end": "open"}


def d10(x):
    return "" if not x else x[:10]


def mark(v):
    return "carried" if v["carried_in"] else ("yes" if v["recognised"] else "missed")


def ext(e):
    return "never (in run)" if not e else f"{d10(e['at'])} ({e['days']} d, {e['pips']:+.1f} p)"


def main(out):
    out = Path(out)
    d = json.loads((out / "htf_diagnosis.json").read_text())
    md = ["# HTF recognition diagnosis: evidence tables (generated; POST HOC diagnosis, not a score)", ""]
    for tf in ("1d", "1w"):
        sc = d["scales"][tf]
        legs = sc["legs"]
        for name, a, b in BLOCKS[tf]:
            blk = sc["blocks"][name]
            md += [f"## {name} ({tf}) reference legs", "",
                   "Planner lens = P-B12 on the reference's own swings + P-B10/11 close break, hindsight; C1 lens = "
                   "leg origin is a native C1 campaign origin on this scale (daily also: the independent research's "
                   "H4 C1 later-block origin inside the origin candle). Ranks = hindsight Williams rank of origin/end "
                   "pivot (0 = not a Williams pivot). Validation columns are the stored scored result, unchanged. "
                   "'S reaches' = first time the shared reading shows the leg direction after the leg start, up to "
                   "the next dominant reversal (C1 lens), post hoc.", "",
                   "| leg start | end | dir | origin -> end | ranks | planner lens | C1 lens | protect (brk close) | "
                   "S / B1 / C1 in leg | S at start (obs, prot) | S reaches | C1 reaches | mechanism |",
                   "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
            for L in legs:
                if L["start"] not in blk["legs_detail"]:
                    continue
                v = L["validation"]
                pr = L["protecting"]["price"] if L["protecting"] else ""
                bk = d10(L["protect_break_close"])
                c1l = SHORT.get(L["label_c1_lens"], L["label_c1_lens"])
                if L.get("external_h4_c1_origin_here"):
                    c1l += " (ext H4 origin)"
                e = L["extended_recognition_c1_lens_post_hoc"]
                md.append(f"| {d10(L['start'])} | {d10(L['end'])} | {L['direction']} | {L['origin']} -> {L['target']} | "
                          f"W{L['rank_origin']}/W{L['rank_end']} | {SHORT.get(L['label'], L['label'])} "
                          f"({L['structural_class']}) | {c1l} | {pr}{' (' + bk + ')' if bk else ''} | "
                          f"{mark(v['S'])} / {mark(v['B1'])} / {mark(v['C1'])} | {L['state_at_start']} "
                          f"({L['observed_at_start']}, {L['protected_at_start'] or '-'}) | {ext(e['S'])} | "
                          f"{ext(e['C1'])} | {L['mechanism']} |")
            md += ["", "Counts (S outcome | label), planner lens: " + json.dumps(blk["counts"], sort_keys=True), "",
                   "Counts (S outcome | label), C1 lens: " + json.dumps(blk["counts_c1_lens"], sort_keys=True), ""]
        # every change of the shared reading inside the blocks
        md += [f"## {tf}: every change of the shared reading inside the blocks", "",
               "| block | time (availability) | reading | rule (change) | protected / broken level | reference leg in "
               "force (dir, planner / C1 lens) | hindsight dominant (planner / C1) |", "|---|---|---|---|---|---|---|"]
        runs = sc["provider_runs"]
        c1o = sorted((x["campaign_origin"].replace(" ", "T"), x["new_direction"].lower()) for x in sc["c1_states"])
        prev = None
        for k, r in enumerate(runs):
            if prev is not None and r["direction"] == prev["direction"]:
                prev = r
                continue
            blkname = next((n for n, a, b in BLOCKS[tf] if a <= r["asof"] < b), None)
            prev = r
            if blkname is None:
                continue
            L = next((x for x in legs if x["start"] <= r["asof"] < x["end"]), None)
            if L is None:
                leg_s, dom_p = "-", "-"
            else:
                leg_s = f"{d10(L['start'])} {L['direction']} ({SHORT.get(L['label'], L['label'])} / " \
                        f"{SHORT.get(L['label_c1_lens'], L['label_c1_lens'])})"
                dom_p = L["direction"] if L["label"] == "dominant_reversal" else L["dominant_before"]
            dom_c = next((dn for o, dn in reversed(c1o) if o <= r["asof"]), "none")
            lvl = r["protected"] or ""
            if r["change"] == "confirmed_protection_break":
                lvl = "broke " + str(runs[k - 1]["protected"])
            md.append(f"| {blkname} | {r['asof'][:16]} | {r['direction']} | {r['change']} (obs {r['observed']}) | "
                      f"{lvl} | {leg_s} | {dom_p} / {dom_c} |")
        md += ["", f"## {tf}: unresolved intervals after a confirmed protection break (all stored history)", "",
               "| break (availability) | previous | broken level (pivot) | ended | how | days | market min | "
               "decisions inside by observed sequence | of which directional but planner `broken` |",
               "|---|---|---|---|---|---|---|---|---|"]
        for iv in sc["unresolved"]:
            md.append(f"| {iv['break_at'][:16]} | {iv['previous']} | {iv['broken_level']} ({d10(iv['broken_pivot'])}) | "
                      f"{(iv['end_at'] or '')[:16]} | {iv['ended_by']} | {iv['days']} | {iv['market_min']} | "
                      f"{json.dumps(iv['blockers'], sort_keys=True)} | "
                      f"{iv['blocker_detail']['observed_directional_but_planner_broken']} |")
        days = [iv["days"] for iv in sc["unresolved"]]
        md += ["", f"{len(days)} intervals; days min {min(days)}, median {stx.median(days)}, max {max(days)}; ended "
               f"by re-establishing the prior direction: "
               f"{sum('prior_direction_reestablished' in iv['ended_by'] for iv in sc['unresolved'])}, by the opposite "
               f"direction: {sum('opposing' in iv['ended_by'] for iv in sc['unresolved'])}.", ""]
    (out / "tables.md").write_text("\n".join(md) + "\n")


if __name__ == "__main__":
    main(sys.argv[1])
