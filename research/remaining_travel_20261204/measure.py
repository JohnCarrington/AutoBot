"""Research 3 (owner's brief, 4 Dec 2026): remaining price travel at entry versus the trade's initial risk.

Read-only. Everything is measured AS AT ENTRY, from information available then:
  * the bot's own level list (levels.current.build, 6e50e66 code) built from candles finished by the entry time:
    daily pivot, R1-R3, S1-S3, round numbers, previous day high/low, London/NY session highs/lows, hourly turning
    levels; lined-up levels (within 5 pips) form one group, i.e. a zone [low, high]; "important" = the groups the
    level module marks as mattering most (pivot, R2, S2, round numbers, turning levels);
  * STP's state rebuilt from its own journal up to the entry time (issued records + events; zone and destination
    changes applied only if journalled before entry).
Outcomes are the trades' own results (replay or live); nothing about the future enters the travel measures.

Samples:
  A  baseline: the 50 trades of the 6e50e66 replay (23 Nov - 2 Dec 2026, production switches; the Option A replay)
  B  refused:  the 448 deduplicated setups refused at the 6e50e66 baseline, simulated with the bot's exit code
  C  live:     the bot's own live trades 9 Nov - 4 Dec (older code; owner closes excluded)
usage: python -I measure.py   (writes measures.json)
"""
import os, sys, json, re
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

R = os.path.dirname(os.path.abspath(__file__))
os.environ["REGR_SANDBOX"] = R
sys.path.insert(0, "/home/autobot/research/missed_opportunities_20261203")
import guard  # noqa: E402,F401  refuses network and writes outside this folder
sys.path.insert(0, os.path.join(R, "code"))
os.chdir(os.path.join(R, "code"))
from config.settings_loader import load_settings  # noqa: E402
from prices.store import CandleStore  # noqa: E402
from levels.current import build  # noqa: E402

MO = "/home/autobot/worktrees/autobot-missed-opps/research/missed_opportunities_20261203"
PL = os.path.join(R, "snap", "planner", "GBPUSD")
from config.pairs import choose_pair  # noqa: E402
settings = choose_pair(load_settings(os.path.join(R, "code", "config", "settings.toml")), "GBPUSD")
store = CandleStore(settings.candles.folder, settings.candles.compress_after_days)
assert str(settings.candles.folder).startswith(R)


def P(x):
    return datetime.fromisoformat(str(x).replace("Z", "+00:00").replace(" ", "T"))


# ---------------------------------------------------------------- STP as at time t (journal only)
ISSUED = {}
for l in open(os.path.join(PL, "issued.jsonl")):
    o = json.loads(l)
    ISSUED[o["id"]] = o
EVENTS = [json.loads(l) for l in open(os.path.join(PL, "recommendations.jsonl"))]
END = ("invalidated", "completed", "superseded")
ST = {"waiting": "WAITING", "active": "ACTIVE", "broken": "BROKEN", "created": "CANDIDATE"}


def stp_at(t):
    opp = {}
    for e in EVENTS:
        if P(e["time_utc"]) > t:
            break
        i = e.get("id")
        if not i or not i.startswith("STP-") or (e["event"] != "created" and i not in opp):
            continue
        ev = e["event"]
        if ev == "created":
            if i in ISSUED:
                o = ISSUED[i]
                d = o.get("destinations") or {}
                opp[i] = dict(id=i, trade=o["trade"], status="CANDIDATE",
                              low=float(o["entry_zone"]["low"]), high=float(o["entry_zone"]["high"]),
                              inter=float(d["intermediate"]["price"]) if d.get("intermediate") else None,
                              prim=float(d["primary"]["price"]) if d.get("primary") else None,
                              inv=float(o["invalidation"]["zone_break_close"]))
            continue
        o = opp[i]
        if ev in END:
            o["status"] = "ENDED"
        elif e.get("status") and ev != "lineage":
            o["status"] = e["status"]
        elif ev in ST:
            o["status"] = ST[ev]
        if ev == "changed":
            w = e.get("why") or ""
            m = re.search(r"zone edges ([\d.]+)-([\d.]+) to ([\d.]+)-([\d.]+)", w)
            if m:
                o["low"], o["high"] = float(m[3]), float(m[4])
            m = re.search(r"intermediate destination ([\d.]+) to ([\d.]+)", w)
            if m:
                o["inter"] = float(m[2])
            m = re.search(r"primary destination ([\d.]+) to ([\d.]+)", w)
            if m:
                o["prim"] = float(m[2])
            p = e.get("plan") or {}
            if p.get("primary"):
                o["prim"] = float(p["primary"])
    return [o for o in opp.values() if o["status"] in ("WAITING", "ACTIVE", "BROKEN")]


# ---------------------------------------------------------------- levels as at time t
_cache = {}


def levels_at(t):
    k = t.replace(second=0, microsecond=0)
    if k not in _cache:
        ll = build(settings, store, k)
        _cache[k] = [(float(g["low"]), float(g["high"]), bool(g["important"]),
                      "+".join(sorted({m.type for m in g["members"]}))) for g in ll.groups]
    return _cache[k]


def ahead(direction, entry, lo, hi):
    """pips from entry to a zone's near and far edge in the trade's direction; None if the zone is wholly behind.
    An entry inside the zone has near = 0."""
    if direction == "buy":
        if hi < entry:
            return None
        return max(0.0, lo - entry), hi - entry
    if lo > entry:
        return None
    return max(0.0, entry - hi), entry - lo


def measure(t, direction, entry, auth=None):
    out = {}
    gs = levels_at(t)
    for name, sel in (("any", lambda g: True), ("imp", lambda g: g[2])):
        seq = sorted((a for a in (ahead(direction, entry, g[0], g[1]) + (g,) if ahead(direction, entry, g[0], g[1]) else None
                                  for g in gs if sel(g)) if a), key=lambda a: a[0])
        out[f"{name}1_near"] = round(seq[0][0], 1) if seq else None
        out[f"{name}1_far"] = round(seq[0][1], 1) if seq else None
        out[f"{name}1_types"] = seq[0][2][3] if seq else None
        out[f"{name}1_at"] = bool(seq) and seq[0][0] == 0.0          # entry inside a level zone
        beyond = [a for a in seq if a[0] > 0]                            # the next zone wholly beyond the entry
        out[f"{name}_next_near"] = round(beyond[0][0], 1) if beyond else None
        out[f"{name}2_near"] = round(beyond[1][0], 1) if len(beyond) > 1 else None
    opps = stp_at(t)
    want = "BUY" if direction == "buy" else "SELL"
    opp_z = [ahead(direction, entry, o["low"], o["high"]) for o in opps if o["trade"] != want and o["status"] in ("WAITING", "ACTIVE")]
    opp_z = sorted(a for a in opp_z if a)
    out["stp_opp_near"] = round(opp_z[0][0], 1) if opp_z else None
    # the agreeing opportunity: live, same direction; the one whose zone is nearest the entry
    ag = [o for o in opps if o["trade"] == want]
    if ag:
        def dist(o):
            return 0.0 if o["low"] <= entry <= o["high"] else min(abs(entry - o["low"]), abs(entry - o["high"]))
        o = next((o for o in opps if o["id"] == auth), None) or min(ag, key=dist)
        sgn = 1 if direction == "buy" else -1
        out["stp_ag_id"], out["stp_ag_zone_dist"] = o["id"], round(dist(o), 1)
        out["stp_inter"] = round(sgn * (o["inter"] - entry), 1) if o["inter"] is not None else None
        out["stp_prim"] = round(sgn * (o["prim"] - entry), 1) if o["prim"] is not None else None
    return out


def num(x):
    return float(str(x).replace("+", "")) if x not in (None, "", "None") else None


rows = []
# A: baseline replay trades
for x in json.load(open(os.path.join(MO, "out.json"))):
    t = P(x["opened"])
    rows.append(dict(sample="A", time=x["opened"], strategy=x["strategy"], direction=x["direction"], entry=num(x["entry"]),
                     risk=num(x["stop_pips"]), pips=num(x["pips"]), state=x.get("state"), exit=x.get("close_kind"), closed=x.get("closed"), best=num(x.get("best")),
                     stp_auth=bool(x.get("stp")), **measure(t, x["direction"], num(x["entry"]), (x.get("stp") or {}).get("opportunity"))))
# B: refused setups at the baseline
aud = {}
for l in open(os.path.join(MO, "audit.jsonl")):
    a = json.loads(l)
    aud[(a["time"], a["strategy"], a["direction"])] = a.get("state")
for x in json.load(open(os.path.join(MO, "refused_simulated.json"))):
    t = P(x["time"])
    rows.append(dict(sample="B", time=x["time"], strategy=x["strategy"], direction=x["direction"], entry=num(x["entry"]),
                     risk=num(x["stop"]), pips=x["pips"], state=aud.get((x["time"], x["strategy"], x["direction"])),
                     exit=x.get("exit"), closed=x.get("closed"), best=None, gates=x.get("gates"), **measure(t, x["direction"], num(x["entry"]))))
# C: live bot trades
ev = [json.loads(l) for l in open(os.path.join(R, "snap", "records", "GBPUSD", "trades.jsonl"))]
op = {e["reference"]: e for e in ev if e["event"] == "opened"}
for e in ev:
    if e["event"] != "closed" or e.get("closed_by") == "owner" or e.get("paper"):
        continue
    o = dict(op.get(e["reference"], {}), **e)
    t = P(o["opened_utc"])
    if t < datetime(2026, 11, 9, tzinfo=timezone.utc):
        continue
    rows.append(dict(sample="C", time=o["opened_utc"], strategy=o["strategy"], direction=o["direction"],
                     entry=num(o["entry_price"]), risk=num(o["stop_pips"]), pips=num(o["pips"]),
                     state=o.get("market_state"), exit=o.get("how_closed"), closed=o.get("closed_utc"), best=num(o.get("best_pips")),
                     **measure(t, o["direction"], num(o["entry_price"]))))
json.dump(rows, open(os.path.join(R, "measures.json"), "w"), indent=0, default=str)
print(len(rows), "rows;", {s: sum(r["sample"] == s for r in rows) for s in "ABC"})
