"""Markdown tables from pma_stp_trace.py output (trace.json + evidence.jsonl). Research only; no profit figures.

  python pma_stp_report.py <name> [<name> ...]  -> out/pma/<name>/trace.md
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pma as P  # noqa: E402

OUT = HERE / "out" / "pma"
TAG = {P.V_TICK: "T", P.V_BAR: "B", P.V_WATCH_C: "C", P.V_FOUNDATION: "F", P.V_CONTEXT: "X", P.V_PRICE: "S"}
AB = {"supported": "**SUP**", "contradicted": "**CON**", "unresolved": "unres"}
CAB = {"support": "S", "contradict": "C", "unresolved": "U"}


def ev(e):
    if not e:
        return "–"
    return f"{e['kind']} {e['t'][11:19]} [{TAG.get(e['validation'], '?')}]"


def num(x):
    return "–" if x is None else f"{float(x):.1f}"


def short(sid):
    return sid[:2] + sid.split("-")[-2] + "-" + sid.split("-")[-1] if sid.count("-") >= 2 else sid


def render(name):
    d = json.loads((OUT / name / "trace.json").read_text())
    evs = defaultdict(list)
    for line in open(OUT / name / "evidence.jsonl"):
        e = json.loads(line)
        evs[e["scenario"]].append(e)
    sc = d["scenarios"]
    md = [f"# PMA trace of sequential STP decisions: {name}", "",
          f"Window {d['window'][0]} – {d['window'][1]}; M5 bars with recorded ticks: {d['tick_bars']} "
          f"(including the 7-day warm-up). Frozen watcher sha256 {d['frozen_watcher_sha256'][:8]}…, K={d['watcher_k']}.",
          "", "PMA verdict for each scenario the decision rests on (P: = the plan's own scenario, M: = the movement's "
          "scenario), read before the decision's tick. **SUP** supported, **CON** contradicted, unres unresolved. "
          "Evidence tags: T tick-derived (not independently validated, validation B pending), B bar-only (no recorded "
          "ticks), C frozen watcher at the M5 close (validation C for frame legs; scenario use not validated), F "
          "foundation M5 swing structure, X hourly range reading (context). Context 1d/4h/1h = the shared observer's "
          "premise_evidence for the decision's direction (S/C/U), not part of the PMA verdict. Trace only: no STP "
          "rule is changed and nothing here counts as a trade.", ""]
    days = defaultdict(list)
    for r in d["decisions"]:
        days[r["t"][:10]].append(r)
    for day, rows in sorted(days.items()):
        md += [f"## {day}", "", "| time UTC | STP decision | dir | scenario | PMA | defining evidence | last contradicting "
               "| progress / remaining pips | 1d/4h/1h | detail |", "|---|---|---|---|---|---|---|---|---|---|"]
        keeps = defaultdict(Counter)
        for r in rows:
            p = r.get("pma") or {}
            ctx = r.get("ctx") or {}
            c = "/".join(CAB.get(ctx[tf]["verdict"], "–") for tf in ("1d", "4h", "1h")) if ctx else "–"
            if r["what"].startswith("keep"):
                for sid, a in p.items():
                    if sid.startswith("P:"):
                        keeps[sid][a["verdict"]] += 1
                continue
            if not p:
                md.append(f"| {r['t'][11:19]} | {r['what']} | {r.get('dir') or ''} | – | – | – | – | – | {c} | "
                          f"{(r.get('detail') or '')[:70]} |")
            for sid, a in p.items():
                md.append(f"| {r['t'][11:19]} | {r['what']} | {r.get('dir') or a['direction']} | {short(sid)} | "
                          f"{AB[a['verdict']]} ({a['state'][:6]}) | {ev(a['defining_evidence'])} | "
                          f"{ev(a['last_contradicting'])} | {num(a['progress_pips'])} / {num(a['remaining_pips'])} | {c} | "
                          f"{(r.get('detail') or '')[:70]} |")
        if keeps:
            md += ["", "Keeps (15-minute and hourly evaluations that kept a plan current), PMA verdict of the plan's "
                   "own scenario at each keep:", "", "| plan | supported | contradicted | unresolved |", "|---|---|---|---|"]
            for sid, cn in sorted(keeps.items()):
                md.append(f"| {short(sid)} | {cn['supported']} | {cn['contradicted']} | {cn['unresolved']} |")
        md.append("")
    kinds = Counter((e["kind"], e["relation"], TAG.get(e["validation"], "?")) for es in evs.values() for e in es)
    md += ["## Evidence produced (all scenarios)", "", "| kind | relation | tag | count |", "|---|---|---|---|"]
    md += [f"| {k} | {r} | {t} | {n} |" for (k, r, t), n in sorted(kinds.items())]
    md += ["", f"Scenarios: {len(sc)} ({sum(1 for s in sc if s.startswith('P:'))} plans, "
               f"{sum(1 for s in sc if s.startswith('M:'))} movements)."]
    (OUT / name / "trace.md").write_text("\n".join(md) + "\n")
    return md


def evidence_between(name, sid, a, b):
    out = []
    for line in open(OUT / name / "evidence.jsonl"):
        e = json.loads(line)
        if e["scenario"] == sid and a <= e["t"][:19] <= b:
            out.append(e)
    return out


if __name__ == "__main__":
    for n in sys.argv[1:]:
        render(n)
        print("written", OUT / n / "trace.md")
