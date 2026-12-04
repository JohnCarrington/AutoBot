"""Research 4 (owner's brief, 4 Dec 2026): simultaneous BUY and SELL STP recommendations. Read-only.

Rebuilds STP's live opportunities every 5 minutes from STP's own journal (issued.jsonl + recommendations.jsonl, the
production copy taken 4 Dec 04:3x UTC), exactly as Stage B / C2 see them: status WAITING or ACTIVE (Watch & Wait).
For every BUY/SELL pair live at the same time it records how their entry zones relate:
  overlap   the zones share price (strict overlap, not edge only);
  touch     not overlapping, but within STP's own 3-pip touch allowance ([rejection] near_level_within_pips): an
            entry at one zone has "reached" the other by C2's rule;
  apart     further apart (opposing recommendations at different prices; context only).
and the pair's facts: identity, opportunity type, expected movement, dominant direction, invalidation prices, how and
when each ended, and the price path while both were live. Writes pairs.json and timeline.json.
"""
import json, os, re, sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

R = os.path.dirname(os.path.abspath(__file__))
SNAP = "/home/autobot/research/remaining_travel_20261204/snap"
PL = os.path.join(SNAP, "planner", "GBPUSD")
NEAR = 3.0


def P(x):
    return datetime.fromisoformat(str(x).replace("Z", "+00:00"))


ISSUED = {}
for l in open(os.path.join(PL, "issued.jsonl")):
    o = json.loads(l)
    ISSUED[o["id"]] = o
EVENTS = [json.loads(l) for l in open(os.path.join(PL, "recommendations.jsonl"))]
END = ("invalidated", "completed", "superseded")
ST = {"waiting": "WAITING", "active": "ACTIVE", "broken": "BROKEN", "created": "CANDIDATE"}

# 5m chart candles (sell price) for the price path
C5 = {}
import csv, gzip, glob
for f in sorted(glob.glob(os.path.join(SNAP, "candles", "GBPUSD", "5m", "2026-1[12]-*.csv*"))):
    op = gzip.open if f.endswith(".gz") else open
    with op(f, "rt") as fh:
        for row in csv.DictReader(fh):
            t = P(row.get("start_utc") or row.get("start") or row.get("time"))
            def g(k):
                for kk in (f"sell_{k}", f"bid_{k}", k):
                    if kk in row and row[kk] not in ("", None):
                        return float(row[kk])
            C5[t] = (g("open"), g("high"), g("low"), g("close"))
T = sorted(C5)


def run():
    opp, out, ends = {}, [], {}
    t = P(EVENTS[0]["time_utc"]).replace(second=0, microsecond=0)
    t -= timedelta(minutes=t.minute % 5)
    stop = P(EVENTS[-1]["time_utc"]) + timedelta(minutes=5)
    i = 0
    while t <= stop:
        while i < len(EVENTS) and P(EVENTS[i]["time_utc"]) <= t:
            e = EVENTS[i]; i += 1
            k = e.get("id")
            if not k or not k.startswith("STP-"):
                continue
            ev = e["event"]
            if ev == "created" and k in ISSUED:
                o = ISSUED[k]
                d = o.get("destinations") or {}
                opp[k] = dict(id=k, trade=o["trade"], status="CANDIDATE", low=float(o["entry_zone"]["low"]),
                              high=float(o["entry_zone"]["high"]), cls=o["entry_zone"].get("class"),
                              kind=o.get("opportunity"), expect=o.get("expected_movement"),
                              dom=o.get("dominant_direction"), cond=o.get("condition"),
                              ref=(o["entry_zone"].get("reference") or {}).get("note"),
                              zbreak=float(o["invalidation"]["zone_break_close"]),
                              sbreak=float(o["invalidation"]["structure_break_close"]) if o["invalidation"].get("structure_break_close") else None,
                              inter=float(d["intermediate"]["price"]) if d.get("intermediate") else None,
                              prim=float(d["primary"]["price"]) if d.get("primary") else None,
                              created=o["created_utc"], ever_active=False)
                continue
            if k not in opp:
                continue
            o = opp[k]
            if ev in END:
                o["status"] = "ENDED"
                ends[k] = (e["time_utc"], ev, (e.get("why") or "")[:200])
            elif e.get("status") and ev != "lineage":
                o["status"] = e["status"]
            elif ev in ST:
                o["status"] = ST[ev]
            if o["status"] == "ACTIVE":
                o["ever_active"] = True
            if ev == "changed":
                m = re.search(r"zone edges ([\d.]+)-([\d.]+) to ([\d.]+)-([\d.]+)", e.get("why") or "")
                if m:
                    o["low"], o["high"] = float(m[3]), float(m[4])
                    o["zbreak"] = o["high"] + 3 if o["trade"] == "SELL" else o["low"] - 3
        live = [dict(o) for o in opp.values() if o["status"] in ("WAITING", "ACTIVE")]
        out.append((t, live))
        t += timedelta(minutes=5)
    return out, ends


def relation(b, s):
    if b["low"] < s["high"] and s["low"] < b["high"]:
        return "overlap", 0.0
    gap = s["low"] - b["high"] if s["low"] >= b["high"] else b["low"] - s["high"]
    return ("touch" if gap <= NEAR else "apart"), round(gap, 1)


timeline, ends = run()
pairs = {}
steps = defaultdict(lambda: defaultdict(int))
for t, live in timeline:
    buys = [o for o in live if o["trade"] == "BUY"]
    sells = [o for o in live if o["trade"] == "SELL"]
    kinds = set()
    for b in buys:
        for s in sells:
            rel, gap = relation(b, s)
            kinds.add(rel)
            key = (b["id"], s["id"])
            p = pairs.setdefault(key, dict(buy=b, sell=s, first=t, last=t, rel=set(), gap=gap, steps=0,
                                           statuses=set(), lows=[], highs=[]))
            p["last"], p["steps"] = t, p["steps"] + 1
            p["rel"].add(rel)
            p["gap"] = min(p["gap"], gap)
            p["statuses"].add(b["status"] + "/" + s["status"])
            p["buy_now"], p["sell_now"] = b, s
    day = t.strftime("%Y-%m-%d")
    steps[day]["all"] += 1
    if buys and sells:
        steps[day]["both"] += 1
    for k in ("overlap", "touch"):
        if k in kinds:
            steps[day][k] += 1
    if kinds & {"overlap", "touch"}:
        steps[day]["overlap_or_touch"] += 1

res = []
for (bid, sid), p in pairs.items():
    a, z = p["first"], p["last"] + timedelta(minutes=5)
    path = [C5[x] for x in T if a <= x < z and C5[x][1] is not None]
    res.append(dict(buy=bid, sell=sid, first=a.isoformat(), last=p["last"].isoformat(), minutes=p["steps"] * 5,
                    rel=sorted(p["rel"]), min_gap=p["gap"], statuses=sorted(p["statuses"]),
                    buy_zone=[p["buy_now"]["low"], p["buy_now"]["high"]], sell_zone=[p["sell_now"]["low"], p["sell_now"]["high"]],
                    buy_kind=p["buy"]["kind"], sell_kind=p["sell"]["kind"], buy_expect=p["buy"]["expect"], sell_expect=p["sell"]["expect"],
                    buy_dom=p["buy"]["dom"], sell_dom=p["sell"]["dom"], buy_cond=p["buy"]["cond"], sell_cond=p["sell"]["cond"],
                    buy_class=p["buy"]["cls"], sell_class=p["sell"]["cls"], buy_ref=p["buy"]["ref"], sell_ref=p["sell"]["ref"],
                    buy_zbreak=p["buy_now"]["zbreak"], sell_zbreak=p["sell_now"]["zbreak"],
                    buy_inter=p["buy"]["inter"], buy_prim=p["buy"]["prim"], sell_inter=p["sell"]["inter"], sell_prim=p["sell"]["prim"],
                    buy_created=p["buy"]["created"], sell_created=p["sell"]["created"],
                    buy_end=ends.get(bid), sell_end=ends.get(sid),
                    path_high=max((c[1] for c in path), default=None), path_low=min((c[2] for c in path), default=None),
                    open_price=path[0][0] if path else None))
res.sort(key=lambda r: r["first"])
json.dump(res, open(os.path.join(R, "pairs.json"), "w"), indent=1, default=str)
json.dump({d: dict(v) for d, v in steps.items()}, open(os.path.join(R, "timeline.json"), "w"), indent=1)
# compact live-state index for trade lookups: time -> live opportunities
json.dump({t.isoformat(): [dict(id=o["id"], trade=o["trade"], status=o["status"], low=o["low"], high=o["high"]) for o in live]
           for t, live in timeline}, open(os.path.join(R, "live_index.json"), "w"))
print(len(res), "pairs;", sum("overlap" in r["rel"] for r in res), "overlapping;", sum(r["rel"] == ["touch"] or ("touch" in r["rel"] and "overlap" not in r["rel"]) for r in res), "touch only")
tot = defaultdict(int)
for d, v in sorted(steps.items()):
    for k, x in v.items():
        tot[k] += x
print(dict(tot))
