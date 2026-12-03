"""Missed opportunities across existing strategies (owner's brief, 3 December 2026). Read only.

Input: the shadow-audit replay of production 6e50e66 with production's switches (run_shadow.py; 23 Nov - 2 Dec 2026):
every idea the strategies produced, with every admission gate's verdict evaluated for it against the replay's real book
(open trades, used signals, funds) at that moment, its order stop, and the candle's spread.

Method
  * A setup is executable when the strategy produced an idea: its entry was reached on that candle under its rules.
  * Refused = at least one gate refused it. Gates: the strategy's own admission checks (analyser state etc.,
    `blocked_by`), STP Stage B authorisation, C2 alignment, the entry filters, the safety rules (`decide`).
  * Each refused setup is simulated with the bot's own exit code (trade_manager plan/step, emerging ladder,
    level-rejection triggers) from its entry, with its own order stop and the strategy's take-profit, filled as the
    replay fills (sells at the entry, buys at the entry plus the candle's spread), from the candle it was reached in.
  * Deduplication and overlap: per strategy and direction, ideas are taken in time order; while a simulated trade of
    that strategy and direction is open, later ideas of the same strategy and direction are the same opportunity (or
    would be refused by the one-per-strategy limit) and are skipped. The book the gates saw is the replay's real one,
    so a setup refused by "one trade per strategy" is already one that overlapped a real trade.
  * Attribution: "sole" = the only gate refusing the setup (removing that one rule alone would have let it open);
    "shared" = refused by this and other gates (removing the rule alone would not open it).
"""
import json, re, sys, collections, pickle
from datetime import datetime, timedelta, timezone
sys.path.insert(0, "/home/autobot/research/stp_stop_study_20261203")
import sim

W = "/home/autobot/research/missed_opportunities_20261203"
rej, bands = sim.load_rej("/home/autobot/research/continuation_reentry_20261203/rej_1109_1203.pkl")
T0, T1 = datetime(2026, 11, 23, tzinfo=timezone.utc), datetime(2026, 12, 3, tzinfo=timezone.utc)
iso = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))

audit = [json.loads(l) for l in open(f"{W}/sb/prod/audit.jsonl")]
audit = [a for a in audit if T0 <= iso(a["time"]) < T1]
out = json.load(open(f"{W}/sb/prod/out.json"))
dec = [json.loads(l) for l in open(f"{W}/sb/prod/root/data/records/GBPUSD/paper/decisions.jsonl")]
states = sorted([(iso(d["time_utc"]), d["state"], d["direction"]) for d in dec if d.get("kind") == "analyser state change"])


def state_dir(t):
    cur = ("", "")
    for s in states:
        if s[0] > t: break
        cur = (s[1], s[2])
    return cur


STRAT_RULES = [
    ("analyser state", r"the analyser's state is"),
    ("strategy trend-direction rule", r"only against the trend|only in the trend's direction|only (buys|sells)|hourly chart is in"),
    ("direction rule", r"direction rule|buy side|sell side|no clear direction"),
    ("EMA pullback R3/S3 or pivot rule", r"R\d/S\d|at or (above|below) the day"),
    ("EMA pullback slope/recheck/entry-candle rules", r"slope|recheck|pullback candle|touch candle|no longer"),
    ("trading hours (strategy)", r"hours|outside|window"),
    ("counter-trend rules", r"counter-trend|tiring|emerging"),
]
SAFETY_RULES = [
    ("trading hours (safety)", r"outside the trading hours|trading hours"),
    ("Option A (opposite open position)", r"opposite an open position"),
    ("signal consumption (one trade per signal)", r"same signal already traded|signal .*already|one trade per (STP )?signal"),
    ("one trade per strategy / direction limit", r"already has \d+ .*trade\(s\) open|at most \d+"),
    ("once a day", r"once a day|already traded today"),
    ("one view / day direction (rule 9)", r"one view|day's direction|against the day"),
    ("news", r"news"),
    ("risk / funds / size", r"risk|funds|size|margin"),
]


def classify(text, table, prefix):
    for name, rx in table:
        if re.search(rx, text or "", re.I): return name
    return prefix + re.sub(r"[\d.:]+", "#", text or "")[:50]


def gates(a):
    g = []
    if not a.get("allowed"): g.append("strategy: " + classify(a.get("blocked_by"), STRAT_RULES, "other: "))
    if a.get("stp"): g.append("STP Stage B (no authorisation)")
    if a.get("c2"): g.append("C2 STP alignment")
    if a.get("filter"): g.append("entry filter: " + a["filter"].split(":")[0])
    for r in a.get("safety") or []: g.append("safety: " + classify(r, SAFETY_RULES, "other: "))
    return sorted(set(g))


opened = {(t["strategy"], t["direction"], t["idea_time"][:19]) for t in out}
rows = []
for a in audit:
    if a.get("audit_error"): continue
    a["gates"] = gates(a)
    a["opened"] = (a["strategy"], a["direction"], a["time"][:19]) in opened
    rows.append(a)

# ---- simulation, with per strategy+direction overlap ---------------------------------------------------------

from decimal import Decimal as _D
from trade_manager.manager import Bar as _Bar, plan as _plan, step as _step, ladder_applies as _la, ladder_stop_pips as _lsp
from analyser.trend_day import trend_day_at as _tda


def simulate_mt(strategy, direction, t_idea, entry, fill, stop_pips, market_state, until):
    """sim.simulate, plus the trade manager's on_bar order: a stop move the trail asked for (trail_want) is applied
    before the next bar's step, as TradeManager._move_stop does in a replay or paper trade."""
    start = t_idea.replace(second=0, microsecond=0, minute=t_idea.minute - t_idea.minute % 5)
    cs = sim.STORE.read_range("5m", start - timedelta(hours=2), until)
    recent = []
    td = _tda(sim.S, sim.STORE, t_idea).direction
    t = _plan(sim.S, "sim", strategy, direction, t_idea, _D(str(entry)), _D(str(fill)), _D(str(stop_pips)),
              trend_day=td, market_state=market_state)
    prev = None
    ppp = sim.PPP; sell = direction == "sell"
    for c in cs:
        if c.start < start:
            prev = c; recent.append(_Bar.of(c)); continue
        if t.trail_want is not None:
            t.stop_level, t.trail_want = t.trail_want, None
        _step(sim.S, t, _Bar.of(c), bands.get(prev.start) if prev else None, rej.get(c.start, []))
        if not t.open:
            d = t.decisions[-1]
            return dict(pips=float(t.total_pips()), kind=d.kind, why=d.why, at=c.start, best=float(t.best or 0))
        recent.append(_Bar.of(c)); del recent[:-50]
        # TradeManager.candle_finished -> _trail (paper/replay: the move counts at once), then the ladder
        if t.trail_from is not None and t.best is not None and t.best >= t.trail_from and len(recent) >= t.trail_candles:
            last = recent[-t.trail_candles:]
            want = (max(b.buy_high for b in last) + ppp / 10) if sell else (min(b.sell_low for b in last) - ppp / 10)
            now_ = t.stop_level if t.stop_level is not None else ((t.fill + t.stop_pips * ppp) if sell else (t.fill - t.stop_pips * ppp))
            lp_ = _lsp(sim.S, t) if _la(sim.S, t) else None
            lad = None if lp_ is None else ((t.fill - lp_ * ppp) if sell else (t.fill + lp_ * ppp))
            if not (lad is not None and not ((want < lad) if sell else (want > lad))):
                if (want < now_) if sell else (want > now_):
                    t.stop_level = want
        if _la(sim.S, t):
            lp = _lsp(sim.S, t)
            if lp is not None:
                lvl = (t.fill - lp * sim.PPP) if direction == "sell" else (t.fill + lp * sim.PPP)
                cur = t.stop_level
                if cur is None or (lvl < cur if direction == "sell" else lvl > cur): t.stop_level = lvl
        prev = c
    return dict(pips=None, kind="open at data end", why="", at=None, best=float(t.best or 0))

_cache = {}


def simulate(a):
    k = (a["strategy"], a["direction"], a["time"], a["entry"])
    if k in _cache: return _cache[k]
    t = iso(a["time"]); e = float(a["entry"]); sp = float(a.get("spread") or 0) if a["direction"] == "buy" else 0.0
    st, sd = state_dir(t)
    r = simulate_mt(a["strategy"], a["direction"], t, e, e + sp, float(a["stop_pips"]), f"{st} {sd}".strip(),
                    until=t + timedelta(days=3))
    r["at"] = str(r["at"]); _cache[k] = r
    return r


def pass_trades(cands):
    """Time order; one simulated trade per strategy+direction at a time."""
    busy = {}; res = []
    for a in sorted(cands, key=lambda a: a["time"]):
        key = (a["strategy"], a["direction"])
        t = iso(a["time"])
        if key in busy and t < busy[key]: continue
        r = simulate(a)
        if r["pips"] is None: continue
        busy[key] = iso(r["at"]) if r["at"] not in (None, "None") else t + timedelta(days=3)
        res.append(dict(a, sim=r))
    return res


def stats(xs):
    p = [x["sim"]["pips"] for x in xs]
    w = [v for v in p if v > 0]; l = [v for v in p if v < 0]
    eq = pk = dd = 0.0
    for x in sorted(xs, key=lambda x: x["time"]):
        eq += x["sim"]["pips"]; pk = max(pk, eq); dd = max(dd, pk - eq)
    return dict(n=len(p), W=len(w), L=len(l), BE=len(p) - len(w) - len(l), win=round(100 * len(w) / len(p), 1) if p else None,
                net=round(sum(p), 1), pf=(round(sum(w) / -sum(l), 2) if l else None), dd=round(dd, 1))


def fmt(s):
    return (f"{s['n']:>3} tr {s['W']:>2}W/{s['L']:>2}L/{s['BE']}BE win {s['win'] if s['win'] is not None else '-':>5}% "
            f"net {s['net']:>7} PF {s['pf'] if s['pf'] is not None else '-':>5} DD {s['dd']:>5}")


if __name__ == "__main__":
    # 0. validation: the simulator against the replay's own trades
    val = []
    for t in out:
        a = next((r for r in rows if r["opened"] and r["strategy"] == t["strategy"] and r["direction"] == t["direction"] and r["time"][:19] == t["idea_time"][:19]), None)
        if not a or not t.get("pips"): continue
        r = simulate(a); val.append((t, r))
    agree = sum(1 for t, r in val if r["pips"] is not None and abs(r["pips"] - float(t["pips"])) <= 1.0)
    print(f"Validation: {len(val)} replay trades re-simulated; within 1 pip: {agree}; "
          f"replay net {round(sum(float(t['pips']) for t, r in val), 1)}, simulated net {round(sum(r['pips'] or 0 for t, r in val), 1)}")
    for t, r in val:
        if r["pips"] is None or abs(r["pips"] - float(t["pips"])) > 1.0:
            print(f"   differs: {t['idea_time'][5:16]} {t['strategy']} {t['direction']} replay {t['pips']} ({t['close_kind']}) sim {r['pips']} ({r['kind']})")

    ref = [r for r in rows if r["gates"]]
    adm = [r for r in rows if not r["gates"]]
    print(f"\nIdeas 23 Nov - 2 Dec: {len(rows)}; refused by at least one gate {len(ref)}; passed every gate {len(adm)} (opened {sum(r['opened'] for r in adm)})")
    print(" passed every gate but not opened (repeat tries on the same candle, or opened by an earlier idea):", sum(1 for r in adm if not r["opened"]))

    # 1-2. refused setups by gate, deduplicated
    dedup_all = pass_trades(ref)
    print(f"\nRefused setups after deduplication/overlap (all gates): {len(dedup_all)}  {fmt(stats(dedup_all))}")

    print("\n== By admission rule: SOLE blocker (removing only this rule would open the setup)")
    sole = collections.defaultdict(list)
    for r in ref:
        if len(r["gates"]) == 1: sole[r["gates"][0]].append(r)
    tab = []
    for g, xs in sole.items():
        tr = pass_trades(xs); tab.append((g, len({(x['strategy'], x['direction'], x['entry']) for x in xs}), tr))
    for g, nraw, tr in sorted(tab, key=lambda x: stats(x[2])["net"]):
        s = stats(tr)
        print(f"  {g:<58} distinct ideas {nraw:>4} -> {fmt(s)}  [prevented winners {round(sum(x['sim']['pips'] for x in tr if x['sim']['pips']>0),1)}, losses avoided {round(-sum(x['sim']['pips'] for x in tr if x['sim']['pips']<0),1)}]")

    print("\n== By admission rule: INCLUSIVE (setups this rule refused, alone or with others; not additive)")
    inc = collections.defaultdict(list)
    for r in ref:
        for g in r["gates"]: inc[g].append(r)
    for g, xs in sorted(inc.items(), key=lambda x: -len(x[1])):
        tr = pass_trades(xs); s = stats(tr)
        n_sole = len(pass_trades(sole.get(g, [])))
        print(f"  {g:<58} {fmt(s)}  (sole {n_sole})")

    print("\n== Gate combinations (deduplicated), most common")
    combo = collections.defaultdict(list)
    for r in ref: combo[" + ".join(r["gates"])].append(r)
    for g, xs in sorted(combo.items(), key=lambda x: -len(pass_trades(x[1])))[:25]:
        tr = pass_trades(xs); print(f"  {fmt(stats(tr))}  {g}")

    print("\n== By strategy: actual trades (replay) and refused setups (deduplicated, simulated)")
    for s_ in sorted({r["strategy"] for r in rows}):
        act = [t for t in out if t["strategy"] == s_ and t.get("pips")]
        ap = [float(t["pips"]) for t in act]
        rs = [x for x in dedup_all if x["strategy"] == s_]
        so = pass_trades([r for r in ref if r["strategy"] == s_ and len(r["gates"]) == 1])
        print(f"\n  {s_}: actual {len(ap)} trades net {round(sum(ap),1)} | refused (any gate) {fmt(stats(rs))} | refused by one gate only {fmt(stats(so))}")
        by = collections.defaultdict(list)
        for r in ref:
            if r["strategy"] == s_ and len(r["gates"]) == 1: by[r["gates"][0]].append(r)
        for g, xs in sorted(by.items(), key=lambda x: stats(pass_trades(x[1]))["net"]):
            print(f"      sole {g:<56} {fmt(stats(pass_trades(xs)))}")

    json.dump([dict(time=x["time"], strategy=x["strategy"], direction=x["direction"], entry=x["entry"], gates=x["gates"],
                    stop=x["stop_pips"], pips=x["sim"]["pips"], exit=x["sim"]["kind"], closed=x["sim"]["at"]) for x in dedup_all],
              open(f"{W}/refused_simulated.json", "w"), indent=1)
    print("\n== Every deduplicated refused setup (time, strategy, dir, entry, stop, sim pips, exit, gates)")
    for x in dedup_all:
        print(f" {x['time'][5:16]} {x['strategy'][:20]:<20} {x['direction']:<4} {x['entry']:>8} stop {x['stop_pips']:>5} {x['sim']['pips']:>6} {x['sim']['kind'][:20]:<20} | {' + '.join(x['gates'])}")
