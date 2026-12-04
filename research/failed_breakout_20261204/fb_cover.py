"""Research 7, part C: Q5 (do existing strategies already capture failed breakouts?), Q6 (additional trades) and Q7 (do
failed breakouts drive the breakout strategies' losses?). Reads events.json, trades.json and the historical ideas of
the 6e50e66 strategies (ideas.jsonl, ideas_snap.jsonl: the strategies' own checks applied - switch, analyser state,
direction rule; NOT the admission gates after them: STP Stage B, C2 alignment, entry filters, safety rules).
Also the live bot's trades (9 Nov - 3 Dec, owner closes left out) and the 6e50e66 replay (23 Nov - 2 Dec).
CAPTURED: an idea of a reversal-type strategy (session sweep, level reversal, Bollinger bounce, Bollinger bounce 5m,
New York open reversal, range trade) in the reclaim trade's direction between the breakout and one hour after the
reclaim (allowed by its own checks; blocked ideas counted apart).
Q7 breakout trades (breakout, Asian range breakout ideas allowed by their checks; first idea per breakout candle /
per day and direction), simulated with their production exits: breakout stop 6, take profit 50, held to Friday
20:30; Asian range breakout stop 12, trail from 12 behind 3 candles, 20:30 close; both with the emerging-trend ladder
(10 up -> stop +5, 15 up -> +10) when opened in an emerging trend. Not simulated: the level-rejection exits.
A breakout FAILED when a 5-minute close went back through the broken edge by 3 pips (the zone) before price got 20
pips beyond it (24 h): the breakout's own range edge (base high / low; the Asian high / low).
Writes fb_cover_output.txt."""
import json, os, sys, re, bisect
from datetime import datetime, timedelta
sys.path.insert(0, "/home/autobot/research/trend_exhaustion_20261204")
from common import load, ukh, stats, fmt
R = os.path.dirname(os.path.abspath(__file__))
P = lambda x: datetime.fromisoformat(str(x).replace("Z", "+00:00"))
c5, T, e100, rsi, H, HT = load(); N = len(c5)
EV = json.load(open(os.path.join(R, "events.json")))["events"]
TR = json.load(open(os.path.join(R, "trades.json")))["rows"]
OUT = []; say = lambda *a: OUT.append(" ".join(str(x) for x in a))
ideas = []
for f, keep in (("ideas.jsonl", lambda w: w < "2026-11-15"), ("ideas_snap.jsonl", lambda w: w >= "2026-11-15")):
    if not os.path.exists(os.path.join(R, f)): continue
    for l in open(os.path.join(R, f)):
        x = json.loads(l)
        if keep(x["week"]): x["t"] = P(x["time"]); ideas.append(x)
ideas.sort(key=lambda x: x["t"])
REV = ("session sweep", "level reversal", "Bollinger bounce", "Bollinger bounce 5m", "New York open reversal", "range trade")
STRUCT = ("TURN", "PDHL", "ASIA", "LON")
say(f"ideas: {len(ideas)} ({ideas[0]['t']:%d %b %Y} - {ideas[-1]['t']:%d %b %Y})")
IT = [x["t"] for x in ideas]


def ideas_in(a, b, direction):
    i, j = bisect.bisect_left(IT, a), bisect.bisect_right(IT, b)
    return [x for x in ideas[i:j] if x["direction"] == direction and x["strategy"] in REV]


last_idea = IT[-1]
for r in TR:
    a, b = P(r["t_break"]), P(r["t_reclaim"]) + timedelta(minutes=65)
    got = ideas_in(a, b, r["side"].lower())
    r["cap_allowed"] = sorted({x["strategy"] for x in got if x["allowed"]})
    r["cap_any"] = sorted({x["strategy"] for x in got})
    # the replay store has no candles 28 Feb - 22 Mar 2026 (no ideas those weeks): leave those trades out
    r["in_ideas_window"] = b <= last_idea and not ("2026-02-27" < r["t_break"][:10] < "2026-03-23")


def rep(title, rs):
    rs = sorted(rs, key=lambda r: r["t"])
    say(f"  {title:<52} {fmt(stats([r['p'] for r in rs]))}")
    if len(rs) >= 20:
        say("        " + " | ".join(f"{y}: n{s['n']} {s['net']:+.1f}" for y in (2024, 2025, 2026) for s in [stats([r['p'] for r in rs if r['year'] == y])])
            + " || " + " | ".join(f"{d}: n{s['n']} {s['net']:+.1f} PF {s['pf']}" for d in ("BUY", "SELL") for s in [stats([r['p'] for r in rs if r['side'] == d])]))


say("=" * 118)
say("Q5/Q6. RECLAIM TRADES: ALREADY CAPTURED BY AN EXISTING REVERSAL STRATEGY, OR ADDITIONAL")
for grp, fams in (("structural", STRUCT), ("PDHL only", ("PDHL",)), ("SHAM control", ("SHAM",))):
    for en, sk, ek in (("E1", "SS", "TP20"), ("E1", "SS", "TRAIL"), ("E1", "LR", "TRAIL"), ("E2", "LR", "TRAIL")):
        q = [r for r in TR if r["fam"] in fams and r["entry"] == en and r["stop_kind"] == sk and r["exit_kind"] == ek and r["in_ideas_window"]]
        cap = [r for r in q if r["cap_allowed"]]; blk = [r for r in q if not r["cap_allowed"] and r["cap_any"]]; add = [r for r in q if not r["cap_any"]]
        say(f" {grp} {en} {sk} {ek}: {len(q)} trades; captured by an allowed idea {len(cap)} ({100 * len(cap) / max(1, len(q)):.0f}%), only blocked ideas {len(blk)}, none {len(add)}")
        rep("captured (allowed idea)", cap); rep("only blocked ideas", blk); rep("ADDITIONAL (no existing idea)", add)
    say("")
q = [r for r in TR if r["fam"] in STRUCT and r["entry"] == "E1" and r["stop_kind"] == "SS" and r["exit_kind"] == "TP20" and r["in_ideas_window"]]
cnt = {}
for r in q:
    for s in r["cap_allowed"]: cnt[s] = cnt.get(s, 0) + 1
say("  structural reclaim trades captured, by strategy (a trade may have several): " + "; ".join(f"{k} {v}" for k, v in sorted(cnt.items(), key=lambda kv: -kv[1])))

# existing reversal ideas: what share are failed-breakout trades?
say("")
say("  the other way round: existing reversal-type ideas (allowed, one per strategy and direction per hour) at a failed")
say("  structural breakout (between the breakout and an hour after the reclaim, the reclaim direction)")
fbw = [(P(e["t"]), P(e["t_res"]) + timedelta(minutes=65), "sell" if e["dir"] == "up" else "buy") for e in EV if e["fam"] in STRUCT and e["res"] == "FAILED"]
anyb = [(P(e["t"]), P(e["t_res"]) + timedelta(minutes=65) if e["t_res"] else P(e["t"]) + timedelta(hours=24), "sell" if e["dir"] == "up" else "buy") for e in EV if e["fam"] in STRUCT]
fbw.sort(); FT = [w[0] for w in fbw]
for s in REV:
    xs = [x for x in ideas if x["strategy"] == s and x["allowed"]]
    ded = []; last = {}
    for x in xs:
        k = x["direction"]
        if k in last and x["t"] - last[k] < timedelta(hours=1): continue
        last[k] = x["t"]; ded.append(x)
    hit = 0
    for x in ded:
        j = bisect.bisect_right(FT, x["t"])
        hit += any(a <= x["t"] <= b and d == x["direction"] for a, b, d in fbw[max(0, j - 30):j])
    say(f"     {s:<24} {len(ded):>5} ideas; at a failed structural breakout {hit} ({100 * hit / max(1, len(ded)):.0f}%)")

# ---------------------------------------------------------------- Q7
say("=" * 118)
say("Q7. BREAKOUT STRATEGIES: DO FAILED BREAKOUTS DRIVE THEIR LOSSES? (historical ideas allowed by their own checks)")


def fail_of(i0, sg, edge, t_end_h=24):
    tend = c5[i0]["t"] + timedelta(hours=t_end_h)
    for j in range(i0, N):
        c = c5[j]
        if c["t"] >= tend: return "UNRESOLVED", None
        if ((c["sh"] - edge) if sg == 1 else (edge - c["sl"])) >= 20: return "SUSTAINED", j
        if (c["sc"] - edge) * sg < -3: return "FAILED", j
    return "UNRESOLVED", None


def sim_bo(ie, sg, sl, tp, trail, eod_daily, ladder):
    e = c5[ie]; entry = e["bo"] if sg == 1 else e["so"]
    stop = entry - sg * sl; tpx = entry + sg * tp if tp else None; best = 0.0
    for i in range(ie, N):
        c = c5[i]
        lo = c["sl"] if sg == 1 else c["bh"]; hi = c["sh"] if sg == 1 else c["bl"]
        if (lo - stop) * sg <= 0: return round((stop - entry) * sg, 1), c["t"]
        if tpx is not None and (hi - tpx) * sg >= 0: return round(tp, 1), c["t"]
        fri = c["t"].astimezone().weekday() == 4
        if ukh(c["t"]) >= 20.5 and (eod_daily or fri) or (i > ie and c["t"] - c5[i - 1]["t"] > timedelta(hours=6) and eod_daily):
            px = c["so"] if sg == 1 else c["bo"]; return round((px - entry) * sg, 1), c["t"]
        best = max(best, (hi - entry) * sg)
        if ladder:
            for f_, s_ in ((15, 10), (10, 5)):
                if best >= f_:
                    lvl = entry + sg * s_
                    if (lvl - stop) * sg > 0: stop = lvl
                    break
        if trail and best >= 12 and i - 2 >= ie:
            last = c5[i - 2:i + 1]
            lvl = (min(x["sl"] for x in last) - 0.1) if sg == 1 else (max(x["bh"] for x in last) + 0.1)
            if (lvl - stop) * sg > 0: stop = lvl
    return None, None


bo = []; seen = set()
for x in ideas:
    if x["strategy"] not in ("breakout", "Asian range breakout") or not x["allowed"]: continue
    key = (x["strategy"], x["direction"], x["ctx"].get("breakout_candle") or x["ctx"].get("once_a_day"))
    if key in seen: continue
    seen.add(key)
    sg = 1 if x["direction"] == "buy" else -1
    ie = bisect.bisect_left(T, x["t"])
    if ie >= N: continue
    if x["strategy"] == "breakout":
        edge = float(x["ctx"]["base_high"] if sg == 1 else x["ctx"]["base_low"])
        p, te = sim_bo(ie, sg, 6, 50, False, False, x["state"] == "emerging trend")
    else:
        m = re.search(r"high ([\d.]+), low ([\d.]+)", x["step"])
        if not m: continue
        edge = float(m.group(1) if sg == 1 else m.group(2))
        p, te = sim_bo(ie, sg, 12, None, True, True, x["state"] == "emerging trend")
    if p is None: continue
    res, jf = fail_of(ie, sg, edge)
    # counterfactual: close at the next open after the reclaim candle if the trade was still open then
    alt = p
    if res == "FAILED" and jf + 1 < N and c5[jf]["t"] < te:
        px = c5[jf + 1]["so"] if sg == 1 else c5[jf + 1]["bo"]; alt = round((px - (c5[ie]["bo"] if sg == 1 else c5[ie]["so"])) * sg, 1)
    bo.append(dict(strategy=x["strategy"], side=x["direction"].upper(), year=x["t"].year, t=te.isoformat(), p=p, res=res, alt=alt))
for s in ("breakout", "Asian range breakout"):
    q = sorted([b for b in bo if b["strategy"] == s], key=lambda b: b["t"])
    say(f"  {s}: {fmt(stats([b['p'] for b in q]))}")
    say("        " + " | ".join(f"{y}: n{st['n']} {st['net']:+.1f}" for y in (2024, 2025, 2026) for st in [stats([b['p'] for b in q if b['year'] == y])])
        + " || " + " | ".join(f"{d}: {fmt(stats([b['p'] for b in q if b['side'] == d]))}" for d in ("BUY", "SELL")))
    for res in ("SUSTAINED", "FAILED", "UNRESOLVED"):
        qq = [b for b in q if b["res"] == res]
        say(f"     breakout {res:<10} {fmt(stats([b['p'] for b in qq]))}")
    lose = [b for b in q if b["p"] < 0]
    say(f"     losing pips from failed breakouts: {sum(b['p'] for b in lose if b['res'] == 'FAILED'):+.1f} of {sum(b['p'] for b in lose):+.1f} "
        f"({100 * sum(b['p'] for b in lose if b['res'] == 'FAILED') / min(-0.1, sum(b['p'] for b in lose)):.0f}%); losing trades {sum(b['res'] == 'FAILED' for b in lose)}/{len(lose)}")
    say(f"     exit at the reclaim (counterfactual, known then): {fmt(stats([b['alt'] for b in q]))}")

# ---------------------------------------------------------------- live and replay trades
say("=" * 118)
say("LIVE (9 Nov - 3 Dec, older code) AND 6e50e66 REPLAY TRADES at failed structural breakouts")
MO = "/home/autobot/worktrees/autobot-missed-opps/research/missed_opportunities_20261203"
live = []
for l in open("/home/autobot/research/remaining_travel_20261204/snap/records/GBPUSD/trades.jsonl"):
    e = json.loads(l)
    if e["event"] == "closed" and e.get("closed_by") != "owner" and e.get("pips") not in (None, "None"):
        live.append(dict(t=P(e["opened_utc"]), direction=e["direction"], p=float(e["pips"]), strategy=e["strategy"]))
rep_ = [dict(t=P(b["opened"]), direction=b["direction"], p=float(b["pips"]), strategy=b["strategy"]) for b in json.load(open(os.path.join(MO, "out.json")))]
for name, book in (("live", live), ("replay", rep_)):
    for fam_lab, strats in (("reversal-type", REV), ("breakout-type", ("breakout", "Asian range breakout"))):
        q = [x for x in book if x["strategy"] in strats]
        at, notat = [], []
        for x in q:
            if fam_lab == "reversal-type":
                hit = any(a <= x["t"] <= b and d == x["direction"] for a, b, d in fbw)
            else:   # a breakout trade INTO a structural breakout that then failed
                hit = any(P(e["t"]) - timedelta(minutes=30) <= x["t"] <= P(e["t_res"]) and ("buy" if e["dir"] == "up" else "sell") == x["direction"]
                          for e in EV if e["fam"] in STRUCT and e["res"] == "FAILED")
            (at if hit else notat).append(x["p"])
        say(f"  {name:<6} {fam_lab:<14} at a failed structural breakout: {fmt(stats(at))} | other: {fmt(stats(notat))}")
open(os.path.join(R, "fb_cover_output.txt"), "w").write("\n".join(OUT) + "\n")
print("\n".join(OUT))
