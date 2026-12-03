"""Part A: the 3 Dec pattern in the live records 9 Nov - 3 Dec 2026 (bot exits only; owner closes excluded)."""
import json, sys
from datetime import timedelta
from common import *

c5 = live_5m(); T = list(c5)
piv = pivot_table(daily_from_5m(c5))
trades = [t for t in bot_trades()]
bot = [t for t in trades if not t["owner"]]
H4 = timedelta(hours=4)

def window(a, b):
    return [(t, c5[t]) for t in T if a <= t < b]

def levels_at(t):
    L = dict(piv.get(t.date(), {}))
    return L

def near_level(price, t, within=5.0):
    best = None
    for k, v in levels_at(t).items():
        if abs(price - v) <= within and (best is None or abs(price - v) < abs(price - best[1])): best = (k, v)
    r = round(price / 50) * 50
    if abs(price - r) <= within and (best is None or abs(price - r) < abs(price - best[1])): best = ("round", r)
    return best

def exit_kind(t):
    r = (t.get("close_reason") or "")
    if r.startswith("a confirmed rejection at a level"): return "level close"
    if "trailed to" in r:
        bys = [m.get("by") for m in t.get("stop_moves") or []]
        return "ladder stop" if bys and bys[-1] == "emerging ladder" else "trail stop"
    if "profit lock" in r: return "profit lock"
    if "take profit" in r: return "take profit"
    if r.startswith("the stop at IG"): return "stop" if not t.get("stop_moves") else "moved stop"
    if "20:30" in r or "big news" in r: return "time close"
    return "other"

def first_passage(d, best_px, close_px, post, cont=5.0, rev=15.0):
    for t, (o, h, l, c) in post:
        up = h if d > 0 else l; dn = l if d > 0 else h
        hit_rev = d * (dn - close_px) <= -rev
        hit_cont = d * (up - best_px) >= cont
        if hit_cont and hit_rev: return "both same candle", t
        if hit_cont: return "continued", t
        if hit_rev: return "reversed", t
    return "neither", None

def stp_auth(t):
    return any("STP authorised" in s for s in t.get("steps", []))

out = []
for a in bot:
    d = 1 if a["direction"] == "buy" else -1
    best_px = a["entry_price"] + d * (a["best_pips"] or 0)
    post = window(a["t_close"], a["t_close"] + H4)
    if not post: continue
    fav = max(d * (x[1] if d > 0 else x[2]) for _, x in post) * d
    beyond_best = d * (fav - best_px); beyond_exit = d * (fav - a["close_price"])
    lv = near_level(best_px, a["t_close"])
    # opposite entries opened while a was open or within 60 min after it closed
    opp = [b for b in trades if b["direction"] != a["direction"] and a["t_open"] < b["t_open"] <= a["t_close"] + timedelta(minutes=60)]
    same_after = [b for b in trades if b["direction"] == a["direction"] and a["t_close"] < b["t_open"] <= a["t_close"] + H4]
    fp, fpt = first_passage(d, best_px, a["close_price"], post)
    out.append(dict(fp=fp, fp_t=str(fpt)[11:16] if fpt else "", ref=a["reference"], strat=a["strategy"], dir=a["direction"], open=str(a["t_open"])[:16], close=str(a["t_close"])[:16],
                    pips=a["pips"], best=a["best_pips"], retrace=round((a["best_pips"] or 0) - a["pips"], 1), kind=exit_kind(a),
                    level=lv and f"{lv[0]} {lv[1]:.1f}", beyond_best_4h=round(beyond_best, 1), beyond_exit_4h=round(beyond_exit, 1),
                    opp=[dict(ref=b["reference"], strat=b["strategy"], open=str(b["t_open"])[:16], pips=b["pips"], owner=b["owner"], stp=stp_auth(b),
                              while_open=b["t_open"] <= a["t_close"]) for b in opp],
                    same_after=[dict(strat=b["strategy"], open=str(b["t_open"])[:16], pips=b["pips"], owner=b["owner"]) for b in same_after]))
json.dump(out, open("live_pattern.json", "w"), indent=1, default=str)

# Q1: profitable exits (best >= 10) by a mechanical exit, turn point at a structural level, price resumed >= 10 beyond best within 4h
def show(rows, title):
    print(f"\n== {title}: {len(rows)}")
    for r in rows:
        print(f" {r['open']} {r['strat']:<22} {r['dir']:<4} pips {r['pips']:>6} best {r['best']:>5} exit {r['kind']:<12} at {r['level']}  beyond best 4h {r['beyond_best_4h']:>6} beyond exit {r['beyond_exit_4h']:>6} first: {r['fp']} {r['fp_t']}"
              + "".join(f"\n      opp {o['open']} {o['strat']} {o['pips']} {'OWNER' if o['owner'] else ''}{' STP' if o['stp'] else ''}{' (while open)' if o['while_open'] else ''}" for o in r["opp"]))

prof = [r for r in out if (r["best"] or 0) >= 10 and r["kind"] in ("trail stop", "profit lock", "level close", "ladder stop")]
show(prof, "Profitable exits (best >= 10) by trail/lock/ladder/level close")
lvl = [r for r in prof if r["level"]]
res = [r for r in lvl if r["beyond_best_4h"] >= 10]
import collections
print(collections.Counter(r["fp"] for r in prof), collections.Counter(r["fp"] for r in lvl))
lc=[r for r in out if r["kind"]=="level close"]
show(lc,"TM level-rejection closes")
print(collections.Counter(r["fp"] for r in lc))
print(f"\nQ1 summary: mechanical exits after best>=10: {len(prof)}; turn point within 5 pips of a level: {len(lvl)}; of those price later went >=10 beyond the trade's best within 4h: {len(res)}")
print(" all mechanical exits that resumed >=10 beyond best:", sum(r["beyond_best_4h"] >= 10 for r in prof), "of", len(prof))
