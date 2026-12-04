"""Research 6, part A analysis (Q1, Q2): accuracy of the analyser's trend-end calls, detection lag, and the
behaviour that separates pullbacks from exhaustion and reversal. Reads episodes.json; writes analyse_a_output.txt."""
import json, os, bisect, re
from datetime import datetime
from common import R, load, states, SCALE

d = json.load(open(os.path.join(R, "episodes.json")))
E, B = d["episodes"], d["base"]
OUT = []; say = lambda *a: OUT.append(" ".join(str(x) for x in a))


def rate(xs):
    n = len(xs)
    if not n: return "n=0"
    c = sum(x["result"] == "CONTINUATION" for x in xs); r = sum(x["result"] == "REVERSAL" for x in xs)
    return f"n={n:>5}  continued {100*c/n:4.0f}%  reversed {100*r/n:4.0f}%  neither {100*(n-c-r)/n:3.0f}%"


def reason_kind(e):
    t = e["reason"]
    if e["ended_by"] == "emerging trend": return "opposite emerging trend (rejection / breakout the other way)"
    if "ran out of steam" in t: return "the consolidation reading (ran out of steam)"
    if "went flat" in t: return "the ranging reading (went flat)"
    if "100 EMA" in t and "cancelled" not in t: return "closes back past the 100 EMA"
    if "nothing new" in t or "fade" in t: return "faded: nothing new for 24 candles"
    if "cancelled" in t: return "emerging trend cancelled (back past its level / bands)"
    if e["ended_by"] == "ranging" or "ranging" in t: return "the ranging reading"
    if "consolidation" in t: return "the consolidation reading"
    return "other: " + t[:50]


say("=" * 100)
say("Q1. THE ANALYSER'S TREND-END CALLS, 2024 - 3 Dec 2026 (6e50e66 analyser, production switches)")
say("   outcome from the call: CONTINUED = beyond the old extreme by >3 pips first; REVERSED = 30 pips back from the")
say("   old extreme first (the bot's own trend scale); NEITHER within 24 h")
tr = [e for e in E if e["reached_trend"]]; em = [e for e in E if not e["reached_trend"]]
say(f"  established trends ('trend' state reached), end calls: {rate(tr)}")
for k in sorted({reason_kind(e) for e in tr}):
    say(f"      {k:<62} {rate([e for e in tr if reason_kind(e) == k])}")
for tt in ("slow grind", "strong push"):
    say(f"      trend type {tt:<51} {rate([e for e in tr if e.get('trend_type') == tt])}")
say(f"  emerging trends that never became 'trend', end calls: {rate(em)}")
for k in sorted({reason_kind(e) for e in em}):
    say(f"      {k:<62} {rate([e for e in em if reason_kind(e) == k])}")
say(f"  by year (established): " + "; ".join(f"{y} {rate([e for e in tr if e['year'] == y])}" for y in (2024, 2025, 2026)))
say("")
say("  base rate: every finished hourly candle inside a 'trend' state (the same outcome rule, extreme so far):")
say(f"      {rate(B)}")
say("  matched on the pullback from the extreme at the decision (end calls of established trends vs hourly base):")
for a, b in ((0, 5), (5, 10), (10, 15), (15, 20), (20, 30), (30, 999)):
    say(f"      pullback {a:>2}-{b:<3} pips: calls {rate([e for e in tr if a <= e['pullback'] < b])}  | base {rate([x for x in B if a <= x['pullback'] < b])}")

# ---- lag and misses: genuine turning points (30-pip zigzag, hindsight labels only) over the whole history
c5, T, e100, rsi, H, HT = load()
S = states(); ST = [s["t"] for s in S]
piv = []; direction = None
for c in c5:
    if direction is None: ext, ext_t, direction = c["sh"], c["t"], "up"; continue
    if direction == "up":
        if c["sh"] > ext: ext, ext_t = c["sh"], c["t"]
        elif ext - c["sl"] >= SCALE: piv.append((ext_t, ext, "H")); direction = "down"; ext, ext_t = c["sl"], c["t"]
    else:
        if c["sl"] < ext: ext, ext_t = c["sl"], c["t"]
        elif c["sh"] - ext >= SCALE: piv.append((ext_t, ext, "L")); direction = "up"; ext, ext_t = c["sh"], c["t"]
first, last = S[0]["t"], S[-1]["t"]
piv = [p for p in piv if first < p[0] < last]
say("")
say(f"  LAG AND MISSES: {len(piv)} genuine turning points (30-pip zigzag on the chart price, hindsight) in the period")
calls_at = {}
for e in E: calls_at.setdefault(e["D"], []).append((datetime.fromisoformat(e["call"]), e))
for D in calls_at: calls_at[D].sort(key=lambda x: x[0])
lag_pips, lag_min, n_state, n_call, n_trend = [], [], {}, 0, 0
for k, (t, px, kind) in enumerate(piv):
    D = "up" if kind == "H" else "down"            # the trend that ended at this turning point
    i = bisect.bisect_right(ST, t) - 1
    st = S[i] if i >= 0 else None
    key = (st["state"] + (" " + st["direction"] if st["direction"] not in ("none", None) else "")) if st else "?"
    rel = "in the ending trend's direction" if st and st["direction"] == D and st["state"] in ("emerging trend", "trend") else \
          ("possible reversal" if st and st["state"] == "possible reversal" else
           ("already the new direction" if st and st["state"] in ("emerging trend", "trend") else "consolidation / ranging"))
    if st and st["state"] == "trend" and st["direction"] == D: n_trend += 1
    n_state[rel] = n_state.get(rel, 0) + 1
    # the first end call of an episode in direction D after the extreme, before the next turning point
    nxt = piv[k + 1][0] if k + 1 < len(piv) else last
    cs = [e for tt, e in calls_at.get(D, []) if t <= tt < nxt]
    if rel == "in the ending trend's direction" and cs:
        n_call += 1; e = cs[0]
        lag_pips.append(abs(px - e["call_px"])); lag_min.append((datetime.fromisoformat(e["call"]) - t).total_seconds() / 60)
say("      the analyser's state at the turning point: " + "; ".join(f"{k} {v}" for k, v in sorted(n_state.items(), key=lambda kv: -kv[1])))
say(f"      of which 'trend' in the ending direction: {n_trend}")
lag_pips.sort(); lag_min.sort()
if lag_pips:
    m = len(lag_pips) // 2
    say(f"      when the analyser was in the ending direction, its end call came a median {lag_pips[m]:.1f} pips "
        f"(IQR {lag_pips[len(lag_pips)//4]:.1f}-{lag_pips[3*len(lag_pips)//4]:.1f}) and {lag_min[m]:.0f} minutes after the extreme ({n_call} turning points)")

# ---- Q2: behaviour at the decision
say("")
say("=" * 100)
say("Q2. WHAT DISTINGUISHES A PULLBACK FROM EXHAUSTION / REVERSAL (established-trend end calls; hourly base where available)")
def split(name, f, pool, labels):
    for lab, fn in labels:
        say(f"      {name:<48} {lab:<22} {rate([x for x in pool if fn(x)])}")
for pool_name, pool in (("end calls", tr), ("hourly base", B)):
    say(f"   {pool_name}:")
    split("rule 3 hourly MACD tiring (on the trend)", None, pool, (("tiring", lambda x: x.get("tiring") is True), ("not tiring", lambda x: x.get("tiring") is False)))
    split("hourly close past the last hourly swing", None, pool, (("broken", lambda x: x.get("struct_break") is True), ("not broken", lambda x: x.get("struct_break") is False)))
    split("both", None, pool, (("tiring and broken", lambda x: x.get("tiring") and x.get("struct_break")),))
say("   end calls only:")
split("close past the 5m 100 EMA at the call", None, tr, (("past", lambda x: x["past_e100"]), ("not past", lambda x: not x["past_e100"])))
split("5m RSI 3 at the call (on the trend's side)", None, tr, (
    ("stretched back (<30 up/>70 down)", lambda x: x["rsi"] is not None and ((x["D"] == "up" and x["rsi"] < 30) or (x["D"] == "down" and x["rsi"] > 70))),
    ("30-70", lambda x: x["rsi"] is not None and 30 <= x["rsi"] <= 70),
    ("still with the trend", lambda x: x["rsi"] is not None and ((x["D"] == "up" and x["rsi"] > 70) or (x["D"] == "down" and x["rsi"] < 30)))))
for nm, key in (("the trend's move before the call (pips)", "move"), ("minutes since the extreme", "min_since_x"), ("UK time of the call", "uk")):
    v = sorted(x[key] for x in tr); a, b = v[len(v) // 3], v[2 * len(v) // 3]
    split(nm, None, tr, ((f"< {a}", lambda x, a=a: x[key] < a), (f"{a}-{b}", lambda x, a=a, b=b: a <= x[key] < b), (f">= {b}", lambda x, b=b: x[key] >= b)))
split("old trend direction", None, tr, (("up", lambda x: x["D"] == "up"), ("down", lambda x: x["D"] == "down")))
open(os.path.join(R, "analyse_a_output.txt"), "w").write("\n".join(OUT) + "\n")
print("\n".join(OUT))

# ---- Q2 controlled for the pullback already made (a deeper pullback is itself nearer the 30-pip mark)
OUT2 = []
OUT2.append("")
OUT2.append("Q2 CONTROLLED: reversal rate WITHIN the same pullback band (end calls of established trends; base where marked)")
feats = [
    ("closed past the 5m 100 EMA", lambda x: x["past_e100"]),
    ("5m RSI 3 stretched back against the trend", lambda x: x["rsi"] is not None and ((x["D"] == "up" and x["rsi"] < 30) or (x["D"] == "down" and x["rsi"] > 70))),
    ("rule 3 hourly MACD tiring", lambda x: x.get("tiring") is True),
    ("70+ minutes since the extreme", lambda x: x["min_since_x"] >= 70),
    ("trend move 25+ pips before the call", lambda x: x["move"] >= 25),
    ("call 08:35-15:45 UK", lambda x: 8.58 <= x["uk"] < 15.75),
    ("ended by the 100 EMA or the fade (not consolidation/ranging)", lambda x: reason_kind(x) in ("closes back past the 100 EMA", "faded: nothing new for 24 candles")),
]
def rr(xs):
    return (f"{100*sum(x['result']=='REVERSAL' for x in xs)/len(xs):4.0f}% (n {len(xs)})") if xs else "   - (n 0)"
for nm, fn in feats:
    cells = []
    for a, b in ((5, 10), (10, 15), (15, 20), (20, 30)):
        pool = [e for e in tr if a <= e["pullback"] < b]
        cells.append(f"{a}-{b}: yes {rr([e for e in pool if fn(e)])} no {rr([e for e in pool if not fn(e)])}")
    OUT2.append(f"   {nm:<60} " + " | ".join(cells))
cells = []
for a, b in ((5, 10), (10, 15), (15, 20), (20, 30)):
    pool = [x for x in B if a <= x["pullback"] < b]
    cells.append(f"{a}-{b}: yes {rr([x for x in pool if x.get('tiring') is True])} no {rr([x for x in pool if x.get('tiring') is False])}")
OUT2.append(f"   {'BASE: rule 3 hourly MACD tiring':<60} " + " | ".join(cells))
# lag: share of genuine turns where the end call came before price had moved 30 pips back
if lag_pips:
    OUT2.append(f"   turning points with the analyser in the ending direction: end call within 30 pips of the extreme in "
                f"{sum(1 for x in lag_pips if x < 30)} of {len(lag_pips)} ({100*sum(1 for x in lag_pips if x < 30)/len(lag_pips):.0f}%); "
                f"within 10 pips {sum(1 for x in lag_pips if x < 10)}; no end call before the next turning point "
                f"{n_state.get(chr(105)+'n the ending trend' + chr(39) + 's direction', 0) - len(lag_pips)}")
OUT.extend(OUT2)
open(os.path.join(R, "analyse_a_output.txt"), "w").write("\n".join(OUT) + "\n")
print("\n".join(OUT2))
