"""Research 4 supplementary: contested episodes and their resolution; trading-hours share; gate attribution of refused
contested setups; the baseline's handling of the live contested losers. Writes extra_output.txt."""
import json, os
from collections import defaultdict, Counter
from datetime import datetime
from zoneinfo import ZoneInfo
R = os.path.dirname(os.path.abspath(__file__))
MO = "/home/autobot/worktrees/autobot-missed-opps/research/missed_opportunities_20261203"
OUT = []
say = lambda *a: OUT.append(" ".join(str(x) for x in a))
P = lambda x: datetime.fromisoformat(str(x).replace("Z", "+00:00"))
UK = ZoneInfo("Europe/London")
pairs = [p for p in json.load(open(os.path.join(R, "pairs.json"))) if set(p["rel"]) & {"overlap", "touch"}]
# episodes: group pairs by zone (rounded union) and contiguous time
eps = []
for p in sorted(pairs, key=lambda p: p["first"]):
    z = (min(p["buy_zone"][0], p["sell_zone"][0]), max(p["buy_zone"][1], p["sell_zone"][1]))
    for e in eps:
        if e["z"][0] < z[1] and z[0] < e["z"][1] and P(p["first"]) <= P(e["last"]) or (e["z"] == z and (P(p["first"]) - P(e["last"])).total_seconds() <= 3600):
            e["pairs"].append(p); e["last"] = max(e["last"], p["last"]); e["z"] = (min(e["z"][0], z[0]), max(e["z"][1], z[1])); break
    else:
        eps.append(dict(z=z, first=p["first"], last=p["last"], pairs=[p]))
say(f"Contested episodes (overlapping or touching BUY/SELL zones live together): {len(eps)} from {len(pairs)} pairs")
for e in eps:
    buys = {p["buy"]: p for p in e["pairs"]}; sells = {p["sell"]: p for p in e["pairs"]}
    same = all(p["buy_zone"] == p["sell_zone"] for p in e["pairs"])
    def res(d, key):
        return "; ".join(f"{k[13:]} {(v[key+'_end'] or ['', 'live'])[1]} {(v[key+'_end'] or [''])[0][5:16]}" for k, v in d.items())
    p0 = e["pairs"][0]
    say(f"  {e['first'][5:16]}-{e['last'][5:16]} zone {e['z'][0]}-{e['z'][1]} {'same zone' if same else 'DIFFERENT zones'} "
        f"| BUY x{len(buys)} [{res(buys,'buy')}] | SELL x{len(sells)} [{res(sells,'sell')}] | kinds {p0['buy_kind']}/{p0['sell_kind']} dom {p0['buy_dom']}/{p0['sell_dom']} "
        f"| price {p0['open_price']} range {min(p['path_low'] for p in e['pairs'])}-{max(p['path_high'] for p in e['pairs'])}")
# time share within trading hours
li = json.load(open(os.path.join(R, "live_index.json")))
def rel(b, s):
    if b["low"] < s["high"] and s["low"] < b["high"]: return True
    gap = s["low"] - b["high"] if s["low"] >= b["high"] else b["low"] - s["high"]
    return gap <= 3.0
c = Counter()
for k, live in li.items():
    t = P(k).astimezone(UK)
    if t.weekday() >= 5 and not (t.weekday() == 6 and t.hour >= 22): continue
    hrs = (t.hour, t.minute) >= (6, 0) and (t.hour, t.minute) < (20, 30)
    con = any(rel(b, s) for b in live if b["trade"] == "BUY" for s in live if s["trade"] == "SELL")
    c[("hours" if hrs else "out", con)] += 1
for h in ("hours", "out"):
    tot = c[(h, True)] + c[(h, False)]
    say(f"  {h:<5}: contested {c[(h, True)]} of {tot} five-minute steps ({100*c[(h, True)]/tot:.1f}%, {c[(h, True)]*5/60:.1f} h)")
# B refused contested: inclusive and sole attribution
ctx = json.load(open(os.path.join(R, "trades_ctx.json")))
B = [r for r in ctx if r["sample"] == "B" and r["ctx"] == "contested"]
def st(rs):
    p = [r["pips"] for r in rs]; w = sum(x for x in p if x > 0); l = -sum(x for x in p if x < 0)
    return f"n={len(p)} W/L {sum(x>0 for x in p)}/{sum(x<0 for x in p)} net {sum(p):+.1f} PF {w/l if l else float('inf'):.2f}"
say("Refused setups at contested zones, by gate (inclusive; sole = the only refusing gate)")
g = defaultdict(list); sole = defaultdict(list)
for r in B:
    for x in r["gates"]: g[x].append(r)
    if len(r["gates"]) == 1: sole[r["gates"][0]].append(r)
for k, v in sorted(g.items(), key=lambda kv: -len(kv[1])):
    say(f"  {k:<55} inclusive {st(v):<40} sole {st(sole.get(k, [])) if sole.get(k) else '-'}")
# live contested losers and other live contested trades under the baseline audit
aud = [json.loads(l) for l in open(os.path.join(MO, "audit.jsonl"))]
say("The live contested trades in the baseline replay's audit (ideas within 5 minutes of the live entry, same strategy and direction)")
for t0, s, d in (("2026-11-26T06:01", "Bollinger bounce 5m", "buy"), ("2026-11-26T06:30", "Bollinger bounce 5m", "sell"),
                 ("2026-11-26T12:51", "Bollinger bounce 5m", "sell"), ("2026-12-02T12:10", "Bollinger bounce 5m", "sell")):
    T = P(t0 + ":00+00:00")
    hits = [a for a in aud if a["strategy"] == s and a["direction"] == d and abs((P(a["time"]) - T).total_seconds()) <= 600]
    for a in hits[:3]:
        say(f"  live {t0} {d}: idea {a['time'][11:16]} allowed={a['allowed']} sent={a['sent_live']} blocked_by={str(a.get('blocked_by'))[:90]} "
            f"stp={str(a.get('stp'))[:80]} c2={str(a.get('c2'))[:60]} safety={a.get('safety')}")
    if not hits:
        say(f"  live {t0} {d}: no matching idea in the baseline replay")
open(os.path.join(R, "extra_output.txt"), "w").write("\n".join(OUT) + "\n")
print("\n".join(OUT))
