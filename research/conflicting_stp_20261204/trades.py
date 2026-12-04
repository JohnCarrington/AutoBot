"""Research 4: trades and refused setups in the presence of simultaneous BUY/SELL STP recommendations, and first-order
effects of resolving the conflict. Reads pairs.json / live_index.json (conflicts.py) and the inputs of Research 3
(measures.json: baseline replay A, refused setups B with gates, live trades C). Writes trades_output.txt.

Context of an entry (the 5-minute STP state the engine saw, i.e. the step at or before the entry):
  contested   a live BUY and a live SELL whose zones overlap or touch (<= 3 pips), and the entry is at either of them
              by STP's touch rule (within 3 pips of the zone);
  two-way     both directions live somewhere, but the entry is not at a contested pair;
  one-way / none.
"""
import json, os
from bisect import bisect_right
from collections import defaultdict
from datetime import datetime, timedelta

R = os.path.dirname(os.path.abspath(__file__))
MEAS = "/home/autobot/research/remaining_travel_20261204/measures.json"
MO = "/home/autobot/worktrees/autobot-missed-opps/research/missed_opportunities_20261203"
NEAR = 3.0
OUT = []


def say(*a):
    OUT.append(" ".join(str(x) for x in a))


def P(x):
    return datetime.fromisoformat(str(x).replace("Z", "+00:00").replace(" ", "T"))


LI = {P(k): v for k, v in json.load(open(os.path.join(R, "live_index.json"))).items()}
KEYS = sorted(LI)
PAIRS = json.load(open(os.path.join(R, "pairs.json")))
ISS = {}
for l in open("/home/autobot/research/remaining_travel_20261204/snap/planner/GBPUSD/issued.jsonl"):
    o = json.loads(l)
    ISS[o["id"]] = o


def state(t):
    i = bisect_right(KEYS, t) - 1
    return LI[KEYS[i]] if i >= 0 else []


def at(entry, o):
    return o["low"] - NEAR <= entry <= o["high"] + NEAR


def rel(b, s):
    if b["low"] < s["high"] and s["low"] < b["high"]:
        return "overlap"
    gap = s["low"] - b["high"] if s["low"] >= b["high"] else b["low"] - s["high"]
    return "touch" if gap <= NEAR else "apart"


def context(t, entry):
    live = state(t)
    buys = [o for o in live if o["trade"] == "BUY"]
    sells = [o for o in live if o["trade"] == "SELL"]
    cps = [(b, s) for b in buys for s in sells if rel(b, s) != "apart" and (at(entry, b) or at(entry, s))]
    if cps:
        same = any(b["low"] == s["low"] and b["high"] == s["high"] for b, s in cps)
        return ("contested", cps, "same zone" if same else "different zones")
    if buys and sells:
        return ("two-way", [], "")
    if buys or sells:
        return ("one-way", [], "")
    return ("none", [], "")


def stats(rs):
    rs = sorted(rs, key=lambda r: str(r.get("closed") or r["time"]))
    p = [r["pips"] for r in rs]
    w = [x for x in p if x > 0]
    l = [x for x in p if x < 0]
    eq = pk = dd = 0.0
    for x in p:
        eq += x; pk = max(pk, eq); dd = max(dd, pk - eq)
    pf = (sum(w) / -sum(l)) if l else (float("inf") if w else 0.0)
    return dict(n=len(p), w=len(w), l=len(l), wr=round(100 * len(w) / len(p), 1) if p else 0.0, net=round(sum(p), 1),
                pf=round(pf, 2) if pf != float("inf") else "inf", dd=round(dd, 1))


def fmt(s):
    return f"n={s['n']:>3} W/L {s['w']:>3}/{s['l']:<3} WR {s['wr']:>5}% net {s['net']:>+8.1f} PF {s['pf']!s:>5} DD {s['dd']:>6.1f}"


rows = json.load(open(MEAS))
out_json = {x["opened"]: x for x in json.load(open(os.path.join(MO, "out.json")))}
aud = {}
for l in open(os.path.join(MO, "audit.jsonl")):
    a = json.loads(l)
    aud[(a["time"], a["strategy"], a["direction"])] = a
for r in rows:
    t = P(r["time"])
    r["ctx"], cps, r["ctx_kind"] = context(t, r["entry"])
    r["pair_ids"] = [(b["id"], s["id"]) for b, s in cps]
    if r["sample"] == "A":
        r["auth"] = (out_json.get(r["time"], {}).get("stp") or {}).get("opportunity")

say("Q1 (context): STP state at entry, by sample (STP journal from 17 Nov 20:24; samples A/B 23 Nov-2 Dec, C 18 Nov-3 Dec)")
for samp, name in (("A", "A baseline 6e50e66 replay trades"), ("B", "B refused setups at the baseline (simulated)"),
                   ("C", "C live bot trades (older code)")):
    S = [r for r in rows if r["sample"] == samp and P(r["time"]) >= datetime.fromisoformat("2026-11-18T00:00:00+00:00")]
    say(f"  {name}: {fmt(stats(S))}")
    for c in ("contested", "two-way", "one-way", "none"):
        q = [r for r in S if r["ctx"] == c]
        if q:
            say(f"     {c:<10} {fmt(stats(q))}")
    q = [r for r in S if r["ctx"] == "contested"]
    for k in ("same zone", "different zones"):
        qq = [r for r in q if r["ctx_kind"] == k]
        if qq:
            say(f"       contested, {k:<16} {fmt(stats(qq))}")

say("")
say("Q3. Trades and setups AT a contested zone (every one)")
for samp in "ACB":
    q = [r for r in rows if r["sample"] == samp and r["ctx"] == "contested"]
    say(f"  sample {samp}: {len(q)}")
    by = defaultdict(list)
    for r in q:
        by[r["strategy"]].append(r)
    for k, v in sorted(by.items(), key=lambda kv: -len(kv[1])):
        say(f"     {k:<24} {fmt(stats(v))}")
    if samp in "AC":
        for r in sorted(q, key=lambda r: r["time"]):
            say(f"     {r['time'][:16]} {r['strategy']:<22} {r['direction']:<4} {r['entry']:>8} pips {r['pips']:+6.1f} "
                f"{r['ctx_kind']:<15} auth {str(r.get('auth'))[13:]:<12} pairs {[(a[13:], b[13:]) for a, b in r['pair_ids']][:3]}")
    if samp == "B":
        g = defaultdict(list)
        for r in q:
            g[" + ".join(sorted(r.get("gates") or []))].append(r)
        for k, v in sorted(g.items(), key=lambda kv: -len(kv[1]))[:14]:
            say(f"     refused by {k[:110]:<110} {fmt(stats(v))}")

# ---------------------------------------------------------------- Q5 resolution variants (first order)
say("")
say("Q5. Resolving the conflict: first-order effect on the baseline book (A) plus refused setups (B) that the")
say("    resolution would admit (only when every gate that refused them is lifted by it). Positive delta = better.")
A = [r for r in rows if r["sample"] == "A"]
B = [r for r in rows if r["sample"] == "B"]
base = stats(A)


def pair_dropped(rule, b_id, s_id):
    """which side of a contested pair a resolution rule drops: 'BUY', 'SELL', 'both' or None (unresolved)."""
    b, s = ISS[b_id], ISS[s_id]
    if rule == "refuse_all":
        return "both"
    if rule == "dominant":
        d = b.get("dominant_direction") or s.get("dominant_direction")
        return "BUY" if d == "BEARISH" else "SELL" if d == "BULLISH" else None
    if rule == "older":
        return "BUY" if b["created_utc"] > s["created_utc"] else "SELL" if s["created_utc"] > b["created_utc"] else None
    if rule == "newer":
        return "BUY" if b["created_utc"] < s["created_utc"] else "SELL" if s["created_utc"] < b["created_utc"] else None


RULES = [("refuse_all", "no entries at a contested zone, either direction (both recommendations suspended)"),
         ("dominant", "keep only STP's dominant direction (BEARISH -> SELL, BULLISH -> BUY; NEUTRAL unresolved)"),
         ("older", "the older recommendation wins"),
         ("newer", "the newer recommendation wins")]
LIFT = {"STP Stage B (no authorisation)", "C2 STP alignment"}
for rule, desc in RULES:
    removed, added = [], []
    for r in A:
        if r["ctx"] != "contested":
            continue
        want = "BUY" if r["direction"] == "buy" else "SELL"
        drops = {pair_dropped(rule, b, s) for b, s in r["pair_ids"]}
        if "both" in drops or want in drops:
            removed.append(r)
    for r in B:
        if r["ctx"] != "contested":
            continue
        gates = set(r.get("gates") or [])
        if not gates or not gates <= LIFT:
            continue
        want = "BUY" if r["direction"] == "buy" else "SELL"
        drops = {pair_dropped(rule, b, s) for b, s in r["pair_ids"]}
        if "both" in drops:
            continue
        other = "SELL" if want == "BUY" else "BUY"
        # C2 lifted only if the opposing contested opportunity is dropped; Stage B can only be lifted if the setup's own
        # direction has an authorising opportunity, which a resolution never creates
        if "C2 STP alignment" in gates and other in drops and "STP Stage B (no authorisation)" not in gates:
            added.append(r)
    keep = [r for r in A if r not in removed] + added
    s = stats(keep)
    say(f"  {desc}")
    say(f"     removes {len(removed)}: {sum(r['pips'] > 0 for r in removed)} winners {sum(r['pips'] for r in removed if r['pips'] > 0):+.1f}, "
        f"{sum(r['pips'] < 0 for r in removed)} losers {sum(r['pips'] for r in removed if r['pips'] < 0):+.1f}; adds {len(added)} "
        f"({sum(r['pips'] for r in added):+.1f}) -> {fmt(s)} delta {s['net'] - base['net']:+.1f}")
    for r in removed + added:
        say(f"       {'-' if r in removed else '+'} {r['time'][:16]} {r['strategy']:<22} {r['direction']:<4} {r['pips']:+6.1f}")
say(f"  baseline {fmt(base)}")
open(os.path.join(R, "trades_output.txt"), "w").write("\n".join(OUT) + "\n")
json.dump([{k: r.get(k) for k in ("sample", "time", "strategy", "direction", "entry", "pips", "ctx", "ctx_kind", "pair_ids", "auth", "gates", "state")}
           for r in rows], open(os.path.join(R, "trades_ctx.json"), "w"), indent=0, default=str)
print("\n".join(OUT))
