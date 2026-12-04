"""Research 6, part B (Q3-Q5): the bot's own trades against the turning points of price.
Turning points: a zigzag on the 5-minute chart (sell) highs and lows, 30 pips (the bot's trend scale,
possible_reversal.min_trend_move_pips). Hindsight, used ONLY to label what happened, never as a rule input.
A swing leg runs from one turning point to the next; a turning point is a genuine reversal by the bot's own scale.
Trades:
  * the 6e50e66 replay, 23 Nov - 2 Dec 2026 (50 trades; production switches) and its audit (every idea, taken or
    refused, with the gate that refused it; refused ideas simulated earlier in refused_simulated.json);
  * the live bot's trades, 9 Nov - 3 Dec 2026 (older code; owner closes left out).
Trend-direction strategies: slow grind, EMA pullback, breakout, Asian range breakout. Reversal-type: Bollinger bounce
(hourly and 5m), level reversal, session sweep, New York open reversal (rule 3's list).
Q3: a trend-direction trade is AFTER EXHAUSTION when the leg in its direction had already made its final extreme
    before the entry (the entry falls in an opposite leg).
Q4: a reversal-type trade is PREMATURE when the leg it fades was still running at the entry (it made a further
    extreme against the trade after the entry); otherwise it is IN THE NEW LEG.
Q5: for each turning point in the windows, whether any existing trade (or refused idea) opened in the new leg's
    direction during that leg, and how much of the leg it took."""
import json, os, bisect
from datetime import datetime, timedelta
from common import stats, fmt, R
import data

MO = "/home/autobot/worktrees/autobot-missed-opps/research/missed_opportunities_20261203"
MO2 = "/home/autobot/research/missed_opportunities_20261203"
P = lambda x: datetime.fromisoformat(str(x).replace("Z", "+00:00"))
c5 = [c for c in data.read("5m") if c["t"] >= P("2026-10-25T00:00:00Z")]
T = [c["t"] for c in c5]

# zigzag 30 pips on highs/lows
piv = []                      # (time, price, kind) kind 'H' or 'L'
direction = None; ext = None; ext_t = None
for c in c5:
    if direction is None:
        ext, ext_t, direction = c["sh"], c["t"], "up"; lo, lo_t = c["sl"], c["t"]
        continue
    if direction == "up":
        if c["sh"] > ext: ext, ext_t = c["sh"], c["t"]
        elif ext - c["sl"] >= 30:
            piv.append((ext_t, ext, "H")); direction = "down"; ext, ext_t = c["sl"], c["t"]
    else:
        if c["sl"] < ext: ext, ext_t = c["sl"], c["t"]
        elif c["sh"] - ext >= 30:
            piv.append((ext_t, ext, "L")); direction = "up"; ext, ext_t = c["sh"], c["t"]
PT = [p[0] for p in piv]


def leg_at(t):
    """The leg running at time t: (start pivot, end pivot or None), its direction."""
    i = bisect.bisect_right(PT, t) - 1
    if i < 0: return None
    a = piv[i]; b = piv[i + 1] if i + 1 < len(piv) else None
    return a, b, ("down" if a[2] == "H" else "up")


TREND = ("slow grind", "EMA pullback", "breakout", "Asian range breakout")
REV = ("Bollinger bounce", "Bollinger bounce 5m", "level reversal", "session sweep", "New York open reversal")


def classify(t, direction, strat):
    lg = leg_at(t)
    if lg is None: return None
    a, b, ld = lg
    tdir = "up" if direction == "buy" else "down"
    if strat in TREND:
        return "WITH THE RUNNING LEG" if ld == tdir else "AFTER EXHAUSTION (the leg had turned)"
    if strat in REV:
        return "IN THE NEW LEG" if ld == tdir else "PREMATURE (the faded leg kept going)"
    return None


OUT = []; say = lambda *a: OUT.append(" ".join(str(x) for x in a))
base = json.load(open(os.path.join(MO, "out.json")))
for b in base:
    b["t"] = P(b["opened"]); b["p"] = float(b["pips"])
live = []
for l in open("/home/autobot/research/remaining_travel_20261204/snap/records/GBPUSD/trades.jsonl"):
    e = json.loads(l)
    if e["event"] == "closed" and e.get("closed_by") != "owner" and e.get("pips") not in (None, "None"):
        e["t"] = P(e["opened_utc"]); e["p"] = float(e["pips"]); e["state"] = e.get("market_state", "")
        live.append(e)
say(f"turning points (30-pip zigzag) 25 Oct - 3 Dec: {len(piv)}")
for name, book in (("6e50e66 replay, 23 Nov - 2 Dec (production switches)", base), ("live bot, 9 Nov - 3 Dec (older code; owner closes left out)", live)):
    say("=" * 100); say(name)
    for fam, strats in (("Q3 trend-direction trades", TREND), ("Q4 reversal-type trades", REV)):
        q = [x for x in book if x["strategy"] in strats]
        say(f"  {fam}: {fmt(stats([x['p'] for x in sorted(q, key=lambda x: x['t'])]))}")
        groups = {}
        for x in q:
            groups.setdefault(classify(x["t"], x["direction"], x["strategy"]), []).append(x)
        for g, xs in sorted(groups.items(), key=lambda kv: str(kv[0])):
            xs.sort(key=lambda x: x["t"])
            say(f"     {str(g):<40} {fmt(stats([x['p'] for x in xs]))}")
            by = {}
            for x in xs: by.setdefault(x["strategy"], []).append(x["p"])
            say("        " + "; ".join(f"{k} {len(v)} {sum(v):+.1f}" for k, v in sorted(by.items())))
            st = {}
            for x in xs: st.setdefault(str(x.get("state", "")).split(",")[0], []).append(x["p"])
            say("        by analyser state at entry: " + "; ".join(f"{k} {len(v)} {sum(v):+.1f}" for k, v in sorted(st.items())))

# refused ideas (6e50e66 audit, simulated in Research 2) by the same classes: did the gates refuse the right ones?
rs = json.load(open(os.path.join(MO2, "refused_simulated.json"))) if os.path.exists(os.path.join(MO2, "refused_simulated.json")) else []
say("=" * 100)
say(f"6e50e66 refused ideas (Research 2 simulation, {len(rs)} rows), by the same classes")
# one row per simulated trade (the same setup is refused on several candles), trading hours only
seen = {}
for r in rs:
    if any("trading hours" in g for g in r["gates"]): continue
    k = (r["strategy"], r["direction"], r["entry"], r["closed"])
    seen.setdefault(k, r)
rs = sorted(seen.values(), key=lambda r: r["time"])
say(f"  unique refused setups inside trading hours: {len(rs)}")
for fam, strats in (("trend-direction", TREND), ("reversal-type", REV)):
    q = [r for r in rs if r["strategy"] in strats]
    g = {}
    for r in q: g.setdefault(classify(P(r["time"]), r["direction"], r["strategy"]), []).append(r)
    for k, xs in sorted(g.items(), key=lambda kv: str(kv[0])):
        say(f"  refused {fam:<15} {str(k):<40} {fmt(stats([x['pips'] for x in xs]))}")
        gc = {}
        for x in xs:
            for gg in x["gates"]:
                gc.setdefault(gg.split("(")[0].strip()[:45], []).append(x["pips"])
        say("        refused by (a setup may have several gates): " + "; ".join(f"{k2} {len(v)} {sum(v):+.1f}" for k2, v in sorted(gc.items(), key=lambda kv: -len(kv[1]))[:7]))
# the two exhaustion gates on their own
for gate in ("counter-trend tiring", "RSI stretch"):
    q = [r for r in rs if any(gate in gg for gg in r["gates"])]
    only = [r for r in q if all(gate in gg or "STP Stage B" in gg for gg in r["gates"])]
    g = {}
    for r in q: g.setdefault(classify(P(r["time"]), r["direction"], r["strategy"]), []).append(r["pips"])
    say(f"  gate '{gate}': {len(q)} setups {sum(r['pips'] for r in q):+.1f}; " + "; ".join(f"{k} {len(v)} {sum(v):+.1f}" for k, v in g.items())
        + f"; refused by it (and STP Stage B) alone: {len(only)} {sum(r['pips'] for r in only):+.1f}")
open(os.path.join(R, "q345_output.txt"), "w").write("\n".join(OUT) + "\n")
json.dump([dict(t=p[0].isoformat(), price=p[1], kind=p[2]) for p in piv], open(os.path.join(R, "pivots.json"), "w"))
print("\n".join(OUT))

# ---- Q5: did existing trades capture the genuine reversals (turning points) in each window?
say("=" * 100)
say("Q5. GENUINE REVERSALS (30-pip turning points) AND THE EXISTING TRADES IN THE NEW LEG")
for name, book, lo, hi in (("6e50e66 replay", base, "2026-11-23", "2026-12-03"), ("live bot", live, "2026-11-09", "2026-12-04")):
    tps = [(k, p) for k, p in enumerate(piv) if lo <= p[0].isoformat()[:10] < hi and k + 1 < len(piv)]
    caught = 0; caught_rev = 0; legp = []; got = []
    for k, (t, px, kind) in tps:
        nd = "buy" if kind == "L" else "sell"; t2, px2, _ = piv[k + 1]
        legp.append(abs(px2 - px))
        inleg = [x for x in book if t <= x["t"] < t2 and x["direction"] == nd]
        if inleg: caught += 1; got += [x["p"] for x in inleg]
        if any(x["strategy"] in REV for x in inleg): caught_rev += 1
    legp.sort()
    say(f"  {name} {lo} to {hi}: {len(tps)} turning points (median new leg {legp[len(legp)//2]:.1f} pips); "
        f"a trade in the new leg's direction during the leg: {caught} ({caught_rev} by a reversal-type strategy); "
        f"those trades {len(got)}, {sum(got):+.1f} pips")
open(os.path.join(R, "q345_output.txt"), "w").write("\n".join(OUT) + "\n")
print("\n".join(OUT[-3:]))
