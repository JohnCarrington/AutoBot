"""Robustness checks on the only positive rows.
C1  CONTROL TRADES: the same fade (enter against the move at the decision, stop 3 pips beyond the extreme of the last
    nine bars, TP20 or EOD, Research 6 execution) on every ordinary bar of the same timeframe (no count), the same
    direction test as base A. Bootstrap: draw as many control trades as there were signal trades, matched on direction
    and pullback band, 10,000 times; the share of draws whose net reaches the signals' net is the chance level.
C2  CLUSTERING: how many distinct 4h countdowns stand behind Part 3's 4h countdown-13 lines.
C3  ADVANCE WARNING vs random bars: how far price ran beyond the first warning (random bars, same counts).
Writes td_checks_output.txt."""
import json, os, bisect, random
from datetime import datetime, timedelta
from td_core import TFS, bars, decision_index, load, stats, fmt, ZONE, SCALE
import td_trades_sim as TS

R = os.path.dirname(os.path.abspath(__file__))
P = lambda x: datetime.fromisoformat(str(x).replace("Z", "+00:00"))
c5, T = TS.c5, TS.T
EV = json.load(open(os.path.join(R, "td_events.json")))
OUT = []; say = lambda *a: OUT.append(" ".join(str(x) for x in a))
BANDS = ((0, 5), (5, 10), (10, 15), (15, 20), (20, 30), (30, 999))
band = lambda pb: next(k for k, (a, b) in enumerate(BANDS) if a <= pb < b) if pb >= 0 else 0

say("C1. CONTROL TRADES on ordinary bars, matched on direction and pullback band (bootstrap 10,000 draws)")
for tf, kind, perf in (("4h", "cd13", None), ("4h", "setup9", True), ("4h", "setup9", None), ("1h", "cd13", None), ("1h", "setup9", None)):
    B = bars(c5, TFS[tf])
    sigbars = {(e["known"], e["D"]) for e in EV[tf]}
    ctrl = {}
    for i in range(9, len(B)):
        d = B[i]["c"] - B[i - 4]["c"]
        if not d: continue
        D = "up" if d > 0 else "down"
        if (B[i]["known"].isoformat(), D) in sigbars: continue
        i0 = decision_index(T, B[i]["known"])
        if i0 is None: continue
        X = max(b["h"] for b in B[i - 8:i + 1]) if D == "up" else min(b["l"] for b in B[i - 8:i + 1])
        pb = (X - c5[i0 - 1]["sc"]) * (1 if D == "up" else -1)
        dn = "down" if D == "up" else "up"
        for ek in ("TP20", "EOD"):
            r = TS.sim(i0, dn, X - ZONE if dn == "up" else X + ZONE, ek)
            if r: ctrl.setdefault((ek, D, band(pb)), []).append(r["p"])
    for ek in ("TP20", "EOD"):
        sig = []
        for e in EV[tf]:
            if e["kind"] != kind or (perf and not e["perfected"]): continue
            dn = "down" if e["D"] == "up" else "up"
            r = TS.sim(e["i0"], dn, e["X"] - ZONE if dn == "up" else e["X"] + ZONE, ek)
            if r: sig.append((e["D"], band(e["pullback"]), r["p"], r["t"]))
        net = sum(s[2] for s in sig)
        allc = [p for (k, D, b), v in ctrl.items() if k == ek for p in v]
        rnd = random.Random(1); hits = 0; nets = []
        for _ in range(10000):
            tot = 0.0
            for D, b, _, _ in sig:
                pool = ctrl.get((ek, D, b)) or ctrl.get((ek, D, max(0, b - 1)))
                tot += rnd.choice(pool)
            nets.append(tot); hits += tot >= net
        nets.sort()
        say(f"  {tf} {kind}{' perfected' if perf else ''} {ek}: signals n={len(sig)} net {net:+.1f} ({net / len(sig):+.2f}/trade) | "
            f"all control trades n={len(allc)} {sum(allc) / len(allc):+.2f}/trade | matched draws: median {nets[5000]:+.1f}, "
            f"95th pct {nets[9500]:+.1f}; share >= signals {100 * hits / 10000:.1f}%")

say("")
say("C2. DISTINCT 4h COUNTDOWNS behind Part 3's 4h countdown-13 lines")
R6 = "/home/autobot/research/trend_exhaustion_20261204"
r6 = json.load(open(os.path.join(R6, "episodes.json")))
E6 = [e for e in r6["episodes"] if e["reached_trend"]]; B6 = r6["base"]
ev = sorted([e for e in EV["4h"] if e["kind"] == "cd13"], key=lambda e: e["known"])
for label, pool, tkey, win in (("end calls, count in episode", E6, "call", None), ("end calls, last 4 bars", E6, "call", 4 * 240),
                               ("base points, last 4 bars", B6, "t", 4 * 240)):
    used = set(); n = 0; rev = dec = 0
    for x in pool:
        t = P(x[tkey]); a = P(x["start"]) if win is None else t - timedelta(minutes=win)
        hit = [e for e in ev if e["D"] == x["D"] and a < P(e["known"]) <= t]
        if hit:
            n += 1; used.update(e["known"] for e in hit)
            if x["result"] != "NEITHER": dec += 1; rev += x["result"] == "REVERSAL"
    say(f"  {label:<30} {n} points from {len(used)} distinct countdowns (of {len(ev)}); reversal share {rev}/{dec}")

say("")
say("C3. ADVANCE WARNING: pips price ran beyond the first warning before the extreme, TD counts vs random bars")
piv = []; direction = None
for c in c5:
    if direction is None: ext, ext_t, direction = c["sh"], c["t"], "up"; continue
    if direction == "up":
        if c["sh"] > ext: ext, ext_t = c["sh"], c["t"]
        elif ext - c["sl"] >= SCALE: piv.append((ext_t, ext, "H", c["t"])); direction = "down"; ext, ext_t = c["sl"], c["t"]
    else:
        if c["sl"] < ext: ext, ext_t = c["sl"], c["t"]
        elif c["sh"] - ext >= SCALE: piv.append((ext_t, ext, "L", c["t"])); direction = "up"; ext, ext_t = c["sh"], c["t"]


def ran_on(sig_times):
    """sig_times: {D: sorted [(known_iso, i0)]}"""
    out = []
    for k in range(1, len(piv)):
        t, px, kp, tconf = piv[k]; D = "up" if kp == "H" else "down"
        lst = sig_times[D]; ks = [x[0] for x in lst]
        a = bisect.bisect_left(ks, piv[k - 1][0].isoformat()); b = bisect.bisect_left(ks, tconf.isoformat())
        if b > a and lst[a][0] <= t.isoformat():
            out.append((px - c5[lst[a][1] - 1]["sc"]) * (1 if D == "up" else -1))
    out.sort(); return out
for tf in TFS:
    B = bars(c5, TFS[tf])
    cand = {"up": [], "down": []}
    for i in range(9, len(B)):
        d = B[i]["c"] - B[i - 4]["c"]; i0 = decision_index(T, B[i]["known"])
        if d and i0 is not None: cand["up" if d > 0 else "down"].append((B[i]["known"].isoformat(), i0))
    for kind in ("setup9", "cd13"):
        st = {D: sorted((e["known"], e["i0"]) for e in EV[tf] if e["kind"] == kind and e["D"] == D) for D in ("up", "down")}
        s = ran_on(st)
        rr = []
        for seed in range(5):
            rnd = random.Random(seed)
            rr += ran_on({D: sorted(rnd.sample(cand[D], len(st[D]))) for D in cand})
        rr.sort()
        say(f"  {tf:<3} {kind:<7} TD: median {s[len(s) // 2]:.1f} pips (n {len(s)}) | random bars: median {rr[len(rr) // 2]:.1f} pips")
open(os.path.join(R, "td_checks_output.txt"), "w").write("\n".join(OUT) + "\n")
print("\n".join(OUT))
