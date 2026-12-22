"""python corrshow.py <x> [n]: best n combinations, plus each correction on its own."""
import json, sys, sar
w = sys.argv[1]; n = int(sys.argv[2]) if len(sys.argv) > 2 else 15
C = json.load(open(sar.WORK / f"corr_{w}.json")); R = C["results"]; Dn = C["days"]
nd = lambda k: Dn[k.split(" | ")[-1].split()[0]]
def line(k): r = R[k]; q = nd(k); return f"{k:78s} {r['net']/q:+7.2f}/day net {r['net']:+8.1f} trades {r['trades']/q:4.1f}/day PF {r['pf']:5.2f} DD {r['dd']:6.0f} false {r['false']}/{r['reversals']} captured {r['captured']}% days>=100 {r['hundred']}/{q}"
s = sorted(R, key=lambda k: -R[k]["net"] / nd(k))
print(f"{w}: {len(s)} combinations, {sum(R[k]['net'] > 0 for k in s)} positive\nBEST"); print(*[line(k) for k in s[:n]], sep="\n")
for b in ("15m r2", "DC15+15m r1"):
    print("ONE AT A TIME", b); base = [b, "cap 0", "mat 0", "fail 0", "retest 0", "00:00-20:30 prevailing"]
    for i, v in [(0, b)] + [(1, f"cap {c}") for c in (20, 25, 30, 35)] + [(2, f"mat {c}") for c in (30, 45, 60)] + [(3, "fail 1"), (4, "retest 5"), (4, "retest 10")] + [(5, f"{h} {m}") for h in ("00:00-20:30", "07:00-20:30", "07:00-17:00") for m in ("prevailing", "fresh")][1:]:
        q = list(base); q[i] = v; print(line(" | ".join(q)))
print("OPENING MOVE"); print(*[line(k) for k in R if k.startswith("opening")], sep="\n")
