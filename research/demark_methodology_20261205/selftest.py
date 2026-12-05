"""Hand-checkable synthetic checks of td.py and momentum.py (run: python3 selftest.py)."""
import td, momentum as mo

def mk(closes, rng=1.0):
    B = []
    for i, c in enumerate(closes):
        o = closes[i - 1] if i else c
        B.append(dict(o=o, h=max(o, c) + rng, l=min(o, c) - rng, c=c))
    return B

# 1. a buy setup: flip then 9 closes each below the close 4 earlier
cl = [100 + k for k in range(10)] + [107 - 2 * k for k in range(12)]   # flip at index 11 (5 < 7, 7 > 6)
S, E = td.sequential(mk(cl))
s9 = [e for e in E if e["kind"] == "setup9" and e["side"] == "buy"]
assert len(s9) == 1 and s9[0]["start"] == 11 and s9[0]["i"] == 19, s9
print("setup9 at", s9[0]["i"], "perfected", s9[0]["perfected"], "tdst", s9[0]["tdst"], "risk", s9[0]["risk"])
# TDST = highest true high of bars 1-9
a = s9[0]["start"]; B = mk(cl)
assert s9[0]["tdst"] == max(max(B[j]["h"], B[j - 1]["c"]) for j in range(a, a + 9))
# 2. a steady decline gives a countdown 13 with the bar-8 qualifier
cl2 = [100 + k for k in range(10)] + [107 - 2 * k for k in range(40)]
S, E = td.sequential(mk(cl2, 0.5))
c13 = [e for e in E if e["kind"] == "cd13"]
assert c13, "no countdown 13"
e = c13[0]; B = mk(cl2, 0.5)
assert B[e["i"]]["l"] <= e["bar8_close"] and B[e["i"]]["c"] <= B[e["i"] - 2]["l"]
print("cd13 at", e["i"], "bars", e["bars"], "risk", e["risk"])
# 3. cancellation by a true low above TDST
cl3 = [100 + k for k in range(10)] + [107 - 2 * k for k in range(12)] + [86 + 4 * k for k in range(12)]
S, E = td.sequential(mk(cl3, 0.3))
print("events", [(x["kind"], x["side"], x["i"], x.get("why")) for x in E if x["kind"] != "setup9"][:6])
assert any(x["kind"] == "cd_cancel" and x["side"] == "buy" for x in E)
# 4. REI bounded and DeMarker in [0,1]
R = mo.rei(mk(cl2)); D = mo.demarker(mk(cl2))
assert all(-100 <= r <= 100 for r in R if r is not None) and all(0 <= d <= 1 for d in D if d is not None)
print("REI end", round(R[-1]), "DeM end", round(D[-1], 2))
print("selftest OK")
