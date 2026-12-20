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
from news import calendar as NC  # noqa: E402
from planner import prospective as PROS  # noqa: E402  (the one record module; the planner is its only producer)

STRATS = ("breakout", "slow grind", "level reversal", "range trade", "Momentum", "LSR", "EMA pullback")
from pma import evidence as P  # noqa: E402
from movement import Reference  # noqa: E402

OUT = HERE / "out" / "pma"
CTX = ("1d", "4h", "1h")


def T(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def D(x):
    return Decimal(str(x))


def record_of(r: dict) -> dict:
    """Roadmap 7.3 prospective-movement record of one STP plan: read-only EXTRACTION of fields the planner already
    published (planner/assess.py, planner/projection); nothing is computed here."""
    o, p, inv, z = r.get("observations") or {}, r.get("projection") or {}, r.get("invalidation") or {}, r["entry_zone"]
    d = r.get("destinations") or {}
    td = {}
    for tf, sides in (p.get("td") or {}).items():
        for side, v in (sides or {}).items():
            if isinstance(v, dict) and v.get("tdst"):
                td[f"{tf} {side}"] = dict(tdst=v.get("tdst"), risk=v.get("risk"), risk_intact=v.get("risk_intact"))
    rx = {tf: {q: v.get(q) for q in ("q10", "q25", "q50", "q75", "q90")} for tf, v in
          (p.get("reversal_extent") or {}).items() if isinstance(v, dict)}
    r2 = p.get("r2") or {}
    return dict(
        step1_structure=dict(dominant_direction=r.get("dominant_direction"), condition=r.get("condition"),
                             h4_direction=(r.get("six_factors") or {}).get("2_higher_timeframe_direction"),
                             daily_structure=o.get("daily_structure"), h4_last_swing=r.get("h4_last_swing"),
                             structure_reference=inv.get("structure_reference"),
                             source="planner/assess.py (STP's own structure, P-STP-IND)"),
        step2_anticipated=dict(direction=r["trade"], opportunity=r.get("opportunity"),
                               expected_movement=r.get("expected_movement"), origin=r.get("reference_entry"),
                               entry_zone=[z["low"], z["high"], z.get("class")], reachability=r.get("reachability"),
                               destinations={k: (d[k] or {}).get("price") for k in ("intermediate", "primary", "extended")
                                             if k in d and d[k]},
                               turning_locations=[dict(price=x.get("price"), provenance=x.get("source"),
                                                       rank=x.get("rank")) for x in d.get("ranked", [])],
                               projection_candidates=((p.get("uses") or {}).get("R1") or {}).get("pi_candidates"),
                               projection_switches={k: v.get("applied") for k, v in (p.get("uses") or {}).items()
                                                    if isinstance(v, dict) and v.get("on")},
                               td=td, reversal_extent=rx, fib_ahead=p.get("fib_ahead"),
                               source="planner destinations + planner/projection (STP_PROJECTION_* as recorded)"),
        step4_entry_invalidation_rr=dict(entry_zone=[z["low"], z["high"]], zone_break_close=inv.get("zone_break_close"),
                                         structure_break_close=inv.get("structure_break_close"),
                                         destination_primary=(d.get("primary") or {}).get("price"),
                                         reward_to_invalidation=o.get("reward_to_invalidation"),
                                         tdst_stop=dict(applied=r2.get("applied"), tdst=r2.get("tdst"),
                                                        trade_zone_break_close=r2.get("trade_zone_break_close"),
                                                        reward_to_risk=r2.get("reward_to_risk"),
                                                        reason=r2.get("reason")),
                                         source="planner/assess.py reward_to_invalidation; planner/projection r2 "
                                                "reward_to_risk (existing calculations; no threshold added here)"))


def load_day(d: Path):
    """Scenarios (adds/ends) and decisions of one STP day window, from the approved build's replay records."""
    trades = json.loads((d / "trades.json").read_text())
    w_end = T(trades["end"])
    issued = {}
    for line in open(d / "issued.jsonl"):
        r = json.loads(line)
        issued.setdefault(r["id"], r)
    scen, ends, decs = [], [], []
    records = {pid: record_of(r) for pid, r in issued.items()}
    cur_tl = []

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
            cur_tl.append((T(t), {"up": e.get("BUY"), "down": e.get("SELL")}))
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
    return scen, ends, decs, dict(window=[trades["start"], trades["end"]], ticks=trades.get("ticks")), records, \
        dict(issued=issued, current=cur_tl, w_end=w_end)


def main(argv):
    name, a, b = argv[0], T(argv[1]), T(argv[2])
    scen, ends, decs, windows, records = [], [], [], [], {}
    opts = {}
    if "--ideas" in argv:
        i = argv.index("--ideas")
        opts["ideas"], opts["trades"] = argv[i + 1], argv[i + 2]
        argv = argv[:i] + argv[i + 3:]
    issued_all, cur_tl, w_end_of = {}, [], {}
    for d in argv[3:]:
        s, e, dd, w, rec, extra = load_day(Path(d))
        issued_all.update(extra["issued"])
        w_end_of.update({pid: extra["w_end"] for pid in extra["issued"]})
        cur_tl += extra["current"]
        records.update(rec)
        scen += s
        ends += e
        decs += dd
        windows.append(dict(dir=d, **w))
    decs = sorted((x for x in decs if a <= T(x["t"]) <= b), key=lambda x: (T(x["t"]), x.get("kind", "")))
    # one time-ordered queue: (time, order, action, payload); scenario adds before snapshots before ends
    q = [(s.known_at, 0, "add", s) for s in scen if a <= s.known_at <= b]
    q += [(T(x["t"]), 1, "snap", i) for i, x in enumerate(decs)]
    q += [(t, 2, "end", (sid, why)) for t, sid, why in ends if a <= t <= b]
    ns = news_settings()
    after = timedelta(minutes=ns.news.big_news_no_new_trades_after_minutes)
    releases = NC.time_directions(ns, "GBPUSD", a, b)
    q += [(td.release_utc, 3, "news", (i, "before")) for i, td in enumerate(releases)]
    q += [(td.release_utc + after, 3, "news", (i, "after")) for i, td in enumerate(releases)]
    news_snaps = {}
    # the shared prospective-movement records (planner/prospective.py: the planner is the only producer), each with
    # the existing news forecasts for the releases between its creation and the end of its day window
    PR = {}
    for pid, r in issued_all.items():
        k0 = T(r["created_utc"])
        fc = [td for td in releases if k0 <= td.release_utc < w_end_of[pid]]
        PR[pid] = PROS.from_plan(r, PROS.news_forecasts(fc))
    cur_tl.sort(key=lambda x: x[0])
    cur_t = [x[0] for x in cur_tl]

    def current_at(t):
        i = bisect_right(cur_t, t) - 1
        ids = cur_tl[i][1] if i >= 0 else {}
        return {d: PR.get(ids.get(d)) if ids.get(d) else None for d in ("up", "down")}

    ideas, idea_trades = [], {}
    if opts:
        tr = json.load(open(opts["trades"])) if opts["trades"].endswith(".json") else \
            [json.loads(x) for x in open(opts["trades"])]
        for x in tr:
            if x.get("event") == "closed" and x.get("strategy") in STRATS:
                idea_trades.setdefault((x["strategy"], x["direction"], x["opened_utc"][:16]), x)
        for line in open(opts["ideas"]):
            x = json.loads(line)
            if x.get("strategy") in STRATS and a <= T(x["time_utc"]) <= b:
                ideas.append(x)
        for i, x in enumerate(ideas):
            t = T(x["time_utc"])
            trd = idea_trades.get((x["strategy"], x["direction"], x["time_utc"][:16])) if x.get("allowed") else None
            x["_trade"] = trd
            q.append((t, 1, "idea", i))
            if trd:
                sid = f"I:{x['strategy']}:{x['time_utc']}"
                try:
                    sc_ = P.Scenario(x["strategy"], sid, P.direction_of(x["direction"]), t,
                                     Reference(D(trd["entry_price"]), t, f"{x['strategy']} entry"),
                                     destination=Reference(D(trd["take_profit_price"]), t, f"{x['strategy']} take profit")
                                     if trd.get("take_profit_price") else None,
                                     invalidation=Reference(D(trd["stop_price"]), t, f"{x['strategy']} stop"),
                                     stop=Reference(D(trd["stop_price"]), t, f"{x['strategy']} stop"))
                    q.append((t, 0, "add", sc_))
                    if trd.get("closed_utc") and T(trd["closed_utc"]) <= b:
                        q.append((T(trd["closed_utc"]), 1, "ideaclose", i))
                        q.append((T(trd["closed_utc"]), 2, "end", (sid, "the strategy's trade closed")))
                    x["_sid"] = sid
                except (ValueError, KeyError, TypeError, ArithmeticError) as err:
                    x["_skip"] = str(err)
    idea_snaps = {}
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
            elif act in ("idea", "ideaclose"):
                x_ = ideas[x]
                if act == "idea":
                    cur = current_at(at)
                    trd = x_.get("_trade")
                    att = PROS.attach(x_["strategy"], at, x_["direction"], x_["entry_price"], cur,
                                      stop=trd and trd.get("stop_price"), target=trd and trd.get("take_profit_price"))
                    rid = "P:" + att.record
                    idea_snaps[(x, "idea")] = dict(attachment=PROS.asdict(att),
                                                   record_pma=pm.assess(rid) if rid in pm.states else None)
                else:
                    sid = x_.get("_sid")
                    idea_snaps[(x, "close")] = pm.assess(sid) if sid in pm.states else None
            elif act == "news":
                news_snaps[x] = dict(price=None if pm.last_price is None else str(pm.last_price),
                                     price_t=None if pm.last_price_t is None else pm.last_price_t.isoformat(),
                                     plans={sid: {k: a_[k] for k in ("movement_status", "verdict", "evidence_count")}
                                            | {"defining": (a_["defining_evidence"] or {}).get("kind")}
                                            for sid in pm.states if pm.states[sid].ended is None
                                            for a_ in [pm.assess(sid)]})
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
    news = []
    for i, td in enumerate(releases):
        bf, af = news_snaps.get((i, "before"), {}), news_snaps.get((i, "after"), {})
        moved = None
        if bf.get("price") and af.get("price"):
            dp = Decimal(af["price"]) - Decimal(bf["price"])
            moved = "up" if dp > 0 else "down" if dp < 0 else "unchanged"
        rows_ = []
        for sid, v in (bf.get("plans") or {}).items():
            sc_ = pm.states[sid].sc
            fc = ("no direction" if td.direction in (NC.NO_DIRECTION, NC.IN_LINE) else
                  "forecast with the anticipated movement" if NC_DIR[td.direction] == sc_.direction else
                  "forecast against the anticipated movement")
            evs = [e.as_dict() for e in pm.evidence(sid) if td.release_utc <= e.t <= td.release_utc + after
                   and e.defining]
            rows_.append(dict(scenario=sid, direction=sc_.direction, forecast_relation=fc, before=v,
                              after=(af.get("plans") or {}).get(sid),
                              reaction_evidence=[(e["t"][11:19], e["kind"], e["relation"]) for e in evs]))
        news.append(dict(release_utc=td.release_utc.isoformat(), forecast_direction=td.direction,
                         forecast_reason=td.reason, releases=[dict(event=w.event, currency=w.currency,
                                                                   direction=w.direction, estimate=w.estimate,
                                                                   prev=w.prev) for w in td.releases],
                         reaction_window_minutes=int(after.total_seconds() // 60),
                         price_before=bf.get("price"), price_before_t=bf.get("price_t"), price_after=af.get("price"),
                         price_after_t=af.get("price_t"), actual_move=moved,
                         forecast_vs_actual=None if moved is None or td.direction not in NC_DIR else
                         ("same direction" if td.direction == moved else "different"),
                         plans=rows_))
    (out / "trace.json").write_text(json.dumps(dict(
        schema=P.SCHEMA, window=[a.isoformat(), b.isoformat()], stp_windows=windows, tick_bars=ob.tick_bars,
        frozen_watcher_sha256=P.FROZEN_WATCHER_SHA256, watcher_k=pm.k,
        scenarios={sid: dict(strategy=st.sc.strategy, direction=st.sc.direction, known_at=st.sc.known_at,
                             origin=st.sc.origin.price, destination=None if st.sc.destination is None else
                             st.sc.destination.price, invalidation=None if st.sc.invalidation is None else
                             st.sc.invalidation.price, approach_first=st.sc.approach_first, note=st.sc.note)
                   for sid, st in pm.states.items()},
        records=records, prospective={k: v.to_dict() for k, v in PR.items()}, news=news, decisions=rows,
        strategy_ideas=[dict(t=x["time_utc"], strategy=x["strategy"], direction=x["direction"],
                             entry=x["entry_price"], allowed=x.get("allowed"), blocked_by=(x.get("blocked_by") or "")[:160],
                             traded=bool(x.get("_trade")), skip=x.get("_skip"),
                             **(idea_snaps.get((i, "idea")) or {}), at_close=idea_snaps.get((i, "close")))
                        for i, x in enumerate(ideas)]), indent=1, default=str))
    with open(out / "evidence.jsonl", "w") as f:
        for sid, st in pm.states.items():
            for e in st.events:
                f.write(json.dumps(e.as_dict()) + "\n")
    print(json.dumps(dict(decisions=len(rows), scenarios=len(pm.states), tick_bars=ob.tick_bars,
                          evidence=sum(len(s.events) for s in pm.states.values()))))


NC_DIR = {"up": "up", "down": "down"}


def news_settings():
    """The pair settings with the news folder pointed at this worktree's read-only copy of the calendar
    (data/news), so news.table.UnmatchedLog can never write into the production data folder."""
    from config.settings_loader import _Section
    import adapters as A
    s = A.settings()
    items = {k: v for k, v in vars(s.news).items() if k != "_name"}
    items["folder"] = str(HERE.parents[1] / "data" / "news")

    class _S:
        news = _Section("news", items)

        def __getattr__(self, k):
            return getattr(s, k)
    return _S()


def _bisect_left(xs, t):
    from bisect import bisect_left
    return bisect_left(xs, t)


if __name__ == "__main__":
    main(sys.argv[1:])
