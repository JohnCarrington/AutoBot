"""Q1-Q5 tables. Needs rej_full.pkl (rej.py)."""
import json, sys, collections
from datetime import timedelta
sys.path.insert(0, "/home/autobot/research/stp_stop_study_20261203")
import facts as F
from sim import simulate, load_rej, S
from prices.model import parse_iso

rej, bands = load_rej("rej_full.pkl")
states = [json.loads(l) for l in open("/opt/autobot/data/analyser/GBPUSD/state_changes.jsonl")]
states = [s for s in states if s.get("time_utc")]
def state_at(t):
    cur = None
    for s in states:
        if F.ts(s["time_utc"]) <= t: cur = s
    if not cur: return None
    return f"{cur['state']} {cur['direction']}" + (f", {cur['trend_type']}" if cur.get("trend_type") else "")

def wide_stops(direction, fill, zone, inv):
    lo, hi = zone
    edge = (hi + 2 - fill) if direction == "sell" else (fill - (lo - 2))
    invp = (inv + 2 - fill) if direction == "sell" else (fill - (inv - 2))
    return round(max(12.0, edge), 1), round(max(12.0, invp), 1)

out = {"trades": [], "setups": []}
print("== Validation and variants on the 16 STP-authorised trades (owner closes kept, simulated as the bot would)")
for r in F.trades:
    t = r["t"]; fill = float(t["open_price"]); ms = t.get("market_state")
    e_stop, i_stop = wide_stops(t["direction"], fill, r["st"]["zone"], r["op"]["inv"])
    res = {}
    for name, sp in (("12", 12.0), ("edge", e_stop), ("inv", i_stop)):
        res[name] = simulate(t["strategy"], t["direction"], t["t_open"], float(t["entry_price"]), fill, sp, ms, rej, bands)
    row = dict(time=t["opened_utc"][:16], dir=t["direction"], live=t["pips"], live_how=t["close_reason"][:40], owner=t["owner"],
               sim12=res["12"]["pips"], sim12_how=res["12"]["why"][:40], edge_stop=e_stop, sim_edge=res["edge"]["pips"], edge_how=res["edge"]["why"][:30],
               inv_stop=i_stop, sim_inv=res["inv"]["pips"], inv_how=res["inv"]["why"][:30])
    out["trades"].append(row)
    print(f" {row['time']} {row['dir']:<4} live {row['live']:>6} ({row['live_how']}){' OWNER' if row['owner'] else ''} | sim 12: {row['sim12']} ({row['sim12_how']}) | edge stop {e_stop}: {row['sim_edge']} ({row['edge_how']}) | inv stop {i_stop}: {row['sim_inv']} ({row['inv_how']})")

print("\n== The setups refused only because the STP signal was already used")
seq_busy_until = {}
for r in sorted([x for x in F.setups if x["only"]], key=lambda x: x["time"]):
    t0 = parse_iso(r["time"]); ms = state_at(t0)
    # fill: a sell fills at the trigger (bid); a buy at the trigger plus the candle's spread
    c = [c for c in __import__("sim").candles(t0 - timedelta(minutes=5), t0 + timedelta(hours=1)) if c.start <= t0][-1]
    fill = r["entry"] if r["direction"] == "sell" else r["entry"] + float(c.buy_open - c.sell_open)
    op = F.opp_at(r["oid"], t0)
    e_stop, i_stop = wide_stops(r["direction"], fill, op["zone"], op["inv"])
    res = {n: simulate(r["strategy"], r["direction"], t0, r["entry"], fill, sp, ms, rej, bands) for n, sp in (("12", 12.0), ("edge", e_stop), ("inv", i_stop))}
    k = (r["strategy"], r["direction"])
    seq = t0 >= seq_busy_until.get(k, t0)       # one at a time per strategy and direction (the existing limit)
    if seq and res["12"]["at"]: seq_busy_until[k] = res["12"]["at"] + timedelta(minutes=5)
    row = dict(time=r["time"][:16], strategy=r["strategy"], dir=r["direction"], entry=r["entry"], key=r["key"], state=ms, status=F.status_at(r["oid"], t0),
               sim12=res["12"]["pips"], how12=res["12"]["why"][:40], sim_edge=res["edge"]["pips"], edge_stop=e_stop, sim_inv=res["inv"]["pips"], inv_stop=i_stop, sequential=seq)
    out["setups"].append(row)
    print(f" {row['time']} {row['strategy'][:18]:<18} {row['dir']:<4} {row['entry']} {row['key'][-14:]} {row['status']:<9} {'SEQ' if seq else '   '} | 12: {row['sim12']} ({row['how12']}) | edge {e_stop}: {row['sim_edge']} | inv {i_stop}: {row['sim_inv']}")
json.dump(out, open("study.json", "w"), indent=1, default=str)

def summ(rows, key, risk=None):
    v = [x[key] for x in rows if x[key] is not None]
    w = [p for p in v if p > 0]; l = [p for p in v if p < 0]
    s = f"n {len(v)}, wins {len(w)}, losses {len(l)}, net {sum(v):+.1f} pips (£{10*sum(v):+.0f}), avg win {sum(w)/len(w) if w else 0:.1f}, avg loss {sum(l)/len(l) if l else 0:.1f}"
    if risk: s += f", average risk {sum(x[risk] for x in rows)/len(rows):.1f} pips"
    return s
T = out["trades"]; U = [x for x in out["setups"]]; Q = [x for x in U if x["sequential"]]
print("\nTrades, live (bot exits only):", summ([x for x in T if not x["owner"]], "live"))
print("Trades, sim 12:", summ(T, "sim12")); print("Trades, sim edge stop:", summ(T, "sim_edge", "edge_stop")); print("Trades, sim inv stop:", summ(T, "sim_inv", "inv_stop"))
print("Refused setups, each on its own, 12:", summ(U, "sim12")); print("  edge:", summ(U, "sim_edge", "edge_stop")); print("  inv:", summ(U, "sim_inv", "inv_stop"))
print("Refused setups, one at a time per strategy+direction, 12:", summ(Q, "sim12"))
