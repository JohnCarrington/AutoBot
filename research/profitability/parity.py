"""The simulator must give the approved-rules baseline's trades (12-17 July 2026) exactly."""
import json
from datetime import date
from research.profitability.sim import *
D = Data(); bad = 0
for src, n in (("EMA_B", "WEEK_EMA_B_ALONE"), ("SG", "WEEK_SG_ORIGINAL_ALONE")):
    for tag in ("recorded",):
        old = json.loads((STUDY / f"baseline_peer_runs3/{n}_CURRENT.{tag}.json").read_text())["periods"]["week"]["trades"]
        new, no = run(D, Cfg(source=src), date(2026, 7, 12), date(2026, 7, 18))
        A = [(x["opened"][:19], float(x["entry"]), x["closed"][:19], round(float(x["pips"]), 1)) for x in old]; B = [(x["opened"][:19], x["entry"], x["closed"][:19], x["pips"]) for x in new]
        print(n, tag, len(A), "expected", len(set(A) & set(B)), "identical", len(B), "here", stats(new), no); bad += A != B
        for x in sorted(set(A) ^ set(B)): print("   ", "baseline" if x in A else "sim     ", x)
print("PARITY", "OK" if not bad else "FAILED")
