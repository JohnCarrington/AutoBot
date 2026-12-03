"""Q5 under the current baseline: original-direction ideas in the 4 h after each profitable mechanical exit in the
production-code replay (out_A / decisions_A, 23 Nov - 2 Dec), and the gate that refused them. Read only."""
import contextlib, io, json, collections, sys
from datetime import timedelta
sys.path.insert(0, "/home/autobot/research/continuation_reentry_20261203")
with contextlib.redirect_stdout(io.StringIO()):
    import analyse as A
R = "/home/autobot/research/opposite_position_20261203"
A.dec = [json.loads(l) for l in open(f"{R}/decisions_A.jsonl")]
for x in A.dec: x["_t"] = A.ts(x["time_utc"]) if x.get("time_utc") else None
rows = json.load(open("sim_rows_replayA.json"))
trig = {}
for r in rows:
    if r["trigger"] == "E1": trig[(r["t0"], r["dir"], r["a_strategy"])] = r
tot = collections.Counter(); main = collections.Counter(); n = 0
for (t0, d, s), r in sorted(trig.items()):
    t0 = A.ts(t0[:19].replace(" ", "T"))
    ss = A.refusals(d, t0, t0 + timedelta(hours=4))
    g = collections.Counter(A.main_gate(x) if x["gates"] or x["opened"] else "no refusal recorded" for x in ss)
    n += len(ss); main.update(g)
    for x in ss:
        for k in x["gates"]: tot[k] += 1
    print(f"{str(t0)[5:16]} {s[:20]:<20} {d:<4} setups {len(ss):>3}: {dict(g)}")
print(f"\nAll: {n} setups (windows may overlap); main gate: ")
for k, v in main.most_common(): print(f"  {v:>4} {k}")
print("refused at least once by:")
for k, v in tot.most_common(): print(f"  {v:>4} {k}")
