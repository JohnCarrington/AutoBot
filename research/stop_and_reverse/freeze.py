"""Best 2024 setting + hours + start of day per mechanism, frozen before 2025 is opened."""
import json, sar
H = {"": "00:00-20:30", "_0700_2030": "07:00-20:30", "_0700_1700": "07:00-17:00"}; out = {}
Y = {h: json.load(open(sar.WORK / f"year_2024{h}.json")) for h in H}
for g, f in sar.GROUPS.items():
    c = [(r[md]["net"] / len(y["days"]), n, h, md, r[md]) for h, y in Y.items() for n, r in y["settings"].items() if f(n) for md in ("prevailing", "fresh")]
    c.sort(key=lambda x: -x[0]); v, n, h, md, r = c[0]; out[g] = dict(setting=n, hours=H[h], tag=h, start=md, dev_net_per_day=round(v, 2), positive=sum(x[0] > 0 for x in c), tried=len(c))
    print(g, "|", *[f"{x[1]} {H[x[2]]} {x[3]} {x[0]:+.2f}/day ({x[4]['trades']/len(Y[x[2]]['days']):.1f} trades, PF {x[4]['pf']})" for x in c[:4]], f"positive {out[g]['positive']} of {len(c)}", sep="\n    ")
json.dump(out, open(sar.WORK / "frozen.json", "w"), indent=1)
