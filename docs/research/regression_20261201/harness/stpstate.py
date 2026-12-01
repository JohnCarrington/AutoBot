"""Rebuild STP's current.json as production had it at time t, from production's own journal (read-only copies in
snap/data/planner): issued.jsonl (each opportunity as issued) + recommendations.jsonl (every status, zone-edge,
lineage and data-gap event, in order). Zone-break price = far edge +/- 3 pips (true of all 79 issued records).
Lineage uncertain hours: taken from the final current.json, counted as present from the end of that hour + 1 hour
(no journal event records the marking; the hourly test count runs at the hour's end). Inference, stated in the report."""
import json, re, os
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

HERE = os.path.dirname(os.path.abspath(__file__))
PL = os.path.join(HERE, "snap", "data", "planner", "GBPUSD")
END = ("invalidated", "completed", "superseded")
ST = {"created": "CANDIDATE", "waiting": "WAITING", "active": "ACTIVE", "broken": "BROKEN"}


def P(x):
    return datetime.fromisoformat(x.replace("Z", "+00:00"))


ISSUED = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(PL, "issued.jsonl"))}
EVENTS = [json.loads(l) for l in open(os.path.join(PL, "recommendations.jsonl"))]
FINAL = json.load(open(os.path.join(PL, "current.json")))


def state_at(t, tracker_lag_s=3):
    opp = {}
    for e in EVENTS:
        if P(e["time_utc"]) > t:
            break
        i = e.get("id")
        if not i or not i.startswith("STP-"):
            continue
        ev = e["event"]
        if ev == "created" and i in ISSUED:
            o = json.loads(json.dumps(ISSUED[i]))
            o["status"], o["lineage"], o["data_gaps"], o["ever_active"] = "CANDIDATE", None, [], False
            opp[i] = o
            continue
        if i not in opp:
            continue
        o = opp[i]
        if ev in END:
            o["status"] = "ENDED:" + ev
        elif e.get("status") and ev not in ("lineage",):
            o["status"] = e["status"]
        elif ev in ST:
            o["status"] = ST[ev]
        if ev == "active":
            o["ever_active"] = True
        if ev == "lineage":
            m = re.search(r"lineage (STP-GBPUSD-\d{8}-\d{4}-\d+)", e.get("why", ""))
            if m:
                o["lineage"] = m[1]
        if ev == "changed":
            m = re.search(r"zone edges ([\d.]+)-([\d.]+) to ([\d.]+)-([\d.]+)", e.get("why", ""))
            if m:
                o["entry_zone"]["low"], o["entry_zone"]["high"] = m[3], m[4]
                far = D(m[4]) + 3 if o["trade"] == "SELL" else D(m[3]) - 3
                o["invalidation"]["zone_break_close"] = format(far, "f")
        if ev == "data gap":
            m = re.search(r"from (.+?) GMT to (.+?) GMT", e["why"])
            o["data_gaps"].append({"from_utc": "?", "to_utc": "?", "found_utc": e["time_utc"], "status": "open",
                                   "text": m[0] if m else ""})
        if ev == "data gap reconciled":
            for g in o["data_gaps"]:
                g["status"] = "reconciled"
    live = [o for o in opp.values() if not o["status"].startswith("ENDED") and o["status"] != "CANDIDATE"]
    lineages = {}
    for lid, l in (FINAL.get("lineages") or {}).items():
        t_ = json.loads(json.dumps(l.get("tests") or {}))
        t_["uncertain"] = [h for h in t_.get("uncertain") or [] if P(h) + timedelta(hours=1) <= t]
        t_["events"] = [ev for ev in t_.get("events") or [] if P(ev[0]) + timedelta(hours=1) <= t]
        lineages[lid] = dict(l, tests=t_)
    # the tracker runs 3 s after each 5-minute candle: its last run, and what it had checked
    five = t.replace(second=0, microsecond=0) - timedelta(minutes=t.minute % 5)
    if (t - five).total_seconds() < tracker_lag_s:
        five -= timedelta(minutes=5)
    written = five + timedelta(seconds=tracker_lag_s)
    return {"pair": "GBPUSD", "opportunities": live, "lineages": lineages, "written_utc": written.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "m5_checked_until": five.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "validated_h1_end": t.replace(minute=0, second=0, microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "current": True, "data_fresh": True, "not_current_reasons": []}


if __name__ == "__main__":
    import sys
    t = P(sys.argv[1])
    s = state_at(t)
    print("written", s["written_utc"])
    for o in s["opportunities"]:
        print(f"  {o['id'][-13:]} {o['trade']} {o['status']:8s} zone {o['entry_zone']['low']}-{o['entry_zone']['high']} "
              f"break {o['invalidation'].get('zone_break_close')} lineage {(o.get('lineage') or '-')[-13:]} "
              f"gaps {[g['status'] for g in o['data_gaps']]} uncertain {s['lineages'].get(o.get('lineage') or o['id'], {}).get('tests', {}).get('uncertain')}")
