"""Owner's brief 3 Dec 2026: the level-rejection exit for STP-authorised trades. Same entries, fills, stops and every
other rule; only the exit differs:
  V1 existing management (trade_manager plan/step with the rebuilt level-rejection triggers);
  V2 the same with the level-rejection exit off for these trades;
  V3a STP management: level-rejection exit off; take profit at STP's primary destination (instead of the 100 pips);
      closed at the next 5m open after STP's structural invalidation (an hourly close at/beyond the zone-break price,
      or a 4-hour close at/beyond the structure-break price), as recorded on the opportunity at entry;
  V3b as V3a, with half closed at STP's intermediate destination and the rest at the primary.
The broker stop (12 pips), the emerging ladder, the 20:30 UK close and the close before news are unchanged in all.
Read only."""
import json, sys
from datetime import timedelta
from decimal import Decimal
sys.path.insert(0, "/home/autobot/research/stp_stop_study_20261203")
import facts as F
import sim
from sim import S, STORE, PPP, load_rej
from analyser.trend_day import trend_day_at
from trade_manager.manager import Bar, plan, step, ladder_applies, ladder_stop_pips

rej, bands = load_rej("rej_full.pkl")
D = lambda x: Decimal(str(x))

def hourly_closes(tf, a, b):
    return [(c.end, c.sell_close) for c in STORE.read_range(tf, a - timedelta(hours=4), b + timedelta(days=3)) if c.end > a]

def run(r, variant):
    t0 = r["t"]; direction = t0["direction"]; sell = direction == "sell"
    fill = D(t0["open_price"]); start = t0["t_open"].replace(second=0, microsecond=0, minute=t0["t_open"].minute - t0["t_open"].minute % 5)
    t = plan(S, "x", t0["strategy"], direction, t0["t_open"], D(t0["entry_price"]), fill, D(12),
             trend_day=trend_day_at(S, STORE, t0["t_open"]).direction, market_state=t0.get("market_state"))
    op = F.issued[r["st"]["oid"]]; o = F.opp_at(r["st"]["oid"], t0["t_open"])
    fav = lambda price: ((fill - D(price)) if sell else (D(price) - fill)) / PPP
    notes = []
    if variant in ("3a", "3b", "4a", "4b"):
        if variant in ("3a", "3b"): t.level_close = False
        dests = [x for x in (o["inter"], o["prim"]) if x is not None]
        prim = o["prim"] if o["prim"] is not None and fav(o["prim"]) > 0 else next((x for x in reversed(dests) if fav(x) > 0), None)
        if prim is not None: t.take_profit_pips = fav(prim)
        else: notes.append("no destination ahead of the fill: 100-pip take profit kept")
        inter = o["inter"] if variant in ("3b", "4b") and o["inter"] is not None and 0 < fav(o["inter"]) < t.take_profit_pips else None
        inv = op["invalidation"]
        zb, sb = D(inv["zone_break_close"]), D(inv["structure_break_close"])
        h1 = hourly_closes("1h", start, start); h4 = hourly_closes("4h", start, start)
        broke = lambda c: (c >= zb) if sell else (c <= zb)
        broke4 = lambda c: (c >= sb) if sell else (c <= sb)
        inv_times = sorted([e for e, c in h1 if broke(c)] + [e for e, c in h4 if broke4(c)])
        inv_at = inv_times[0] if inv_times else None
    elif variant == "2":
        t.level_close = False
    cs = sim.candles(start, start + timedelta(days=3)); prev = None
    for c in cs:
        if c.start < start: prev = c; continue
        if variant in ("3a", "3b", "4a", "4b") and inv_at is not None and c.start >= inv_at and t.open:
            price = c.buy_open if sell else c.sell_open
            p = fav(price) if not sell else (fill - price) / PPP
            share = (1 - t.half_share) if t.half_done else Decimal(1)
            from trade_manager.manager import Decision
            d = Decision("close", price, p, "STP structural invalidation", share, c.start); t.decisions.append(d); t.state = "close"
            break
        step(S, t, Bar.of(c), bands.get(prev.start) if prev else None, rej.get(c.start, []) if variant in ("1", "4a", "4b") else [])
        if not t.open: break
        if variant in ("3b", "4b") and inter is not None and not t.half_done:
            best_now = ((fill - c.buy_low) if sell else (c.sell_high - fill)) / PPP
            if best_now >= fav(inter):
                t.half_done, t.half_pips = True, fav(inter)
                notes.append(f"half at the intermediate {inter}")
        if ladder_applies(S, t):
            lp = ladder_stop_pips(S, t)
            if lp is not None:
                lvl = (t.fill - lp * PPP) if sell else (t.fill + lp * PPP)
                if t.stop_level is None or (lvl < t.stop_level if sell else lvl > t.stop_level): t.stop_level = lvl
        prev = c
    if t.open:
        last = cs[-1]; price = last.buy_close if sell else last.sell_close
        return dict(pips=round(float(fav(price)), 1), how="still open at the data end (marked at the last price)", at=str(last.start)[:16], open=True, notes=notes)
    return dict(pips=round(float(t.total_pips()), 1), how=t.decisions[-1].why[:60], at=str(t.decisions[-1].at)[:16], open=False, notes=notes)

def stats(rows):
    p = [x["pips"] for x in rows]; w = [x for x in p if x > 0]; l = [x for x in p if x < 0]
    eq = peak = dd = 0.0
    for x in sorted(rows, key=lambda r: r["at"]):
        eq += x["pips"]; peak = max(peak, eq); dd = max(dd, peak - eq)
    return dict(trades=len(p), winners=len(w), losers=len(l), flat=len(p) - len(w) - len(l), win_rate=round(100 * len(w) / len(p), 1),
                net=round(sum(p), 1), pf=round(sum(w) / -sum(l), 2) if l else None, max_dd=round(dd, 1))

out = {}
for v in ("1", "2", "3a", "3b", "4a", "4b"):
    out[v] = [dict(time=r["t"]["opened_utc"][:16], dir=r["t"]["direction"], live=r["t"]["pips"], owner=r["t"]["owner"], **run(r, v)) for r in F.trades]
json.dump(out, open("exit_compare6.json", "w"), indent=1)
names = {"1": "V1 existing", "2": "V2 level-rejection exit off", "3a": "V3a STP primary + invalidation", "3b": "V3b STP half at intermediate, rest primary + invalidation", "4a": "V4a V3a with the level-rejection exit kept", "4b": "V4b V3b with the level-rejection exit kept"}
for v in out:
    print(names[v], stats(out[v]))
print("\nIndividual trades (pips; how closed):")
for i, r in enumerate(F.trades):
    cells = " | ".join(f"{v}: {out[v][i]['pips']:>6} {out[v][i]['how'][:34]}{' (open)' if out[v][i]['open'] else ''}" for v in out)
    print(f" {out['1'][i]['time']} {out['1'][i]['dir']:<4} live {out['1'][i]['live']:>6}{' OWNER' if out['1'][i]['owner'] else ''} | {cells}")
