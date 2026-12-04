"""Research 7, part A analysis (Q1 frequency, Q2 what separates genuine from failed breakouts). Reads events.json.
Every comparison is shown for the structural levels AND for the SHAM control (the same levels shifted 15-35 pips):
a feature that separates failures at real levels but equally at sham prices says nothing about structure."""
import json, os
from collections import Counter
R = os.path.dirname(os.path.abspath(__file__))
D = json.load(open(os.path.join(R, "events.json")))
E, PR = D["events"], D["probes"]
OUT = []; say = lambda *a: OUT.append(" ".join(str(x) for x in a))
STRUCT = ("TURN", "PDHL", "ASIA", "LON")
st = [e for e in E if e["fam"] in STRUCT]; sh = [e for e in E if e["fam"] == "SHAM"]


def fr(xs):
    d = [x for x in xs if x["res"] != "UNRESOLVED"]
    f = sum(x["res"] == "FAILED" for x in d)
    return (f, len(d))


def show(xs):
    f, n = fr(xs)
    return f"n={len(xs):>5} failed {f:>4}/{n:<5} ({100 * f / n:4.1f}%)" if n else f"n={len(xs):>5} -"


def z(a, b):
    (fa, na), (fb, nb) = fr(a), fr(b)
    if min(na, nb) < 10: return ""
    p = (fa + fb) / (na + nb); se = (p * (1 - p) * (1 / na + 1 / nb)) ** .5
    return f"z={(fa / na - fb / nb) / se:+.1f}" if se else ""


say("=" * 118)
say("Q1. HOW OFTEN A BREAKOUT OF A STRUCTURAL LEVEL FAILS (5-min close beyond the 3-pip zone; failed = a close back")
say("    through the whole zone before price gets 20 pips beyond the level; 24 h), GBPUSD 2024 - 3 Dec 2026")
for fam in STRUCT + ("R2S2", "RN00", "SHAM"):
    xs = [e for e in E if e["fam"] == fam]
    say(f"  {fam:<5} {show(xs)}  sustained {sum(x['res'] == 'SUSTAINED' for x in xs):>4} unresolved {sum(x['res'] == 'UNRESOLVED' for x in xs):>3}"
        f" | wick-only probes (no close beyond) {PR[fam]:>5} | up {show([x for x in xs if x['dir'] == 'up'])} | down {show([x for x in xs if x['dir'] == 'down'])}")
say(f"  ALL STRUCTURAL {show(st)}   vs SHAM {show(sh)} {z(st, sh)}")
say("  by year: " + " | ".join(f"{y} {show([e for e in st if e['year'] == y])} sham {100 * fr([e for e in sh if e['year'] == y])[0] / fr([e for e in sh if e['year'] == y])[1]:.1f}%" for y in (2024, 2025, 2026)))
fl = [e for e in st if e["res"] == "FAILED"]
mins = sorted(e["mins_to_res"] for e in fl); ext = sorted(e["ext"] for e in fl)
q = lambda v, p: v[min(len(v) - 1, int(p * len(v)))]
say(f"  failed breakouts: minutes to the reclaim median {q(mins, .5)} (IQR {q(mins, .25)}-{q(mins, .75)}); furthest beyond the level before "
    f"failing median {q(ext, .5)} pips (IQR {q(ext, .25)}-{q(ext, .75)}); within 1 hour {100 * sum(m <= 60 for m in mins) / len(mins):.0f}%")
say(f"  merged (several levels within 5 pips broken together): {show([e for e in st if e['merged']])} vs single {show([e for e in st if not e['merged']])}")
say("  for scale: a driftless random walk from a close 3-6 pips beyond the level reaches L-3 before L+20 about 60-70% of the time")

say("=" * 118)
say("Q2. WHAT IS KNOWN AT THE BREAKOUT CLOSE, AND WHAT CAN BE SEEN LATER (failure share; structural | SHAM control)")


def table(name, bins):
    say(f"  {name}:")
    for lab, f in bins:
        a = [e for e in st if f(e)]; b = [e for e in sh if f(e)]
        say(f"     {lab:<34} {show(a)} {z(a, [e for e in st if not f(e)]):<7} | sham {show(b)} {z(b, [e for e in sh if not f(e)])}")


table("close beyond the level at the breakout (pips)", [(f"{a}-{b}", (lambda a, b: lambda e: a <= e["close_beyond"] < b)(a, b)) for a, b in ((3, 4), (4, 6), (6, 10), (10, 99))])
table("breakout candle body in the break direction (pips)", [(f"{a}-{b}", (lambda a, b: lambda e: a <= e["body"] < b)(a, b)) for a, b in ((-99, 2), (2, 4), (4, 8), (8, 99))])
table("move in the hour before (pips, break direction)", [(f"{a}-{b}", (lambda a, b: lambda e: a <= e["approach60"] < b)(a, b)) for a, b in ((-99, 5), (5, 10), (10, 20), (20, 999))])
table("UK time", [("Asia <07", lambda e: e["uk"] < 7), ("London 07-12", lambda e: 7 <= e["uk"] < 12), ("New York 12-17", lambda e: 12 <= e["uk"] < 17), ("late 17+", lambda e: e["uk"] >= 17)])
table("analyser at the breakout", [("trend/emerging WITH the break", lambda e: e["with_trend"]), ("trend/emerging AGAINST", lambda e: e["against_trend"]),
                                    ("consolidation / ranging", lambda e: not e["with_trend"] and not e["against_trend"])])
table("the day's move (vs the 00:00 UK open)", [("break with the day", lambda e: e["with_day"]), ("break against the day", lambda e: not e["with_day"])])
table("100 EMA", [("close beyond the 100 EMA in the break direction", lambda e: e["e100_side"]), ("not", lambda e: not e["e100_side"])])
table("earlier touches of the zone", [("1", lambda e: e["touches"] <= 1), ("2", lambda e: e["touches"] == 2), ("3+", lambda e: e["touches"] >= 3)])
table("first break of the level", [("first", lambda e: e["nbreak"] == 0), ("re-break after a failure", lambda e: e["nbreak"] > 0)])
table("previous day's range", [(f"{a}-{b}", (lambda a, b: lambda e: e["prev_range"] is not None and a <= e["prev_range"] < b)(a, b)) for a, b in ((0, 70), (70, 100), (100, 999))])
say("  LATER INFORMATION (only usable after it is known):")
nr = lambda e: e["mins_to_res"] is None or e["mins_to_res"] > 60
table("hourly close of the breakout's hour beyond the zone (events not resolved within the hour)",
      [("hourly close beyond", lambda e: e["hour_close_beyond"] is True and nr(e)), ("hourly close back inside", lambda e: e["hour_close_beyond"] is False and nr(e))])
say("  conditional on how far price has already gone beyond the level without failing (failure share of the rest):")
for x in (3, 5, 8, 10, 12, 15):
    a = [e for e in st if e["res"] == "SUSTAINED" or e["ext"] >= x]; b = [e for e in sh if e["res"] == "SUSTAINED" or e["ext"] >= x]
    say(f"     reached {x:>2} pips beyond: {show(a)} | sham {show(b)}")
say("  conditional on time without resolution (failure share of the rest):")
for m in (15, 30, 60, 120, 240):
    a = [e for e in st if e["mins_to_res"] is None or e["mins_to_res"] > m]; b = [e for e in sh if e["mins_to_res"] is None or e["mins_to_res"] > m]
    say(f"     unresolved after {m:>3} min: {show(a)} | sham {show(b)}")
open(os.path.join(R, "fb_analyse_output.txt"), "w").write("\n".join(OUT) + "\n")
print("\n".join(OUT))
