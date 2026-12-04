"""Research 5 Q6: do existing strategies already take the hypothesis setups? Candidate entries (aligned days, every
level, unique entry) in the windows where the 6e50e66 behaviour is known:
  * 23 Nov - 2 Dec: the 6e50e66 replay (its trades) and its read-only audit (every idea any strategy produced,
    taken or refused, with its gates);
  * 9 Nov - 3 Dec: the live bot's trades (older code).
An existing strategy "covers" a candidate when it opened (or produced an idea) in the same direction within 30
minutes before or after the candidate entry. Writes overlap_output.txt."""
import json, os
from datetime import datetime, timedelta
R = os.path.dirname(os.path.abspath(__file__))
MO = "/home/autobot/worktrees/autobot-missed-opps/research/missed_opportunities_20261203"
P = lambda x: datetime.fromisoformat(str(x).replace("Z", "+00:00").replace(" ", "T"))
tr = json.load(open(os.path.join(R, "trades.json")))
cand = {}
for x in tr:
    if x["aligned"] and x["stop_kind"] == "swing" and x["target"] in ("R2+R3", "S2+S3"):
        cand[(x["entry_time"], x["direction"])] = x
base = json.load(open(os.path.join(MO, "out.json")))
aud = [json.loads(l) for l in open(os.path.join(MO, "audit.jsonl"))]
live = []
for l in open("/home/autobot/research/remaining_travel_20261204/snap/records/GBPUSD/trades.jsonl"):
    e = json.loads(l)
    if e["event"] == "closed":
        live.append(e)
OUT = []
say = lambda *a: OUT.append(" ".join(str(x) for x in a))
W = timedelta(minutes=30)
for name, lo, hi in (("baseline replay window 23 Nov - 2 Dec", "2026-11-23", "2026-12-03"), ("live window 9 Nov - 3 Dec", "2026-11-09", "2026-12-04")):
    cs = [x for (t, d), x in sorted(cand.items()) if lo <= t[:10] < hi]
    say(f"{name}: {len(cs)} candidate entries")
    for x in cs:
        T = P(x["entry_time"])
        bt = [b for b in base if b["direction"] == x["direction"] and abs(P(b["opened"]) - T) <= W]
        ideas = [a for a in aud if a["direction"] == x["direction"] and abs(P(a["time"]) - T) <= W]
        lv = [e for e in live if e["direction"] == x["direction"] and abs(P(e["opened_utc"]) - T) <= W]
        say(f"  {x['entry_time'][:16]} {x['direction']:<4} at {x['level']} entry {x['entry']} sim pips {x['pips']:+.1f} ({x['exit']})")
        if lo == "2026-11-23":
            say(f"     baseline trades: {[(b['opened'][11:16], b['strategy'], b['pips']) for b in bt] or 'none'}")
            say(f"     baseline ideas:  {sorted({(a['strategy'], 'taken' if a['allowed'] and a['sent_live'] else 'refused') for a in ideas}) or 'none'}")
        say(f"     live trades:     {[(e['opened_utc'][11:16], e['strategy'], e['pips']) for e in lv] or 'none'}")
open(os.path.join(R, "overlap_output.txt"), "w").write("\n".join(OUT) + "\n")
print("\n".join(OUT))
