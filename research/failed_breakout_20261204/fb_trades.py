"""Research 7, part B: the reclaim of a broken level as a reversal entry (Q3), excursions after the failure (Q4).
Every FAILED breakout (events.json): the reclaim candle is the first 5-minute close back through the whole zone.
Entries (only information known by then), trade AGAINST the failed breakout:
  E1 RECLAIM  the next candle's open after the reclaim candle;
  E2 CONFIRM  the session sweep's confirmation: within 3 candles (session_sweep.confirmation_within_candles) a close
              beyond the reclaim candle's far end (below its low for a sell), cancelled if price first goes beyond its
              other end; the next candle's open.
Stops (the existing strategies' own rules, beyond the furthest point the failed breakout reached up to the entry):
  SS  1 pip beyond it, at least 12 pips from the entry (session sweep);  LR  6 pips beyond it (level reversal).
Exits: TP20 (the level reversal's 20-pip target); TRAIL (the session sweep's: once 12 pips up, after each finished
candle the stop goes 0.1 pip beyond the last 3 finished candles); EOD (the stop or 20:30 only).
Execution as Research 6: entries 06:00-20:25 UK on the IG buy/sell price, exits on the closing side, 20:30 UK close,
a candle that reaches both the stop and the target counts as the stop. One trade per failed breakout.
Q4 excursions from the E1 entry on the closing side: to 20:30 UK and to 4 hours; and whether price went beyond the
failed breakout's furthest point again (a failed failure).
Writes trades.json and fb_trades_output.txt."""
import json, os, sys
from datetime import timedelta
sys.path.insert(0, "/home/autobot/research/trend_exhaustion_20261204")
from common import load, ukh, stats, fmt

R = os.path.dirname(os.path.abspath(__file__))
c5, T, e100, rsi, H, HT = load()
N = len(c5)
EV = json.load(open(os.path.join(R, "events.json")))["events"]
OUT = []; say = lambda *a: OUT.append(" ".join(str(x) for x in a))


def sim(ie, sg, stop, ek):
    """sg = +1 buy, -1 sell"""
    if ie >= N: return None
    e = c5[ie]
    if ukh(e["t"]) < 6 or ukh(e["t"]) >= 20 + 25 / 60: return None
    entry = e["bo"] if sg == 1 else e["so"]
    risk = (entry - stop) * sg
    if risk <= 0: return None
    tp = entry + sg * 20 if ek == "TP20" else None
    best = 0.0
    for i in range(ie, N):
        c = c5[i]
        lo = c["sl"] if sg == 1 else c["bh"]; hi = c["sh"] if sg == 1 else c["bl"]
        if (lo - stop) * sg <= 0: return dict(p=round((stop - entry) * sg, 1), risk=round(risk, 1), exit="stop", t=c["t"].isoformat())
        if tp is not None and (hi - tp) * sg >= 0: return dict(p=20.0, risk=round(risk, 1), exit="tp", t=c["t"].isoformat())
        if ukh(c["t"]) >= 20.5 or (i > ie and c["t"] - c5[i - 1]["t"] > timedelta(hours=6)):
            px = c["so"] if sg == 1 else c["bo"]
            return dict(p=round((px - entry) * sg, 1), risk=round(risk, 1), exit="20:30", t=c["t"].isoformat())
        if ek == "TRAIL":
            best = max(best, (hi - entry) * sg)
            if best >= 12 and i - 2 >= ie:
                last = c5[i - 2:i + 1]
                lvl = (min(x["sl"] for x in last) - 0.1) if sg == 1 else (max(x["bh"] for x in last) + 0.1)
                if (lvl - stop) * sg > 0: stop = lvl
    return None


rows, exc = [], []
for ev in EV:
    if ev["res"] != "FAILED": continue
    r = ev["j_res"]; sg = -1 if ev["dir"] == "up" else 1          # trade against the failed breakout
    base = dict(fam=ev["fam"], merged=len(ev["merged"]), year=ev["year"], brk=ev["dir"], side="SELL" if sg == -1 else "BUY",
                t_break=ev["t"], t_reclaim=c5[r]["t"].isoformat(), mins=ev["mins_to_res"], ext=ev["ext"], L=ev["L"])
    # E2 confirmation
    rc = c5[r]; ie2 = None
    for k in range(r + 1, min(r + 4, N)):
        ck = c5[k]
        if (ck["sh"] > rc["sh"]) if sg == -1 else (ck["sl"] < rc["sl"]): break
        if (ck["sc"] < rc["sl"]) if sg == -1 else (ck["sc"] > rc["sh"]): ie2 = k + 1; break
    for ename, ie in (("E1", r + 1), ("E2", ie2)):
        if ie is None or ie >= N: continue
        seg = c5[ev["i"]:ie]
        fur = max(c["sh"] for c in seg) if sg == -1 else min(c["sl"] for c in seg)
        entry_chart = c5[ie]["so"]
        for sk, stop in (("SS", None), ("LR", fur - sg * 6)):
            if sk == "SS":
                s1 = fur - sg * 1
                ent = c5[ie]["bo"] if sg == 1 else c5[ie]["so"]
                stop = s1 if abs(ent - s1) >= 12 else ent - sg * 12
            for ek in ("TP20", "TRAIL", "EOD"):
                x = sim(ie, sg, stop, ek)
                if x: rows.append(dict(base, entry=ename, stop_kind=sk, exit_kind=ek, **x))
        if ename == "E1" and 6 <= ukh(c5[ie]["t"]) < 20 + 25 / 60:
            ent = c5[ie]["bo"] if sg == 1 else c5[ie]["so"]
            mae = mfe = mae4 = mfe4 = 0.0; rebreak = False
            for i in range(ie, N):
                c = c5[i]
                if ukh(c["t"]) >= 20.5 or c["t"].date() != c5[ie]["t"].date(): break
                adv = (ent - c["sl"]) if sg == 1 else (c["bh"] - ent)
                fav = (c["sh"] - ent) if sg == 1 else (ent - c["bl"])
                mae, mfe = max(mae, adv), max(mfe, fav)
                if c["t"] - c5[ie]["t"] < timedelta(hours=4): mae4, mfe4 = max(mae4, adv), max(mfe4, fav)
                if (c["sh"] > fur) if sg == -1 else (c["sl"] < fur): rebreak = True
            exc.append(dict(base, mae=round(mae, 1), mfe=round(mfe, 1), mae4=round(mae4, 1), mfe4=round(mfe4, 1), rebreak=rebreak,
                            to_furthest=round((fur - ent) * -sg, 1)))
json.dump(dict(rows=rows, exc=exc), open(os.path.join(R, "trades.json"), "w"))


def q(v, p): v = sorted(v); return v[min(len(v) - 1, int(p * len(v)))] if v else "-"


def rep(title, rs):
    rs = sorted(rs, key=lambda r: r["t"])
    if not rs: say(f"  {title:<44} n=0"); return
    rk = sorted(r["risk"] for r in rs)
    say(f"  {title:<44} {fmt(stats([r['p'] for r in rs]))} med risk {rk[len(rk) // 2]}")
    say("        " + " | ".join(f"{y}: n{s['n']} {s['net']:+.1f} PF {s['pf']}" for y in (2024, 2025, 2026) for s in [stats([r['p'] for r in rs if r['year'] == y])]))
    say("        " + " | ".join(f"{d}: {fmt(stats([r['p'] for r in rs if r['side'] == d]))}" for d in ("BUY", "SELL")))


say("=" * 118)
say("Q3. RECLAIM ENTRIES AGAINST FAILED BREAKOUTS, 2024 - 3 Dec 2026 (structural levels; R2S2/RN00 apart)")
STRUCT = ("TURN", "PDHL", "ASIA", "LON")
for grp, fams in (("structural (TURN, PDHL, ASIA, LON)", STRUCT), ("reference (R2S2, RN00)", ("R2S2", "RN00")), ("CONTROL: SHAM prices (structural levels shifted 15-35 pips)", ("SHAM",))):
    say(f" {grp}")
    for en in ("E1", "E2"):
        for sk in ("SS", "LR"):
            for ek in ("TP20", "TRAIL", "EOD"):
                rep(f"{en} stop {sk} exit {ek}", [r for r in rows if r["fam"] in fams and r["entry"] == en and r["stop_kind"] == sk and r["exit_kind"] == ek])
say("")
say(" by level family, E1 stop SS exit TRAIL / TP20:")
for fam in STRUCT + ("R2S2", "RN00", "SHAM"):
    for ek in ("TRAIL", "TP20"):
        rs = sorted([r for r in rows if r["fam"] == fam and r["entry"] == "E1" and r["stop_kind"] == "SS" and r["exit_kind"] == ek], key=lambda r: r["t"])
        say(f"  {fam:<5} {ek:<5} {fmt(stats([r['p'] for r in rs]))}")
say("")
say("Q4. EXCURSIONS FROM THE E1 RECLAIM ENTRY (closing side, pips), structural levels")
xs = [x for x in exc if x["fam"] in STRUCT]
for lab, f in (("CONTROL sham, all", None), ("all", lambda x: True), ("BUYs (failed breakdowns)", lambda x: x["side"] == "BUY"), ("SELLs (failed breakouts up)", lambda x: x["side"] == "SELL")):
    v = [x for x in exc if x["fam"] == "SHAM"] if f is None else [x for x in xs if f(x)]
    say(f"  {lab:<30} n={len(v)}  to the furthest point at entry: median {q([x['to_furthest'] for x in v], .5)} (IQR {q([x['to_furthest'] for x in v], .25)}-{q([x['to_furthest'] for x in v], .75)})")
    say(f"      to 20:30: adverse median {q([x['mae'] for x in v], .5)} (IQR {q([x['mae'] for x in v], .25)}-{q([x['mae'] for x in v], .75)}), "
        f"favourable median {q([x['mfe'] for x in v], .5)} (IQR {q([x['mfe'] for x in v], .25)}-{q([x['mfe'] for x in v], .75)}); "
        f"price beyond the furthest point again {sum(x['rebreak'] for x in v)} ({100 * sum(x['rebreak'] for x in v) / max(1, len(v)):.0f}%)")
    say(f"      first 4 hours: adverse median {q([x['mae4'] for x in v], .5)}, favourable median {q([x['mfe4'] for x in v], .5)}; "
        f"favourable >= 20 {100 * sum(x['mfe'] >= 20 for x in v) / max(1, len(v)):.0f}%, >= 30 {100 * sum(x['mfe'] >= 30 for x in v) / max(1, len(v)):.0f}%; "
        f"favourable 20 before adverse 12? see trades")
open(os.path.join(R, "fb_trades_output.txt"), "w").write("\n".join(OUT) + "\n")
print("\n".join(OUT))
