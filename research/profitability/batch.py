"""Runs named experiments over a fixed set of periods and writes every trade: python -m research.profitability.batch NAME PERIODS [KEY=JSON ...]"""
import csv, sys
from research.profitability.sim import *
from research.profitability.gates import gates
P = json.loads((STUDY / "data/periods.json").read_text())
def periods(which):
    w = lambda s: (date.fromisoformat(s) - timedelta(1), date.fromisoformat(s) + timedelta(5))
    def m(s): a = date.fromisoformat(s + "-01"); return a, date(a.year + a.month // 12, a.month % 12 + 1, 1)
    if which == "week1": return {"2026-07-13": w("2026-07-13")}
    if which == "weeks": return {s: w(s) for s in P["weeks"].values()}
    if which == "months": return {s: m(s) for s in P["months"].values()}
    if which == "years": return {f"{y}-{k:02d}": m(f"{y}-{k:02d}") for y in (2024, 2025, 2026) for k in range(1, 13) if (y, k) <= (2026, 9)}
def go(D, G, name, c, which, log=True):
    tr, no, by = [], {}, {}
    for p, (a, b) in periods(which).items():
        t, n = run(D, c, a, b, G); tr += [{"period": p} | x for x in t]; by[p] = round(sum(x["pips"] for x in t), 1)
        for k, v in n.items(): no[k] = no.get(k, 0) + v
    r = {"experiment": name, "periods": which, "config": asdict(c)} | stats(tr) | {"positive_periods": sum(v > 0 for v in by.values()), "of": len(by), "by_period": by, "refused": no}
    if log and tr:
        with (STUDY / "ledgers" / f"{name}.{which}.csv").open("w", newline="") as f: w = csv.DictWriter(f, tr[0]); w.writeheader(); w.writerows(tr)
        (STUDY / "ledgers" / f"{name}.{which}.json").write_text(json.dumps(r, indent=1))
    return r, tr
def line(r): return f"{r['experiment']:<34} n={r['trades']:<4} net {r['net']:+8.1f}  after 1 pip {r.get('net_1pip', 0):+8.1f}  /trade {r.get('per_trade', 0):+6.2f}  pf {r.get('pf')}  dd {r.get('max_dd')}  t {r.get('t')}  periods + {r['positive_periods']}/{r['of']}"
