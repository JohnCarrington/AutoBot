"""Part A4: after each losing opposite entry (today's shape), the ideas in the original direction during the next 4 h
and what refused them (decisions.jsonl)."""
import json, collections, re
from datetime import timedelta
from common import *
import live_pattern2 as lp   # rebuilds the episode list (prints its tables)

dec = [json.loads(l) for l in open(f"{ROOT}/records/GBPUSD/decisions.jsonl")]
def norm(r):
    r = re.sub(r"[\d.]+", "#", r)
    return r[:110]
tot = collections.Counter(); seen_ep = 0; opened = []
reentry_refs = {}
for r in lp.ep:
    a, b = r["a"], r["b"]
    t0, t1 = b["t_close"], b["t_close"] + timedelta(hours=4)
    why = collections.Counter()
    for x in dec:
        t = x.get("time_utc")
        if not t or x.get("direction") != a["direction"]: continue
        tt = ts(t)
        if not (t0 <= tt < t1): continue
        if x.get("kind") == "idea" and x.get("allowed") is False and not x.get("already_sent_live"):
            why[f"{x['strategy']}: {norm(x.get('blocked_by',''))}"] += 1
        elif x.get("kind") == "STP refused":
            why[f"{x['strategy']}: STP refused (no live STP opportunity in this direction)"] += 1
        elif x.get("kind") == "order" and x.get("result") not in ("opened", "STP refused"):
            why[f"{x['strategy']}: {x.get('result')}: {norm('; '.join(x.get('reasons') or []))}"] += 1
    for x in r["reentry"]: reentry_refs[x["reference"]] = x
    print(f"\n{str(b['t_open'])[:16]} B {b['strategy']} {b['direction']} {b['pips']} -> A dir {a['direction']}; re-entries {[(x['strategy'], x['pips']) for x in r['reentry']]}")
    for k, v in why.most_common(8): print(f"    {v:>3} {k}")
    tot.update({k.split(':')[0] + ':' + k.split(':', 1)[1][:70]: v for k, v in why.items()})
print("\nAll episodes, refusals of original-direction ideas (counted per idea record):")
for k, v in tot.most_common(25): print(f" {v:>4} {k}")
rs = [x for x in reentry_refs.values() if not x["owner"]]
print(f"\nDistinct bot re-entries in the original direction within 4h: {len(rs)}, net {round(sum(x['pips'] for x in rs),1)}, winners {sum(x['pips']>0 for x in rs)}")
