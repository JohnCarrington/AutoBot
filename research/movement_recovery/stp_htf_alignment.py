"""Sequential STP decisions against the five-scale higher-timeframe reading (owner, 19 Dec 2026: "connect the sequential
STP to the higher-timeframe reading (weekly, daily, 4-hour, 1-hour, 5-minute) in the research worktree. STP's approved
rules stay exactly as they are. Show, moment by moment on 17 and 18 December, what the higher-timeframe reading said at
each STP decision and whether it supported or contradicted it.")

Read only. The STP decisions come from the production build's replay records (branch stp-sequential-movement-20261219,
switches on; ~/research/stp_seq_build2_20261219): movement events (initiated, concluded, completion close, at
destination, break pending/restored, invalidated), every STP order sent, and every exit of an STP trade. Nothing here
changes, gates or delays any of them.

The reading at each decision is the five-scale observer (htf_context.py, Build 1, unchanged) fed the same stored ticks,
read on the tick BEFORE the decision's tick (what was known at that moment). Each frame's verdict for the decision's
direction is Build 1's premise contract, unchanged (htf_context.premise_evidence: support / contradict / unresolved,
with the defining event). The weekly reading is research context only and shown unresolved when it is (owner, 19 Dec):
its verdict is "unresolved" whenever the weekly structure itself is mixed, unknown or range, whatever its last leg.

  python stp_htf_alignment.py <name> <start ISO> <end ISO> <decisions.jsonl> [<trades.json>] [...more pairs]
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import htf_context as H  # noqa: E402

OUT = HERE / "out" / "stp_htf"
FR = ("1w", "1d", "4h", "1h", "5m")
UP = {"BUY": "up", "SELL": "down", "buy": "up", "sell": "down"}


def P(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def decisions(dec_path, trades_path=None):
    """Every STP decision with its time, what it was and the direction whose premise it acts on."""
    out = []
    for line in open(dec_path):
        d = json.loads(line)
        k = d.get("kind")
        if k == "STP movement":
            ev = d["event"]
            m = d.get("movement") or {}
            if ev == "initiated":
                out.append(dict(t=d["time_utc"], what=f"movement initiated ({d.get('cause')})", dir=m.get("dir"),
                                plan=m.get("origin"), detail=f"zone {m.get('zone')}, primary {m.get('primary')}"))
            elif ev == "concluded":
                out.append(dict(t=d["time_utc"], what=f"movement concluded by {d.get('by')} at {d.get('at')}",
                                dir=d.get("direction"), plan=d.get("origin"), detail="the concluded movement's direction"))
            elif ev in ("completion close", "at destination", "break pending", "break restored", "invalidated"):
                out.append(dict(t=d["time_utc"], what=ev, dir=(d.get("direction") or "").upper() or None,
                                plan=d.get("origin") or d.get("trade"), detail=str(d.get("price") or d.get("close") or "")))
        elif k == "order" and d.get("strategy") == "STP structural" and d.get("result") == "opened":
            out.append(dict(t=d["time_utc"], what="STP entry", dir=d.get("direction"), plan=d.get("opportunity"),
                            detail=f"at {d.get('level')}"))
    if trades_path:
        for tr in json.load(open(trades_path))["trades"]:
            for x in tr["decisions"]:
                if x["kind"] in ("open",) or not x.get("at"):
                    continue
                out.append(dict(t=x["at"], what=f"STP exit: {x['kind']}", dir=tr["direction"], plan=tr["opportunity"],
                                detail=f"{x['price']} ({x['why'][:60]})"))
    for o in out:
        o["dir"] = (o["dir"] or "").upper() or None
    out = sorted(out, key=lambda o: o["t"])
    by_plan = {}
    for o in out:                                        # events without a direction take their movement's (origin plan)
        if o["what"].startswith("movement initiated"):
            by_plan[o["plan"]] = o["dir"]
        elif not o["dir"]:
            o["dir"] = by_plan.get(o["plan"])
    return out


def main(argv):
    name, a, b = argv[0], P(argv[1]), P(argv[2])
    rest = argv[3:]
    decs = []
    i = 0
    while i < len(rest):
        dp = rest[i]
        tp = rest[i + 1] if i + 1 < len(rest) and rest[i + 1].endswith(".json") else None
        decs += decisions(dp, tp)
        i += 2 if tp else 1
    decs = [d for d in decs if a <= P(d["t"]) <= b]
    times = sorted({P(d["t"]) for d in decs})
    snaps: dict = {}
    hold = {}

    def attach(ob):
        q = ob.quote
        state = {"i": 0}

        def take(t):
            snaps[t] = {"frames": ob.side_by_side(),
                        "premise": {tf: {dr: H.premise_evidence(ob, tf, dr) for dr in ("up", "down")} for tf in FR}}

        def quote(t, bid, offer):
            while state["i"] < len(times) and times[state["i"]] <= t:
                take(times[state["i"]])                  # everything known BEFORE this tick
                state["i"] += 1
            q(t, bid, offer)
        ob.quote = quote
        hold["state"], hold["take"] = state, take
        ob.local = None
        return ob

    orig = H.attach_local
    H.attach_local = attach
    try:
        ob, _ = H.run(a, b, warm=timedelta(days=7), ticks=True, local=True)
    finally:
        H.attach_local = orig
    st = hold["state"]
    while st["i"] < len(times):                          # decisions after the last tick
        hold["take"](times[st["i"]])
        st["i"] += 1
    rows = []
    for d in decs:
        sn = snaps[P(d["t"])]
        dr = UP.get(d["dir"]) if d["dir"] else None
        row = dict(d)
        for tf in FR:
            fr = sn["frames"][tf]
            pe = sn["premise"][tf][dr] if dr else None
            v = pe["verdict"] if pe else None
            if tf == "1w" and fr["structure"] in ("mixed", "unknown", "range", None) and v is not None:
                v = "unresolved"                         # owner, 19 Dec: weekly unresolved is shown as unresolved
            row[tf] = dict(verdict=v, leg=fr["leg"], structure=fr["structure"],
                           phase=fr["phase"], protected=fr["protected"], extreme=fr["extreme"],
                           evidence=None if not pe or not pe["evidence"] else
                           {k: pe["evidence"].get(k) for k in ("t", "kind", "price")})
        rows.append(row)
    out = OUT / name
    out.mkdir(parents=True, exist_ok=True)
    (out / "alignment.json").write_text(json.dumps(rows, indent=1, default=str))
    md = [f"# Sequential STP decisions against the five-scale reading: {name}\n",
          "Verdict per frame for the decision's own direction (Build 1 premise contract): S support, C contradict, "
          "U unresolved. Read on the tick before the decision. Weekly: research context only.\n",
          "| time UTC | decision | dir | plan | 1w | 1d | 4h | 1h | 5m | detail |", "|---|---|---|---|---|---|---|---|---|---|"]
    ab = {"support": "S", "contradict": "C", "unresolved": "U", None: "–"}
    for r in rows:
        cells = [f"{ab[r[tf]['verdict']]} ({r[tf]['structure'] if tf == '1w' else r[tf]['leg'] or '–'}/{r[tf]['phase']})"
                 for tf in FR]
        md.append(f"| {r['t'][5:19].replace('T', ' ')} | {r['what']} | {r['dir'] or ''} | {(r['plan'] or '')[-8:]} | "
                  + " | ".join(cells) + f" | {r['detail'][:50]} |")
    (out / "alignment.md").write_text("\n".join(md) + "\n")
    print(len(rows), "decisions")


if __name__ == "__main__":
    main(sys.argv[1:])
