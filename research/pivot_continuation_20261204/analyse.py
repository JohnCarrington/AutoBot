"""Research 5 analysis: progression tables (part 1), trading tables (part 2), entry-zone behaviour (Q5), by year,
Mondays apart. Reads progression.json and trades.json; writes analyse_output.txt."""
import json, os, statistics as st
from collections import defaultdict

R = os.path.dirname(os.path.abspath(__file__))
prog = json.load(open(os.path.join(R, "progression.json")))
tr = json.load(open(os.path.join(R, "trades.json")))
OUT = []
say = lambda *a: OUT.append(" ".join(str(x) for x in a))


def stats(q):
    p = [x["pips"] for x in sorted(q, key=lambda x: x["exit_time"])]
    w = [x for x in p if x > 0]; l = [x for x in p if x < 0]
    eq = pk = dd = 0.0
    for x in p:
        eq += x; pk = max(pk, eq); dd = max(dd, pk - eq)
    pf = sum(w) / -sum(l) if l else float("inf")
    return dict(n=len(p), w=len(w), l=len(l), wr=round(100 * len(w) / len(p), 1) if p else 0, net=round(sum(p), 1),
                pf=round(pf, 2) if pf != float("inf") else "inf", dd=round(dd, 1))


def fmt(s):
    return f"n={s['n']:>4} W/L {s['w']:>3}/{s['l']:<3} WR {s['wr']:>5}% net {s['net']:>+8.1f} PF {s['pf']!s:>5} DD {s['dd']:>6.1f}"


def pct(a, b):
    return f"{a}/{b} ({100 * a / b:.0f}%)" if b else "-"


def med(v):
    v = [x for x in v if x is not None]
    return round(st.median(v), 1) if v else "-"


def q25(v):
    v = sorted(x for x in v if x is not None)
    return (round(v[len(v) // 4], 1), round(v[(3 * len(v)) // 4], 1)) if v else ("-", "-")


SETS = [("buy", "S1", ["P", "R1", "R2", "R3"]), ("buy", "S2", ["S1", "P", "R1", "R2", "R3"]),
        ("sell", "R1", ["P", "S1", "S2", "S3"]), ("sell", "R2", ["R1", "P", "S1", "S2", "S3"])]
for label, dayset in (("Tuesday-Friday (main)", lambda r: r["wd"] != 0), ("Mondays (pivots from the short Sunday candle)", lambda r: r["wd"] == 0)):
    say("=" * 110)
    say(f"PART 1. PRICE PROGRESSION, chart price, {label}")
    days = {r["day"] for r in prog if dayset(r)}
    ab = {r["day"] for r in prog if dayset(r) and r["side"] == "above"}
    say(f"  days {len(days)}; opened at/above P {len(ab)} ({100 * len(ab) / len(days):.0f}%), below {len(days) - len(ab)}")
    for d, lv, tgs in SETS:
        for al in (True, False):
            q = [r for r in prog if dayset(r) and r["direction"] == d and r["level"] == lv and r["aligned"] == al]
            t = [r for r in q if r["touched"]]
            nm = [r for r in q if not r["touched"] and r["closest"] is not None and r["closest"] <= 10]
            say(f"  {'HYPOTHESIS' if al else 'control   '} {d:<4} at {lv} ({'opened ' + ('above' if (d == 'buy') == al else 'below') + ' P'}): "
                f"touched {pct(len(t), len(q))}; near miss 3-10 pips {len(nm)}")
            if not t:
                continue
            say(f"      overshoot beyond {lv} after the touch (rest of day): median {med([r['overshoot_day'] for r in t])}, "
                f"IQR {q25([r['overshoot_day'] for r in t])}; reached the next level beyond {pct(sum(1 for r in t if r['next_level_hit']), len(t))}; "
                f"an hourly close beyond {lv} {pct(sum(r['hourly_close_beyond'] for r in t), len(t))}")
            say(f"      favourable excursion to 20:30 from {lv}: median {med([r['mfe_to_2030'] for r in t])}, IQR {q25([r['mfe_to_2030'] for r in t])}")
            for g in tgs:
                h = [r for r in t if r.get(f"hit_{g}_by2030")]
                hd = [r for r in t if r.get(f"hit_{g}")]
                say(f"      -> {g:<3} dist med {med([r['dist'][g] for r in t]):>6}: by 20:30 {pct(len(h), len(t)):<14} by day end {pct(len(hd), len(t)):<14} "
                    f"median minutes {med([r[f'min_{g}'] for r in h])}; adverse excursion before it, median {med([r[f'mae_{g}'] for r in h])} "
                    f"(IQR {q25([r[f'mae_{g}'] for r in h])})")

say("=" * 110)
say("PART 2. ACHIEVABLE TRADING RESULTS (executable rule, IG buy/sell prices, 20:30 close), Tuesday-Friday")
TG = {"buy": ["P", "R1", "R2", "R3", "R2+R3"], "sell": ["P", "S1", "S2", "S3", "S2+S3"]}
for d, lvs in (("buy", ("S1", "S2")), ("sell", ("R1", "R2"))):
    for lv in lvs:
        for sk in ("swing", "next"):
            for al in (True, False):
                for tg in TG[d]:
                    q = [x for x in tr if x["wd"] != 0 and x["direction"] == d and x["level"] == lv and x["stop_kind"] == sk and x["target"] == tg and x["aligned"] == al]
                    if q:
                        say(f"  {'HYP' if al else 'ctl'} {d:<4} {lv} stop={sk:<5} target={tg:<5} {fmt(stats(q))}  risk med {med([x['risk'] for x in q])}")
say("")
say("The owner's intended version (half at R2/S2, half at R3/S3), aligned days, by year and with Mondays:")
for d, lv in (("buy", "S1"), ("buy", "S2"), ("sell", "R1"), ("sell", "R2")):
    for sk in ("swing", "next"):
        tg = "R2+R3" if d == "buy" else "S2+S3"
        q = [x for x in tr if x["direction"] == d and x["level"] == lv and x["stop_kind"] == sk and x["target"] == tg and x["aligned"]]
        parts = []
        for y in (2024, 2025, 2026):
            qq = [x for x in q if x["year"] == y and x["wd"] != 0]
            s = stats(qq)
            parts.append(f"{y}: n{s['n']} {s['net']:+.1f}")
        m = stats([x for x in q if x["wd"] == 0])
        say(f"  {d:<4} {lv} stop={sk:<5} {' | '.join(parts)} | Mondays n{m['n']} {m['net']:+.1f} PF {m['pf']}")
say("")
say("Combined hypothesis book (all four setups, aligned days, Tuesday-Friday), by stop and target family:")
for sk in ("swing", "next"):
    for fam in ("P", "first", "second", "third", "pair"):
        pick = {"P": ("P", "P"), "first": ("R1", "S1"), "second": ("R2", "S2"), "third": ("R3", "S3"), "pair": ("R2+R3", "S2+S3")}[fam]
        q = [x for x in tr if x["wd"] != 0 and x["aligned"] and x["stop_kind"] == sk and x["target"] == (pick[0] if x["direction"] == "buy" else pick[1])]
        say(f"  stop={sk:<5} target {fam:<6} {fmt(stats(q))}")
        if fam == "pair":
            for y in (2024, 2025, 2026):
                say(f"        {y}: {fmt(stats([x for x in q if x['year'] == y]))}")

# ---------------------------------------------------------------- Q5 entry-zone behaviour
say("=" * 110)
say("Q5. Entry-zone behaviour: owner's version (half R2/S2 + half R3/S3), swing stop, aligned days, Tue-Fri, all four setups")
base = [x for x in tr if x["wd"] != 0 and x["aligned"] and x["stop_kind"] == "swing" and x["target"] in ("R2+R3", "S2+S3")]
say(f"  all {fmt(stats(base))}")
for f, desc in (("overshoot_at_entry", "overshoot beyond the level before confirming (pips)"),
                ("candles_to_confirm", "5-minute candles from touch to the close back inside"),
                ("approach_60", "pips moved towards the level in the hour before the touch"),
                ("touch_uk", "touch time (UK hour)"), ("open_from_P", "open's distance from P in the trade's favour"),
                ("prev_range", "previous day's range"), ("day_range_before", "day's range before the entry"), ("risk", "stop distance")):
    v = sorted(x[f] for x in base)
    a, b = v[len(v) // 3], v[2 * len(v) // 3]
    lo = [x for x in base if x[f] < a]; mid = [x for x in base if a <= x[f] < b]; hi = [x for x in base if x[f] >= b]
    say(f"  {desc}:")
    say(f"     < {a:<6} {fmt(stats(lo))}")
    say(f"     {a}-{b:<6} {fmt(stats(mid))}")
    say(f"     >= {b:<5} {fmt(stats(hi))}")
for flag in ("hourly_close_beyond",):
    say(f"  hourly close beyond the level before confirming: yes {fmt(stats([x for x in base if x[flag]]))}")
    say(f"                                                 no  {fmt(stats([x for x in base if not x[flag]]))}")
open(os.path.join(R, "analyse_output.txt"), "w").write("\n".join(OUT) + "\n")
print("\n".join(OUT))
