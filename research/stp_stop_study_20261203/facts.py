"""Q1-Q4 facts: STP-authorised trades (live records) and the setups refused because their STP signal was already used."""
import json, re, sys
from datetime import timedelta
sys.path.insert(0, "/home/autobot/research/s3_s2_case_20261203")
from common import ROOT, ts, bot_trades, live_5m

c5 = live_5m(); T = list(c5)
import csv, glob, gzip
def load_bidask():
    out = {}
    for p in sorted(glob.glob(f"{ROOT}/candles/GBPUSD/5m/*.csv*")):
        f = gzip.open(p, "rt") if p.endswith(".gz") else open(p)
        for r in csv.DictReader(f):
            if not r["buy_high"]: continue
            out[ts(r["start_utc"])] = {k: float(r[k]) for k in ("buy_open","buy_high","buy_low","buy_close","sell_open","sell_high","sell_low","sell_close")}
    return dict(sorted(out.items()))
BA = load_bidask(); BT = list(BA)

issued = {}
for l in open(f"{ROOT}/planner/GBPUSD/issued.jsonl"):
    r = json.loads(l); issued[r["id"]] = r
events = {}
for l in open(f"{ROOT}/planner/GBPUSD/recommendations.jsonl"):
    r = json.loads(l)
    if r.get("id"): events.setdefault(r["id"], []).append(r)
END = ("invalidated", "completed", "superseded")

def status_at(oid, t):
    """'live', 'broken' (reversible) or the terminal event, as recorded up to time t."""
    st = "live"
    for e in events.get(oid, []):
        if ts(e["time_utc"]) > t: break
        if e["event"] == "broken": st = "broken"
        elif e["event"] == "failed breakout": st = "live"
        elif e["event"] in END: return e["event"]
    return st

def opp_at(oid, t):
    """zone, destinations and end of an opportunity as known at time t (creation + 'changed' events before t)."""
    o = issued[oid]
    z = [float(o["entry_zone"]["low"]), float(o["entry_zone"]["high"])]
    d = o["destinations"]
    inter = float(d["intermediate"]["price"]) if d.get("intermediate") else None
    prim = float(d["primary"]["price"]) if d.get("primary") else None
    inv = float(o["invalidation"]["zone_break_close"])
    for e in events.get(oid, []):
        if ts(e["time_utc"]) > t: break
        if e["event"] == "changed":
            w = e.get("why") or ""
            m = re.search(r"zone edges ([\d.]+)-([\d.]+) to ([\d.]+)-([\d.]+)", w)
            if m: z = [float(m.group(3)), float(m.group(4))]
            m = re.search(r"intermediate destination ([\d.]+) to ([\d.]+)", w)
            if m: inter = float(m.group(2))
            m = re.search(r"primary destination ([\d.]+) to ([\d.]+)", w)
            if m: prim = float(m.group(2))
            p = e.get("plan") or {}
            if p.get("primary"): prim = float(p["primary"])
    end = next(((ts(e["time_utc"]), e["event"], (e.get("why") or "")[:140]) for e in events.get(oid, []) if e["event"] in END), None)
    return dict(zone=z, inter=inter, prim=prim, inv=inv, end=end, trade=o["trade"])

def reached(direction, level, a, b):
    """first 5m candle start in [a, b) whose chart price reached level in the trade's favour."""
    if level is None: return None
    for t in T:
        if t < a: continue
        if t >= b: break
        o, h, l, c = c5[t]
        if (direction == "sell" and l <= level) or (direction == "buy" and h >= level): return t
    return None

def stp_of(steps):
    s = next((x for x in steps if "STP authorised" in x), None)
    if not s: return None
    m = re.search(r"(STP-GBPUSD-\S+?) \(([^,]+), zone ([\d.]+)-([\d.]+)\); test (\d+); duplicate key (\S+?);", s)
    return dict(oid=m.group(1), zone=[float(m.group(3)), float(m.group(4))], test=int(m.group(5)), key=m.group(6)) if m else None

trades = []
for t in bot_trades():
    st = stp_of(t.get("steps", []))
    if not st: continue
    op = opp_at(st["oid"], t["t_open"])
    stop = float(t["stop_price"]); lo, hi = st["zone"]
    inside = lo <= stop <= hi
    beyond_far = (stop - hi) if t["direction"] == "sell" else (lo - stop)      # >0: stop beyond the far edge
    end_t = op["end"][0] if op["end"] else None
    valid_at_close = status_at(st["oid"], t["t_close"]) == "live"
    stop_vs_inv = (op["inv"] - stop) if t["direction"] == "sell" else (stop - op["inv"])   # >0: stop short of the invalidation price
    lim = min(x for x in [end_t, t["t_open"] + timedelta(hours=24)] if x)
    trades.append(dict(stop_vs_inv=round(stop_vs_inv, 1), status_close=status_at(st["oid"], t["t_close"]), t=t, st=st, op=op, stop=stop, inside=inside, beyond_far=round(beyond_far, 1), valid_at_close=valid_at_close,
                       inter_t=reached(t["direction"], op["inter"], t["t_open"], lim), prim_t=reached(t["direction"], op["prim"], t["t_open"], lim),
                       inter_after_close=reached(t["direction"], op["inter"], t["t_close"], lim), prim_after_close=reached(t["direction"], op["prim"], t["t_close"], lim),
                       lim=lim))

# Q4: ideas STP authorised whose key was already used, refused by rule 11
dec = [json.loads(l) for l in open(f"{ROOT}/records/GBPUSD/decisions.jsonl")]
auth = {}
for x in dec:
    if x.get("kind") == "STP authorised": auth[(x["strategy"], x["idea_time"])] = x
opened_keys = {}
for tr in trades: opened_keys[tr["st"]["key"]] = tr
refused = []
for x in dec:
    if x.get("kind") == "order" and x.get("result") == "safety refused" and any("same signal already traded" in r for r in x.get("reasons", [])):
        only = all(r.startswith("same signal already traded") for r in x.get("reasons", []))
        a = auth.get((x["strategy"], next((y["idea_time"] for y in [auth.get((x["strategy"], k)) for k in []] if y), None)))
        # find the STP authorised record for this order: same strategy, within 5 s before
        cand = [v for (s_, it), v in auth.items() if s_ == x["strategy"] and 0 <= (ts(x["time_utc"]) - ts(it)).total_seconds() <= 5]
        if not cand: continue
        a = max(cand, key=lambda v: v["idea_time"])
        key = a["signal"].split("|")[-1]
        tr = opened_keys.get(key)
        refused.append(dict(only=only, time=a["idea_time"], strategy=x["strategy"], direction=x["direction"], entry=float(a["entry_price"]),
                            key=key, oid=a["opportunity"], consumed_by=tr and tr["t"]["reference"],
                            consumed_open=tr and tr["t"]["t_open"], consumed_close=tr and tr["t"]["t_close"]))
# a later setup = not the same moment as the consuming trade (more than 60 s after it opened)
later = [r for r in refused if r["consumed_open"] and (ts(r["time"]) - r["consumed_open"]).total_seconds() > 60]
same_moment = [r for r in refused if r not in later]
# one setup per (key, idea minute): bounce 5m and level reversal at the same moment are one setup
setups = {}
for r in sorted(later, key=lambda r: (r["time"], r["strategy"] != "Bollinger bounce 5m")):
    k = (r["key"], r["time"][:16])
    setups.setdefault(k, r)
setups = list(setups.values())
unmatched = [r for r in refused if not r["consumed_open"]]

if __name__ == "__main__":
    print(f"STP-authorised trades: {len(trades)}")
    for r in trades:
        t = r["t"]
        print(f" {t['opened_utc'][:16]} {t['strategy']} {t['direction']} fill {t['open_price']} stop {r['stop']} zone {r['st']['zone']} inv {r['op']['inv']} "
              f"{'INSIDE' if r['inside'] else 'outside'} (beyond far edge {r['beyond_far']}) | {t['pips']} {t['close_reason'][:38]}{' OWNER' if t['owner'] else ''} "
              f"| valid at close {r['valid_at_close']} end {r['op']['end'] and (str(r['op']['end'][0])[5:16], r['op']['end'][1])} "
              f"| inter {r['op']['inter']} {str(r['inter_t'])[5:16] if r['inter_t'] else '-'} prim {r['op']['prim']} {str(r['prim_t'])[5:16] if r['prim_t'] else '-'}")
    print(f"\nrefused by rule 11 after STP authorisation: {len(refused)} records; same moment as the consuming trade {len(same_moment)}; later {len(later)}; distinct later setups {len(setups)}; not matched to a trade {len(unmatched)}")
    for r in setups: print("  ", r["time"][:19], r["strategy"], r["direction"], r["entry"], r["key"], "consumed by", r["consumed_by"], str(r["consumed_close"])[5:16])
    for r in unmatched[:10]: print("  unmatched", r["time"][:19], r["strategy"], r["key"])
