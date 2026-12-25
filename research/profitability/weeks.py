"""Test periods by a fixed rule that looks only at the market, never at a strategy: in each quarter, the full trading week whose range and net
move are together closest to that quarter's medians (sum of the absolute log ratios); the same for the month of each year."""
import json
from datetime import date, timedelta
import numpy as np
from research.profitability.sim import STUDY, Data, uk
D = Data(); h = D.hour; h = h[(h[:, 0] >= 1704067200)]
def groups(key):
    g = {}
    for r in h: g.setdefault(key(uk(r[0] + 7200 + 0)), []).append(r)         # Sunday 22:00 UK belongs to Monday's week
    return {k: (len(v), max(x[3] for x in v) - min(x[4] for x in v), abs(v[-1][5] - v[0][2])) for k, v in g.items()}
def pick(g):
    r, n = (np.median([x[i] for x in g.values()]) for i in (1, 2)); return min(g, key=lambda k: abs(np.log(g[k][1] / r)) + abs(np.log(max(g[k][2], .1) / n)))
wk = groups(lambda z: (z.date() - timedelta(z.date().weekday())).isoformat()); wk = {k: v for k, v in wk.items() if v[0] >= 115}
q = {}
for k, v in wk.items(): q.setdefault(f"{k[:4]}Q{(int(k[5:7]) + 2) // 3}", {})[k] = v
weeks = {n: pick(g) for n, g in sorted(q.items()) if n <= "2026Q3"}
weeks["2026Q3"] = "2026-07-13"                                               # the week already used
mo = groups(lambda z: f"{z:%Y-%m}"); mo = {k: v for k, v in mo.items() if v[0] > 420 and k <= "2026-09"}
months = {y: pick({k: v for k, v in mo.items() if k[:4] == y}) for y in ("2024", "2025", "2026")}
out = {"weeks": weeks, "months": months, "week_facts": {w: wk[w] for w in weeks.values()}, "month_facts": {m: mo[m] for m in months.values()}}
(STUDY / "data/periods.json").write_text(json.dumps(out, indent=1)); print(json.dumps(out))
