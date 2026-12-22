"""The frozen choices on 2024, 2025 and the December broker days."""
import json, numpy as np, sar
W = sar.WORK; F = json.load(open(W / "frozen.json")); rng = np.random.default_rng(1)
def row(lab, r, n):
    v = np.array(list(r["daily"].values())); b = rng.choice(v, (5000, len(v))).mean(1)
    print(f"  {lab:10s} {n} days | net {r['net']:+8.1f} | {r['net']/n:+6.2f}/day (95% {np.quantile(b,.025):+.1f} to {np.quantile(b,.975):+.1f}) | {r['trades']/n:.1f} trades/day | PF {r['pf']} | maxDD {r['dd']} | false {r['false']}/{r['reversals']} | captured {r['captured']}% | days>=100 {r['hundred']} | losing days {r['losing']}")
for g, f in F.items():
    print(g, "->", f["setting"], f["hours"], f["start"])
    for y in ("2024", "2025", "broker"):
        Y = json.load(open(W / f"year_{y}{f['tag']}.json")); row(y, Y["settings"][f["setting"]][f["start"]], len(Y["days"]))
C = {y: json.load(open(W / f"corr_{y}.json")) for y in ("2024", "2025", "broker")}
one = "DC15+15m r1 | cap 0 | mat 45 | fail 0 | retest 10 | 07:00-17:00 prevailing"
print("CORRECTED (primary):", one)
for y, c in C.items(): row(y, c["results"][one], c["days"]["07:00-17:00"])
for t in ("DC15+15m r1", "15m r2"):
    for x in ("retest 0 ", "retest 5 ", "retest 10 "):
        print(f"family {t} {x}", *[(y, "mean %+.2f/day, positive %d of %d" % (np.mean(z), sum(q > 0 for q in z), len(z))) for y, c in C.items() for z in [[r["net"] / c["days"][k.split(" | ")[-1].split()[0]] for k, r in c["results"].items() if k.startswith(t + " |") and x in k]]])
a, b = (np.array([C[y]["results"][k]["net"] / C[y]["days"][k.split(" | ")[-1].split()[0]] for k in C["2024"]["results"]]) for y in ("2024", "2025"))
print("correlation of 2024 and 2025 results across the 1,450 combinations:", round(float(np.corrcoef(a, b)[0, 1]), 2), "| positive in both years:", int(((a > 0) & (b > 0)).sum()))
