"""PMA first consumer demonstration: sequential STP Build 2 (roadmap Build 2 variant C) as a RESEARCH TRACE.

Owner, 20 Dec 2026: "STP: retain the approved sequential movement design and demonstrate how PMA supports its
decisions." Nothing here changes STP, gates, delays or adds a trade: the STP decisions are read from the approved
build's own replay records (branch stp-sequential-movement-20261219 73d126d, both switches on, verified f0e6f15;
~/research/stp_seq_build2_20261219/amend/out/FP_w<day>), and simulated C authorisations are not counted anywhere.

For every STP plan event (issue, keep, movement initiated by terminal arrival / failed passage F1-F5, concluded,
completion close, at destination, break pending/restored, invalidated, entry, exit/management) it shows what the PMA
had observed, at that moment, for that plan's own scenario and for the movement's scenario: supported / contradicted /
unresolved, the defining evidence (with its validation label), the last contradicting evidence, and the shared
higher-timeframe reading (htf_context.premise_evidence 1h/4h/1d; context only, not part of the PMA verdict).

Scenarios come from STP's own premise only (no level added):
  plan  P:<id>  direction = trade; origin = entry zone near edge (BUY: zone high, SELL: zone low), approach first
                ("DOWN into support, then UP" / "UP into resistance, then DOWN"); destination = destinations.primary;
                invalidation = invalidation.zone_break_close (an hourly-close rule in STP: here a price fact only);
                structural reference = the entry zone's reference level. Known at created_utc; ends at the day
                window's end (22:00) or when STP invalidates it.
  movement M:<origin> direction = M dir; origin = the chart-side price at initiation (evidence bid); destination =
                primary; invalidation = zone_break; structural reference = the zone. Known at initiated_utc; ends at
                its conclusion / invalidation / the window end.

Reads are point in time: a decision at time T sees every tick before T and every M5 close at or before T (the same
convention as stp_htf_alignment.py). Ticks: broker ticks from 14 Dec 08:40; earlier bars have none and the PMA uses
the bar (labelled "bar-only"); STP's own replay used four synthetic ticks per bar there.

  python pma_stp_trace.py <name> <start ISO> <end ISO> <FP day dir> [...]
"""
from __future__ import annotations

import json
import sys
from bisect import bisect_right
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import htf_context as H  # noqa: E402
import pma as P  # noqa: E402
from movement import Reference  # noqa: E402

OUT = HERE / "out" / "pma"
CTX = ("1d", "4h", "1h")


def T(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def D(x):
    return Decimal(str(x))


def load_day(d: Path):
    """Scenarios (adds/ends) and decisions of one STP day window, from the approved build's replay records."""
    trades = json.loads((d / "trades.json").read_text())
    w_end = T(trades["end"])
    issued = {}
    for line in open(d / "issued.jsonl"):
        r = json.loads(line)
        issued.setdefault(r["id"], r)
    scen, ends, decs = [], [], []

    for pid, r in issued.items():
        at = T(r["created_utc"])
        z = r["entry_zone"]
        up = P.direction_of(r["trade"]) == "up"
        try:
            s = P.Scenario("STP structural", "P:" + pid, P.direction_of(r["trade"]), at,
                           Reference(D(z["high"] if up else z["low"]), at, f"STP entry zone near edge ({z['class']})"),
                           destination=Reference(D(r["destinations"]["primary"]["price"]), at, "STP primary destination"),
                           invalidation=Reference(D(r["invalidation"]["zone_break_close"]), at,
                                                  "STP zone break (hourly-close rule; price fact here)"),
                           structural_reference=Reference(D(z["reference"]["price"]), at,
                                                          f"{z['reference']['name']} ({z['reference']['timeframe']})"),
                           timeframe="1h", approach_first=True,
                           note=f"{r.get('opportunity')}: {r.get('expected_movement')}")
            scen.append(s)
            ends.append((w_end, "P:" + pid, "end of the day window"))
        except (ValueError, KeyError, TypeError) as e:
            decs.append(dict(t=r["created_utc"], what=f"plan {pid} not representable as a scenario: {e}",
                             scen=[], dir=r["trade"]))

    mov_of = {}
    for line in open(d / "movement.jsonl"):
        e = json.loads(line)
        ev, t = e["event"], e["time_utc"]
        if ev == "current plans":
            for side in ("SELL", "BUY"):
                pid = e.get(side)
                if pid:
                    why = e["why"][side]
                    decs.append(dict(t=t, what=("issue" if why == "issued" else f"keep ({why})"), dir=side,
                                     plan=pid, scen=["P:" + pid], kind="plan"))
        elif ev == "initiated":
            m = e["movement"]
            at = T(m["initiated_utc"])
            mid = f"M:{m['origin']}@{at.strftime('%H%M%S')}"
            mov_of.setdefault(m["origin"], []).append((at, mid))
            ev0 = m.get("evidence") or {}
            p0 = ev0.get("bid") or ev0.get("close")
            up = m["dir"] == "BUY"
            try:
                s = P.Scenario("STP structural", mid, P.direction_of(m["dir"]), at,
                               Reference(D(p0), at, f"STP movement initiation ({m['cause']}; "
                                                    f"{'bid' if ev0.get('bid') else 'hourly close'})"),
                               destination=Reference(D(m["primary"]), at, "STP primary destination"),
                               invalidation=Reference(D(m["zone_break"]), at, "STP zone break"),
                               structural_reference=Reference(D(m["zone"][1] if up else m["zone"][0]), at,
                                                              "STP origin zone near edge"),
                               timeframe="1h", note=f"cause: {m['cause']}")
                scen.append(s)
                ends.append((w_end, mid, "end of the day window"))
            except (ValueError, KeyError, TypeError) as x:
                decs.append(dict(t=t, what=f"movement {mid} not representable: {x}", scen=[], dir=m["dir"]))
            decs.append(dict(t=t, what=f"movement initiated ({m['cause']})", dir=m["dir"], plan=m["origin"],
                             scen=["P:" + m["origin"], mid], kind="movement",
                             detail=f"zone {m['zone']} primary {m['primary']} break {m['zone_break']}"))
        elif ev == "concluded":
            ev_ = e.get("evidence") or {}
            fx = "".join(f" {k}={ev_[k]}" for k in ("F1", "F2", "F3", "F4", "F5") if k in ev_)
            decs.append(dict(t=t, what=f"movement concluded by {e['by']} at {e['at'][-7:]}", dir=e["direction"],
                             plan=e["origin"], scen=["M?" + e["origin"], "P:" + e["at"]], kind="movement",
                             detail=(f"candle {ev_.get('candle_start_utc', '')[11:16]}-{ev_.get('candle_end_utc', '')[11:16]}"
                                     f" extreme {ev_.get('extreme')} close {ev_.get('close')} edge {ev_.get('edge')}{fx}"
                                     if "F1" in ev_ else f"tick {ev_.get('tick_utc', '')[11:23]}")))
            ends.append((T(t), "M?" + e["origin"], f"concluded by {e['by']}"))
        elif ev in ("at destination", "break pending", "break restored", "invalidated"):
            o = e.get("origin")
            decs.append(dict(t=t, what=ev, dir=e.get("direction"), plan=o,
                             scen=["M?" + o, "P:" + o], kind="movement",
                             detail=str(e.get("close") or e.get("note", ""))[:80]))
            if ev == "invalidated":
                ends.append((T(t), "M?" + o, "invalidated"))
                ends.append((T(t), "P:" + o, "invalidated"))
        elif ev == "completion close":
            decs.append(dict(t=t, what="completion close", dir=e["direction"].upper(), plan=None, trade=e["trade"],
                             scen=[], kind="management", detail=f"{e['price']} ({e['why'][:70]})"))
    for line in open(d / "decisions.jsonl"):
        e = json.loads(line)
        if e.get("kind") == "order" and e.get("strategy") == "STP structural" and e.get("result") == "opened":
            o = e["opportunity"]
            decs.append(dict(t=e["time_utc"], what="STP entry", dir=e["direction"].upper(), plan=o,
                             scen=["P:" + o, "M?" + o], kind="entry",
                             trade=e["reference"], detail=f"at {e['level']} ({e['stp_key']})"))
    tr_plan = {tr["reference"]: tr["opportunity"] for tr in trades["trades"] if tr["strategy"] == "STP structural"}
    for tr in trades["trades"]:
        if tr["strategy"] != "STP structural":
            continue
        for x in tr["decisions"]:
            if x.get("at"):
                decs.append(dict(t=x["at"], what=f"STP exit: {x['kind']}", dir=tr["direction"].upper(),
                                 plan=tr["opportunity"], trade=tr["reference"], kind="management",
                                 scen=["P:" + tr["opportunity"]], detail=f"{x['price']} ({x['why'][:70]})"))
    def movement(o, t):
        """The movement initiated from plan o that was in force at t (the latest initiated at or before t)."""
        ms = [mid for at, mid in mov_of.get(o, []) if at <= t + timedelta(seconds=1)]
        return ms[-1] if ms else None

    for dd in decs:                                   # a trade's own plan, then the movement in force from it
        if dd.get("trade") and not dd["scen"]:
            dd["scen"] = ["P:" + tr_plan.get(dd["trade"], "")]
        t = T(dd["t"])
        sc_ = []
        for sid in dd["scen"]:
            if sid.startswith("M?"):
                sid = movement(sid[2:], t)
            if sid and sid not in sc_:
                sc_.append(sid)
        for sid in list(sc_):
            if sid.startswith("P:") and movement(sid[2:], t) and movement(sid[2:], t) not in sc_:
                sc_.append(movement(sid[2:], t))
        dd["scen"] = sc_
        if dd["what"] == "issue":                     # the plan exists from its creation, not the cadence stamp
            r = issued.get(dd["plan"])
            if r and T(r["created_utc"]) > t:
                dd["t"] = r["created_utc"]
    ends = [(t, movement(sid[2:], t) if sid.startswith("M?") else sid, why) for t, sid, why in ends]
    ends = [x for x in ends if x[1]]
    return scen, ends, decs, dict(window=[trades["start"], trades["end"]], ticks=trades.get("ticks"))


def main(argv):
    name, a, b = argv[0], T(argv[1]), T(argv[2])
    scen, ends, decs, windows = [], [], [], []
    for d in argv[3:]:
        s, e, dd, w = load_day(Path(d))
        scen += s
        ends += e
        decs += dd
        windows.append(dict(dir=d, **w))
    decs = sorted((x for x in decs if a <= T(x["t"]) <= b), key=lambda x: (T(x["t"]), x.get("kind", "")))
    # one time-ordered queue: (time, order, action, payload); scenario adds before snapshots before ends
    q = [(s.known_at, 0, "add", s) for s in scen if a <= s.known_at <= b]
    q += [(T(x["t"]), 1, "snap", i) for i, x in enumerate(decs)]
    q += [(t, 2, "end", (sid, why)) for t, sid, why in ends if a <= t <= b]
    q.sort(key=lambda x: (x[0], x[1]))
    qt = [x[0] for x in q]
    holder, snaps, state = {}, {}, {"i": 0}

    def process(t, strict):
        ob, pm = holder["ob"], holder["pma"]
        j = (bisect_right(qt, t) if not strict else _bisect_left(qt, t))
        while state["i"] < j:
            at, _, act, x = q[state["i"]]
            state["i"] += 1
            if pm.clock is not None and at > pm.clock:
                pm.at(at)
            if act == "add":
                if x.identity not in pm.states:
                    pm.add(x)
            elif act == "end":
                if x[0] in pm.states:
                    pm.end(x[0], max(at, pm.clock), x[1])
            else:
                dd = decs[x]
                dr = P.direction_of(dd["dir"]) if dd.get("dir") else None
                row = {}
                for sid in dd["scen"]:
                    if sid in pm.states:
                        row[sid] = pm.assess(sid)
                ctx = {tf: H.premise_evidence(ob, tf, dr) for tf in CTX} if dr else {}
                snaps[x] = dict(pma=row, ctx={tf: dict(verdict=v["verdict"], phase=v["phase"], leg=v["leg"])
                                             for tf, v in ctx.items()})

    def attach(ob):
        pm = P.PMA(ob.s.market.points_per_pip)
        holder["ob"], holder["pma"] = ob, pm
        P.attach(pm, ob, before_tick=lambda t: process(t, False))
        f5 = ob.five_minute_close

        def five(c, ticks):
            if not ticks:
                process(c.end, True)       # bar-only: decisions before the bar's close see the previous close
            f5(c, ticks)
        ob.five_minute_close = five
        ob.local = None
        return ob

    orig = H.attach_local
    H.attach_local = attach
    try:
        ob, _ = H.run(a, b, warm=timedelta(days=7), ticks=True, local=True)
    finally:
        H.attach_local = orig
    process(b + timedelta(days=1), False)
    pm = holder["pma"]
    out = OUT / name
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for i, dd in enumerate(decs):
        rows.append(dict(dd, **snaps.get(i, {})))
    (out / "trace.json").write_text(json.dumps(dict(
        schema=P.SCHEMA, window=[a.isoformat(), b.isoformat()], stp_windows=windows, tick_bars=ob.tick_bars,
        frozen_watcher_sha256=P.frozen_watcher_sha(), watcher_k=pm.k,
        scenarios={sid: dict(strategy=st.sc.strategy, direction=st.sc.direction, known_at=st.sc.known_at,
                             origin=st.sc.origin.price, destination=None if st.sc.destination is None else
                             st.sc.destination.price, invalidation=None if st.sc.invalidation is None else
                             st.sc.invalidation.price, approach_first=st.sc.approach_first, note=st.sc.note)
                   for sid, st in pm.states.items()},
        decisions=rows), indent=1, default=str))
    with open(out / "evidence.jsonl", "w") as f:
        for sid, st in pm.states.items():
            for e in st.events:
                f.write(json.dumps(e.as_dict()) + "\n")
    print(json.dumps(dict(decisions=len(rows), scenarios=len(pm.states), tick_bars=ob.tick_bars,
                          evidence=sum(len(s.events) for s in pm.states.values()))))


def _bisect_left(xs, t):
    from bisect import bisect_left
    return bisect_left(xs, t)


if __name__ == "__main__":
    main(sys.argv[1:])
