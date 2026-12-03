"""Q7: candidate continuation re-entry rules, tested on EVERY trigger (winners and losers), with the bot's own exit
code (trade_manager plan/step, the emerging ladder, level-rejection triggers from rej.py) and the original strategy's
own stop distance. Read only; nothing is sent anywhere.

Triggers
  E1: a bot trade A reached >= +10 and was closed by a mechanical exit (trail, ladder, profit lock, level close).
  E2: a bot trade B opened against a profitable A (open or closed <= 60 min) and lost (the 22 episodes).
Rules (first qualifying 5m close within 4 h of the trigger; one trade per trigger; void once A's original stop trades)
  R1 (E2 only): re-enter A's direction at B's close (the next 5m close after B closed).
  R2 reclaim:   a 5m close back beyond A's exit price.
  R3 extreme:   a 5m close beyond A's best price.
Filters (existing information only), reported side by side:
  F0 none; F1 analyser state at entry is trend/emerging trend in A's direction; F2 STP's last analysis is not against
  A's direction; F3 = F1 and F2.
Each simulated trade also records: an opposite bot trade open at entry (Option A refuses it), and a same-direction bot
trade open at entry (then it would not be an additional trade; one-per-strategy may refuse it).
"""
import contextlib, io, json, sys
from datetime import timedelta
sys.path.insert(0, "/home/autobot/research/stp_stop_study_20261203")
sys.path.insert(0, "/home/autobot/research/continuation_reentry_20261203")
with contextlib.redirect_stdout(io.StringIO()):
    import analyse as A
import sim

REJ = sys.argv[1] if len(sys.argv) > 1 else "/home/autobot/research/continuation_reentry_20261203/rej_1109_1203.pkl"
rej, bands = sim.load_rej(REJ)
H = timedelta(hours=1); W = 4 * H
trades = A.trades
END = max(A.T)


def close_side(t, d):
    """5m close on the side a new trade would fill: offer for buys, bid for sells."""
    cs = sim.STORE.read_range("5m", t - timedelta(minutes=10), t + timedelta(minutes=15))
    c = next((c for c in cs if c.start == t), None)
    if c is None: return None
    return float(c.buy_close if d > 0 else c.sell_close)


def trigger_list():
    out = []
    for a in trades:
        if a["owner"] or (a["best_pips"] or 0) < 10: continue
        if A.exit_kind(a) not in ("trail stop", "ladder stop", "profit lock", "level close"): continue
        out.append(dict(kind="E1", a=a, t0=a["t_close"]))
    for e in A.eps:
        a = next(x for x in trades if x["reference"] == e["a"]); b = next(x for x in trades if x["reference"] == e["b"])
        out.append(dict(kind="E2", a=a, b=b, t0=max(b["t_close"], a["t_close"])))
    return out


def find_entry(rule, trg):
    a = trg["a"]; d = A.sgn(a["direction"])
    stop_px = float(a["stop_price"]); exit_px = a["close_price"]; best_px = a["entry_price"] + d * (a["best_pips"] or 0)
    t0 = trg["t0"]
    for t in [t for t in A.T if t0 <= t < t0 + W]:
        o, h, l, c = A.c5[t]
        if (d > 0 and l <= stop_px) or (d < 0 and h >= stop_px): return None, "A's stop traded first"
        end = t + timedelta(minutes=5)
        if end <= t0: continue
        if rule == "R1": return t, None
        if rule == "R2" and d * (c - exit_px) > 0: return t, None
        if rule == "R3" and d * (c - best_px) > 0: return t, None
    return None, "no qualifying close in 4 h"


def filters(a, t):
    d = A.sgn(a["direction"])
    st, sd = A.state_at(t + timedelta(minutes=5))
    f1 = st in ("trend", "emerging trend") and sd == ("up" if d > 0 else "down")
    sdir, strade, live = A.stp_at(t + timedelta(minutes=5))
    f2 = sdir not in (("BEARISH",) if d > 0 else ("BULLISH",))
    return dict(F0=True, F1=f1, F2=f2, F3=f1 and f2), f"{st} {sd}"


MODE = sys.argv[2] if len(sys.argv) > 2 else "live"
if MODE == "replayA":
    # current baseline: production code (827977d = 6e50e66, OPPOSITE_POSITION_RULE=all), replay 23 Nov - 2 Dec
    raw = json.load(open("/home/autobot/research/opposite_position_20261203/out_A.json"))
    trades = []
    for x in raw:
        if not x.get("closed"): continue
        d = 1 if x["direction"] == "buy" else -1; e = float(x["entry"]); sp = float(x["stop_pips"]); pp = float(x["pips"])
        best = float(x["best"]) if x.get("best") not in (None, "None", "") else 0.0
        w = (x.get("close_why") or "") + " " + (x.get("close_kind") or "")
        kind = "level close" if "rejection at a level" in w else "trail stop" if "trailed" in w else "profit lock" if "profit lock" in w else "other"
        trades.append(dict(reference=x["opened"] + x["strategy"], strategy=x["strategy"], direction=x["direction"], owner=False,
                           t_open=A.ts(x["opened"]), t_close=A.ts(x["closed"]), entry_price=e, close_price=e + d * pp,
                           best_pips=best, stop_pips=sp, stop_price=e - d * sp, pips=pp, _kind=kind))
    A.exit_kind = lambda t: t["_kind"]
    A.eps = []

rows = []
for trg in trigger_list():
    a = trg["a"]
    for rule in ("R1", "R2", "R3"):
        if rule == "R1" and trg["kind"] != "E2": continue
        t, why = find_entry(rule, trg)
        r = dict(trigger=trg["kind"], rule=rule, a=a["reference"], a_strategy=a["strategy"], dir=a["direction"],
                 t0=str(trg["t0"]), b=trg.get("b", {}).get("reference"))
        if t is None:
            r.update(entry=None, why=why); rows.append(r); continue
        d = A.sgn(a["direction"]); te = t + timedelta(minutes=5)
        px = close_side(t, d)
        if px is None:
            r.update(entry=None, why="no stored candle"); rows.append(r); continue
        f, state = filters(a, t)
        res = sim.simulate(a["strategy"], a["direction"], te, px, px, a["stop_pips"], state, rej, bands)
        opp_open = any(y["direction"] != a["direction"] and y["t_open"] < te < y["t_close"] for y in trades)
        same_open = any(y["direction"] == a["direction"] and y["t_open"] < te < y["t_close"] for y in trades)
        r.update(entry=str(te), price=px, state=state, filters=f, pips=res["pips"], exit=res["kind"], exit_why=res["why"][:80],
                 closed=str(res["at"]), best=res["best"], opp_open=opp_open, same_open=same_open)
        rows.append(r)

json.dump(rows, open(f"/home/autobot/research/continuation_reentry_20261203/sim_rows_{MODE}.json", "w"), indent=1, default=str)


def stats(xs):
    """One trade per distinct (entry time, direction): overlapping triggers that give the same entry count once."""
    u = {}
    for x in xs:
        if x.get("pips") is not None: u.setdefault((x["entry"], x["dir"]), x)
    xs = list(u.values())
    p = [x["pips"] for x in xs]
    w = [v for v in p if v > 0]; l = [v for v in p if v < 0]
    eq = 0; peak = 0; dd = 0
    for x in sorted(xs, key=lambda x: x["entry"]):
        eq += x["pips"]; peak = max(peak, eq); dd = max(dd, peak - eq)
    pf = round(sum(w) / -sum(l), 2) if l else None
    return dict(n=len(p), W=len(w), L=len(l), BE=len(p) - len(w) - len(l), win=round(100 * len(w) / len(p), 1) if p else None,
                net=round(sum(p), 1), pf=pf, dd=round(dd, 1))


print("Trigger counts:", {k: sum(1 for r in rows if r["trigger"] == k and r["rule"] == "R2") for k in ("E1", "E2")})
for trig in ("E1", "E2"):
    for rule in ("R1", "R2", "R3"):
        sel = [r for r in rows if r["trigger"] == trig and r["rule"] == rule]
        if not sel: continue
        ent = [r for r in sel if r.get("entry")]
        print(f"\n== {trig} {rule}: triggers {len(sel)}, entries {len(ent)} (void: {sum(1 for r in sel if not r.get('entry'))})")
        for fk in ("F0", "F1", "F2", "F3"):
            xs = [r for r in ent if r["filters"][fk]]
            print(f"   {fk}: all {stats(xs)}")
            print(f"       Option A allows (no opposite open): {stats([r for r in xs if not r['opp_open']])}")
            print(f"       additional only (no same-way bot trade open): {stats([r for r in xs if not r['same_open'] and not r['opp_open']])}")

print("\n== E1 and E2 together, one trade per distinct entry")
for rule in ("R2", "R3"):
    ent = [r for r in rows if r["rule"] == rule and r.get("entry")]
    for fk in ("F0", "F1", "F3"):
        xs = [r for r in ent if r["filters"][fk]]
        print(f"   {rule} {fk}: all {stats(xs)} | Option A allows {stats([r for r in xs if not r['opp_open']])} | additional {stats([r for r in xs if not r['same_open'] and not r['opp_open']])}")

print("\n== Every simulated entry")
for r in rows:
    if not r.get("entry"): continue
    print(f" {r['trigger']} {r['rule']} {r['entry'][5:16]} {r['a_strategy'][:18]:<18} {r['dir']:<4} {r['price']:>8} {str(r['pips']):>6} {r['exit'][:22]:<22} state={r['state']:<22} "
          f"F1={int(r['filters']['F1'])} F2={int(r['filters']['F2'])}{' OPP-OPEN' if r['opp_open'] else ''}{' SAME-OPEN' if r['same_open'] else ''}")
