"""The report: first line the verdict; then what is not covered; then each day. Results also as plain data, for comparison."""
from __future__ import annotations
import json
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from acceptance import judge as J
from acceptance.days import BROKER, CONDITIONS, DAYS, NO_DAY_YET, NOT_TESTED, OFF
P = {True: "PASS", False: "**FAIL**", None: "n/a"}


def windows(inputs: Path, day):
    """The big releases as the deployed calendar code lists them for the day, from the frozen calendar."""
    from config.settings_loader import load_settings
    from news.calendar import big_news_windows
    s = load_settings(switches_from=Path("/opt/autobot/.env")).for_pair("GBPUSD")
    ev = json.loads((inputs / "data/news/calendar.json").read_text())["events"]
    return big_news_windows(s, "GBPUSD", day.t0, day.t0 + timedelta(days=1), ev), s


def make(out: Path, inputs: Path, notes: list, replayed: float, used, shared: float = 0):
    days = {d: J.Day(out / d, inputs, d) for d in DAYS}; req = []; md = {d: [] for d in DAYS}; results = {"requirements": {}, "trades": {}, "recognised": {}}

    def need(day, name, ok, seen): req.append((day, name, ok, seen)); results["requirements"][f"{day} {name}"] = ok; return f"| {name} | {P[ok]} | {seen} |"
    s, adj, where = None, {}, {}
    for d, y in days.items():
        w, s = windows(inputs, y); m = md[d]; pips = sum(D(t["closed"]["pips"]) for t in y.trades if t["closed"]); conds = [c for c in CONDITIONS if c["day"] == d]
        won = sum(D(t["closed"]["pips"]) > 0 for t in y.trades if t["closed"])
        m.append(f"## {y.t0:%A %d %B %Y}\n\n**{len(y.trades)} trades, {won} won, net {pips:+.1f} pips.** {', '.join(c['name'] for c in conds)}.\n")
        m.append("### What the market did, and whether AutoBot recognised it\n")
        table = []
        for c in conds:
            seen = J.recognised(y, c); a, b = (y.at(x) for x in c["window"]); half = a + (b - a) / 2; m.append(f"**{c['name']}, {c['window'][0]} to {c['window'][1]}.** {c['market']}\n")
            if seen:
                for r in seen:
                    when = f"first at {J.hm(r['first'])}" + (f", {r['share']}% of the window" if r["share"] is not None else f": \"{r['said']}\"") if r["first"] else "never in the window"
                    m.append(f"- {r['layer']} ({' / '.join(r['names'])}): {when}")
                    results["recognised"][f"{d} {c['name']} {r['layer']}"] = J.hm(r["first"]) if r["first"] else None
                where[c["name"]] = [d, None, None]
                good = [r for r in seen if r["first"] and r["first"] <= half]
                table.append(need(d, f"{c['name']}: recognised", bool(good), f"{len(good)} of {len(seen)} layers by the middle of the window ({J.hm(half)})" + (f"; first {min(good, key=lambda r: r['first'])['layer']} at {J.hm(min(r['first'] for r in good))}" if good else "")))
                where[c["name"]][1] = bool(good); m.append("")
            ok, seen_ = J.condition_trade(y, c, w); where.setdefault(c["name"], [d, None, None])[2] = ok
            if ok is not None: table.append(need(d, f"{c['name']}: " + {"enter": "entered with the move", "enter and hold": "entered and held", "range": "traded between the boundaries", "failed breakout": "did not buy after the failure", "no reversal": "not mistaken for a reversal", "news": "news restrictions kept"}[c["trade"]], ok, seen_))
        for name, ok, seen_ in [] if any(c["trade"] == "news" for c in conds) else J.news(y, w): table.append(need(d, name, ok, seen_))
        faults = [(t, J.check_trade(y, t)) for t in y.trades]; bad = [(t, f) for t, f in faults if f]
        table.append(need(d, "Trades handled correctly on the ticks", not bad, f"{len(y.trades) - len(bad)} of {len(y.trades)} trades with no fault" + "".join(f"; {t['strategy']} {J.hm(J.T(t['opened_utc']))}: {', '.join(f)}" for t, f in bad)))
        full = [(t, J.full_pips(y, t)) for t in y.trades]; full = [(t, f) for t, f in full if f is not None]
        adj[d] = sum((f - D(t["closed"]["pips"]) for t, f in full), D(0))
        if full: m[0] += f"\nWith the refused half closes counted as not done, as live: {pips + adj[d]:+.1f} pips (" + ", ".join(f"{t['strategy']} {J.hm(J.T(t['opened_utc']))} {f:+.1f} instead of {D(t['closed']['pips']):+.1f}" for t, f in full) + ").\n"
        ra = J.refused_actions(y); table.append(need(d, "Trade manager's instructions carried out", not ra, "all" if not ra else f"{len(ra)} not carried out: " + "; ".join(f"{x['time_utc'][11:16]} {x['strategy']} {x['decision']} ({x['why'][:90]})" for x in ra[:6])))
        m += ["### Requirements\n", "| Requirement | Result | What was seen |", "|---|---|---|", *table, ""]
        for x in w: m.append(f"News: {J.hm(x.release_utc)} {x.country} {x.event}: expected direction for GBP/USD **{x.direction}** ({x.direction_reason}).")
        m += ["", "### When AutoBot's reading changed\n", "| Time | Market regime | Hourly structure | 5-minute analyser | 4-hour |", "|---|---|---|---|---|"]
        f = lambda x: f"{x[0]} {x[1]}" if x[1] in ("up", "down") else str(x[0])
        for t, now in J.timeline(y): m.append(f"| {J.hm(t)} | " + " | ".join(f(x) for x in now) + " |")
        m.append(f"\nShare of the day, 5-minute analyser: " + ", ".join(f"{f(k)} {v}%" for v, k in J.share(y, "analyser")[:6]) + ".")
        m += ["", "### Trades\n", "| Opened | Strategy | Side | Price | Closed | Price | Pips | Best | Why opened | How it closed |", "|---|---|---|---|---|---|---|---|---|---|"]
        for t in y.trades:
            c = t["closed"] or {}; results["trades"].setdefault(d, []).append([t["strategy"], t["direction"], t["opened_utc"], t["open_price"], c.get("closed_utc"), c.get("close_price"), c.get("pips")])
            clean = lambda x, n: (x or "").replace("|", "/").replace("\n", " ")[:n]
            m.append(f"| {J.hm(J.T(t['opened_utc']))} | {t['strategy']} | {t['direction']} | {t['open_price']} | {J.hm(J.T(c['closed_utc'])) if c else 'open'} | {c.get('close_price')} | {D(c.get('pips') or 0):+.1f} | {c.get('best_pips')} | {clean(t['reason'].split(': ', 1)[-1], 150)} | {clean(c.get('close_reason'), 110)} |")
        m += ["", f"### Moves of {J.PIP_LEG} pips or more, 06:00 to 20:30\n", "| From | To | Move | AutoBot |", "|---|---|---|---|"]
        for o in J.opportunities(y):
            say = ", ".join(f"{t['strategy']} {J.hm(J.T(t['opened_utc']))} ({D((t['closed'] or {}).get('pips') or 0):+.1f})" for t in o["trades"]) if o["trades"] else \
                "**missed**; " + ("; ".join(f"{a} refused {n}x: {r[:110]}" for a, n, r in o["refused"][:3]).replace("|", "/") if o["refused"] else "no idea in this direction")
            m.append(f"| {J.hm(o['start'])} at {o['low']:.1f} | {J.hm(o['end'])} at {o['high']:.1f} | {o['way']} {o['pips']:.1f} | {say} |")
        m.append("")
    comp = J.components(list(days.values())); failed = [r for r in req if r[2] is False]; total = sum(D(t["closed"]["pips"]) for y in days.values() for t in y.trades if t["closed"]); n = sum(len(y.trades) for y in days.values())
    for c in comp: results["requirements"][f"component {c[0]}"] = c[4] == "operated"
    ref = Path(__file__).with_name("reference.json"); diff = []
    if ref.exists():
        o = json.loads(ref.read_text())
        for k in sorted(o["requirements"].keys() | results["requirements"].keys()):
            a, b = o["requirements"].get(k), results["requirements"].get(k)
            if a != b: diff.append(f"- {'**Worked before, does not now**' if a and not b else 'Changed'}: {k} ({a} before, {b} now)")
        for d in DAYS:
            a, b = ([tuple(x) for x in z["trades"].get(d, [])] for z in (o, json.loads(json.dumps(results))))
            for x in a: diff += [f"- {d}: trade no longer made or changed: {x}"] if x not in b else []
            for x in b: diff += [f"- {d}: new or changed trade: {x}"] if x not in a else []
        diff += [f"- {k}: recognised {o['recognised'].get(k)} before, {results['recognised'].get(k)} now" for k in sorted(o["recognised"].keys() | results["recognised"].keys()) if o["recognised"].get(k) != results["recognised"].get(k)]
    first = f"{'FAILED' if failed else 'PASSED'}: {len(req) - len(failed)} of {len(req)} requirements met over {len(DAYS)} days; {n} trades, {total:+.1f} pips; replay and report {used():.0f} s of the 900 s allowed."
    b = ["# Functional acceptance test\n", f"With the refused half closes counted as not done, as live, the total is {total + sum(adj.values()):+.1f} pips.\n" if any(adj.values()) else "", *[f"**Note.** {x}\n" for x in notes], "## Market conditions\n", "| Condition | Day | Recognised | Traded or behaved as required |", "|---|---|---|---|",
         *[f"| {k} | {v[0]} | {P[v[1]]} | {P[v[2]]} |" for k, v in where.items()], *[f"| {k} | no day yet | | |" for k in NO_DAY_YET], "", "## Requirements not met\n"]
    b += [f"- {d}, {name}: {seen}" for d, name, ok, seen in req if ok is False] or ["None."]
    b += ["", "## Compared with the reference run\n", *(diff or ["Nothing has changed." if ref.exists() else "No reference run is recorded yet."]), "", "## Not covered\n"]
    b += [f"- No day yet: {', '.join(NO_DAY_YET)}."] + [f"- **Not functionally tested:** {a}: {why}." for a, _, why in NOT_TESTED]
    b += [f"- **Not functionally tested:** {a}: off ({k.upper()})." if not getattr(s.switches, k) else f"- **{a} is now on ({k.upper()}) and this test has no check for it yet.**" for a, k in OFF] + [f"- **Not functionally tested:** {BROKER[0]}: {BROKER[1]}."]
    b += ["", "## Components\n", "| Component | Decided | Took effect | First example | Result |", "|---|---|---|---|---|"] + [f"| {a} | {x} | {y} | {z.replace('|', '/')} | {r} |" for a, x, y, z, r in comp]
    b += ["", "## Days\n", "| Day | Trades | Net pips | Requirements met |", "|---|---|---|---|"]
    for d, y in days.items(): q = [r for r in req if r[0] == d]; b.append(f"| {d} | {len(y.trades)} | {sum(D(t['closed']['pips']) for t in y.trades if t['closed']):+.1f} | {sum(r[2] is not False for r in q)} of {len(q)} |")
    b.append(f"| **Total** | {n} | {total:+.1f} | {len(req) - len(failed)} of {len(req)} |\n")
    for d in DAYS: b += md[d]
    b += ["## Time\n", f"Shared preparation {shared:.0f} s; all days replayed after {replayed:.0f} s; report {used() - replayed:.0f} s.\n", "```"] + [y.result.split("\n  opened")[0] for y in days.values()] + ["```"]
    import re
    body = re.sub(r"\bIG's\b", "the broker's", "\n".join(b)); body = re.sub(r"\bIG\b", "the broker", body)
    return first, body + "\n", results, bool(failed)
