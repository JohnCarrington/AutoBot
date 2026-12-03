"""The same episode logic on the current-baseline replays (23 Nov - 2 Dec 2026, identical data):
out_p13ref (1c00bc7, P1+P3 on, P2 off) and out_A (827977d = production 6e50e66 code, OPPOSITE_POSITION_RULE=all).
Read only."""
import json, sys, collections
from datetime import timedelta
sys.path.insert(0, "/home/autobot/research/continuation_reentry_20261203")
sys.path.insert(0, "/home/autobot/research/s3_s2_case_20261203")
from common import ts, live_5m

R = "/home/autobot/research/opposite_position_20261203"
H = timedelta(hours=1); W = 4 * H
c5 = live_5m(); T = sorted(c5)


def load(f):
    out = []
    for t in json.load(open(f"{R}/{f}")):
        t = dict(t); t["t_open"] = ts(t["opened"]); t["t_close"] = ts(t["closed"]) if t.get("closed") else None
        t["pips"] = float(t["pips"]); t["best"] = float(t["best"]) if t.get("best") not in (None, "None", "") else 0.0; t["entry"] = float(t["entry"])
        out.append(t)
    return [t for t in out if t["t_close"]]


def mech(t):
    w = (t.get("close_why") or "") + " " + (t.get("close_kind") or "")
    if "rejection at a level" in w: return "level close"
    if "trailed" in w: return "trail/ladder"
    if "profit lock" in w: return "profit lock"
    return None


def path(d, px, a, b):
    xs = [c5[t] for t in T if a <= t < b]
    mfe = max((d * ((x[1] if d > 0 else x[2]) - px) for x in xs), default=0)
    mae = min((d * ((x[2] if d > 0 else x[1]) - px) for x in xs), default=0)
    return round(mfe, 1), round(mae, 1)


for f in ("out_p13ref.json", "out_A.json"):
    tr = sorted(load(f), key=lambda t: t["t_open"])
    print(f"\n==== {f}: {len(tr)} trades, net {round(sum(t['pips'] for t in tr), 1)}")
    prof = [t for t in tr if t["best"] >= 10 and mech(t)]
    print(f" profitable (best>=10) trades closed by a mechanical exit: {len(prof)}, banked {round(sum(t['pips'] for t in prof),1)} of best {round(sum(t['best'] for t in prof),1)}")
    for a in prof:
        d = 1 if a["direction"] == "buy" else -1
        best_px = a["entry"] + d * a["best"]
        close_px = a["entry"] + d * a["pips"]
        mfe, mae = path(d, best_px, a["t_close"], a["t_close"] + W)
        nxt = [x for x in tr if x["t_open"] > a["t_close"] and x["t_open"] <= a["t_close"] + W]
        same = [x for x in nxt if x["direction"] == a["direction"]]; opp = [x for x in nxt if x["direction"] != a["direction"]]
        print(f"  {str(a['t_open'])[5:16]} {a['strategy'][:20]:<20} {a['direction']:<4} {a['pips']:>6} best {a['best']:>5} {mech(a):<12} | 4h after exit, beyond best: +{mfe} / {mae}"
              f" | later same-way {[(str(x['t_open'])[11:16], x['strategy'][:14], x['pips']) for x in same]} opposite {[(str(x['t_open'])[11:16], x['strategy'][:14], x['pips']) for x in opp]}")
    eps = []
    for b in tr:
        As = [a for a in tr if a is not b and a["direction"] != b["direction"] and a["t_open"] < b["t_open"] <= a["t_close"] + H]
        if not As: continue
        a = max(As, key=lambda a: a["t_open"])
        if not (a["pips"] > 0 or a["best"] >= 10): continue
        eps.append((a, b))
    los = [(a, b) for a, b in eps if b["pips"] < 0]
    print(f" opposite entries against a profitable A: {len(eps)}, net {round(sum(b['pips'] for a, b in eps),1)}; losers {len(los)} net {round(sum(b['pips'] for a, b in los),1)}")
    for a, b in los:
        d = 1 if a["direction"] == "buy" else -1
        bclose = b["entry"] - d * 0 + (-d) * b["pips"] * -1 if False else b["entry"] + (1 if b["direction"] == "buy" else -1) * b["pips"]
        mfe, mae = path(d, bclose, b["t_close"], b["t_close"] + W)
        re = [x for x in tr if x["direction"] == a["direction"] and b["t_close"] < x["t_open"] <= b["t_close"] + W]
        print(f"   B {str(b['t_open'])[5:16]} {b['strategy']} {b['direction']} {b['pips']} vs A {a['strategy']} {a['pips']} ({'A open' if b['t_open'] <= a['t_close'] else 'A closed'})"
              f" | A-way after B: +{mfe}/{mae} | re-entries {[(str(x['t_open'])[5:16], x['strategy'], x['pips']) for x in re]}")
