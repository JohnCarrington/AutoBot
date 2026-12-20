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
sys.path.insert(0, str(HERE.parents[1]))
from pma import evidence as P  # noqa: E402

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
    md += six_steps(d) + news_section(d) + strategy_section(d)
    kinds = Counter((e["kind"], e["relation"], TAG.get(e["validation"], "?")) for es in evs.values() for e in es)
    md += ["## Evidence produced (all scenarios)", "", "| kind | relation | tag | count |", "|---|---|---|---|"]
    md += [f"| {k} | {r} | {t} | {n} |" for (k, r, t), n in sorted(kinds.items())]
    md += ["", f"Scenarios: {len(sc)} ({sum(1 for s in sc if s.startswith('P:'))} plans, "
               f"{sum(1 for s in sc if s.startswith('M:'))} movements)."]
    (OUT / name / "trace.md").write_text("\n".join(md) + "\n")
    return md


def six_steps(d):
    """Roadmap 7.1 steps 1-6 for every plan STP entered or initiated a movement from."""
    pr = d.get("prospective") or {}
    if not pr:
        return []
    acted = []
    for r in d["decisions"]:
        if r["what"] in ("STP entry",) or r["what"].startswith("movement initiated"):
            if r.get("plan") and r["plan"] not in acted:
                acted.append(r["plan"])
    md = ["## The decision sequence per acted plan (roadmap 7.1 steps 1-6)", "",
          "Step 1-2 and 4 are the planner's own published fields copied into the shared record (planner/prospective.py,"
          " producer C3); step 3 is the existing news/calendar.py expected direction, a forecast only; step 5 is the "
          "PMA movement status of the plan's own scenario at each STP decision; step 6 is STP's own execution and "
          "management (approved Build 2 rules, unchanged).", ""]
    for pid in acted:
        r = pr.get(pid)
        if not r:
            continue
        st = dict(r["structure"])
        md += [f"### {pid}", "",
               f"1. Structure: dominant {st.get('dominant_direction')}, condition {st.get('condition')}, 4h "
               f"{st.get('h4_direction')}; daily: {st.get('daily_structure')}.",
               f"2. Anticipated: {r['direction']} ({r['opportunity']}: {r['expected_movement']}); origin "
               f"{r['origin_price']} ({r['origin_level']}); zone {r['entry_zone'][0]}-{r['entry_zone'][1]} "
               f"{r['entry_zone'][2]}; destinations intermediate {r['intermediate']}, primary {r['destination']}, "
               f"extended {r['extended']}; turning locations "
               + ", ".join(f"{x['price']} ({x['provenance']})" for x in r["turning_locations"][:6])
               + ("; projection candidates " + ", ".join(f"{x['price']} ({x['provenance']})"
                                                         for x in r["projection_candidates"]) if
                  r["projection_candidates"] else "") + f"; credibility {r['credibility']}.",
               "3. News (forecast only): " + ("; ".join(f"{n['release_utc'][5:16]} {n['direction']} ({n['reason'][:80]})"
                                                       for n in r["news"]) or "no big release in the window: unresolved") + ".",
               f"4. Entry zone {r['entry_zone'][0]}-{r['entry_zone'][1]}, invalidation (hourly close) "
               f"{r['invalidation_close']}, structure break {r['structure_break_close']}, destination "
               f"{r['destination']}; reward to invalidation {r['reward_to_invalidation']}, TDST reward to risk "
               f"{r['tdst_reward_to_risk']} (existing calculations, no threshold).", "5-6. PMA status at each STP decision:", ""]
        for x in d["decisions"]:
            a = (x.get("pma") or {}).get("P:" + pid)
            if a and not x["what"].startswith("keep") and x["what"] != "issue":
                de = a.get("defining_evidence") or {}
                md.append(f"   - {x['t'][5:19]} {x['what']}: **{a.get('movement_status')}** ({de.get('kind')} "
                          f"{(de.get('t') or '')[11:19]})")
        md.append("")
    return md


def news_section(d):
    if not d.get("news"):
        return []
    md = ["## Releases: forecast (news/calendar.py) beside the PMA-observed response", "",
          "Forecast = the existing expected direction (forecast vs previous, headline precedence). Price before = last "
          "chart-side price before the release; after = at the end of the existing big-news no-new-trades window. The "
          "stored calendar is a later snapshot: forecast revisions and the actual's availability time are not recorded "
          "there, so point-in-time availability of the forecast is not proven (actual and surprise: news build).", "",
          "| release | forecast | price before | after | actual move | forecast vs move | plan | plan dir | forecast vs plan |"
          " PMA before | PMA after | response evidence |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for n in d["news"]:
        for p in n["plans"]:
            md.append(f"| {n['release_utc'][5:16]} | {n['forecast_direction']} | {n['price_before']} | {n['price_after']} "
                      f"| {n['actual_move']} | {n['forecast_vs_actual'] or '–'} | {short(p['scenario'])} | {p['direction']} "
                      f"| {p['forecast_relation']} | {(p['before'] or {}).get('movement_status')} | "
                      f"{(p['after'] or {}).get('movement_status')} | "
                      + ", ".join(f"{t} {k}" for t, k, _ in p["reaction_evidence"][:4]) + " |")
    return md + [""]


def strategy_section(d):
    si = d.get("strategy_ideas") or []
    if not si:
        return []
    c = defaultdict(Counter)
    for x in si:
        att = x.get("attachment") or {}
        k = "none" if att.get("record") == "no anticipated movement" else (x.get("record_pma") or {}).get(
            "movement_status") or "record, no scenario"
        c[x["strategy"]][k] += 1
    md = ["## Other active strategies: their live ideas attached to the shared record (recording only)", "",
          "Live ideas of 14-18 Dec (production journal, read only) attached to the sequential STP Build 2 plan current "
          "in the idea's direction at that moment (or 'no anticipated movement'); the record's PMA status at the idea; "
          "for ideas that traded, the strategy's own stop/take profit, reward to risk by the existing formula, and the "
          "PMA status of the idea's own scenario when its trade closed. No behaviour is changed.", "",
          "| strategy | ideas | no anticipated movement | record status at idea |", "|---|---|---|---|"]
    for k, cn in sorted(c.items()):
        md.append(f"| {k} | {sum(cn.values())} | {cn.get('none', 0)} | "
                  + ", ".join(f"{s} {n}" for s, n in cn.most_common() if s != "none") + " |")
    md += ["", "| time | strategy | dir | record | entry | stop | target | R:R own | R:R vs record | record PMA at idea | "
           "own PMA at close |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for x in si:
        if not x["traded"]:
            continue
        a, ac = x["attachment"], x.get("at_close") or {}
        md.append(f"| {x['t'][5:19]} | {x['strategy']} | {x['direction']} | {short('P:' + a['record']) if a['record'] != 'no anticipated movement' else 'none'} "
                  f"| {a['entry']} | {a['stop']} | {a['target'] or '–'} | {a['reward_to_risk'] or '–'} | "
                  f"{a['record_reward_to_risk'] or '–'} | {(x.get('record_pma') or {}).get('movement_status') or '–'} | "
                  f"{ac.get('movement_status') or '–'} ({(ac.get('defining_evidence') or {}).get('kind') or ''}) |")
    return md + [""]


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
