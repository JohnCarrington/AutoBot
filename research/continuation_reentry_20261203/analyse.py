"""Continuation re-entry investigation (owner's brief, 3 December 2026). Read only.

Rebuilds the 22 episodes of the S3->S2 case study (a bot entry B opposite a profitable trade A, open or closed within
60 min, that lost), and for each: what price did, whether A's structure stayed valid, the analyser and STP state, every
original-direction idea in the next 4 hours and the gate that refused it, and how Option A bears on it.
Writes episodes.json (for sim.py) and prints the tables.
"""
import json, re, sys, collections
from datetime import timedelta
sys.path.insert(0, "/home/autobot/research/s3_s2_case_20261203")
from common import ROOT, ts, live_5m, bot_trades

H = timedelta(hours=1)
W = 4 * H
c5 = live_5m(); T = sorted(c5)
trades = sorted(bot_trades(), key=lambda t: t["t_open"])
dec = [json.loads(l) for l in open(f"{ROOT}/records/GBPUSD/decisions.jsonl")]
for x in dec:
    x["_t"] = ts(x["time_utc"]) if x.get("time_utc") else None
states = [json.loads(l) for l in open(f"{ROOT}/analyser/GBPUSD/state_changes.jsonl")]
for s in states: s["_t"] = ts(s["time_utc"])
states.sort(key=lambda s: s["_t"])
stp = [json.loads(l) for l in open(f"{ROOT}/planner/GBPUSD/recommendations.jsonl")]
for e in stp: e["_t"] = ts(e["time_utc"])


def sgn(d): return 1 if d == "buy" else -1
def window(a, b): return [(t, c5[t]) for t in T if a <= t < b]


def exit_kind(t):
    r = t.get("close_reason") or ""
    if r.startswith("a confirmed rejection at a level"): return "level close"
    if "trailed to" in r:
        bys = [m.get("by") for m in t.get("stop_moves") or []]
        return "ladder stop" if bys and bys[-1] == "emerging ladder" else "trail stop"
    if "profit lock" in r: return "profit lock"
    if "take profit" in r: return "take profit"
    if r.startswith("the stop at IG"): return "stop" if not t.get("stop_moves") else "moved stop"
    if "20:30" in r or "big news" in r: return "time close"
    return "owner" if t["owner"] else "other"


def stp_auth(t): return any("STP authorised" in s for s in t.get("steps", []))


def state_at(t):
    cur = None
    for s in states:
        if s["_t"] > t: break
        cur = s
    return (cur["state"], cur["direction"]) if cur else (None, None)


def states_between(a, b):
    out = [state_at(a)]
    out += [(s["state"], s["direction"]) for s in states if a < s["_t"] < b]
    return out


def stp_at(t):
    """STP's last analysis direction/trade and its live opportunities at time t."""
    plan = None; opp = {}
    for e in stp:
        if e["_t"] > t: break
        if e["event"] == "analysis": plan = e.get("plan") or {}
        if e["event"] == "created": opp[e["id"]] = dict(trade=e["plan"].get("trade"), status=e.get("status"), zone=e["plan"].get("zone"))
        elif e.get("id") in opp and e.get("status"): opp[e["id"]]["status"] = e["status"]
    live = {k: v for k, v in opp.items() if v["status"] in ("CANDIDATE", "WAITING", "ACTIVE")}
    return (plan or {}).get("direction"), (plan or {}).get("trade"), live


GATES = [
    ("Option A (opposite open position)", r"opposite an open position"),
    ("C2 STP alignment", r"STP alignment refused|into the live STP .* zone|continuing needs a breakout"),
    ("STP: no opportunity this way", r"STP refused|no live STP (BUY|SELL) opportunity|STP had no"),
    ("signal consumption (one trade per signal)", r"same signal already traded|already traded|signal .*used"),
    ("one trade per strategy", r"already has \d+ .*trade\(s\) open"),
    ("analyser state", r"the analyser's state is"),
    ("strategy's own trend-direction rule", r"only against the trend|only in the trend's direction|EMA pullback only (buys|sells)|hourly chart is in a"),
    ("entry filter (RSI stretch etc.)", r"entry filter refused|RSI stretch"),
    ("trading hours / news", r"outside|trading hours|not open at|news"),
    ("direction rule / one view / trend day", r"direction rule|one view|day's direction|trend day"),
    ("P3 consolidation", r"consolidation refuses|in consolidation: STP"),
    ("pause", r"pause"),
]


def gate(text):
    for name, rx in GATES:
        if re.search(rx, text or "", re.I): return name
    return "other: " + re.sub(r"[\d.]+", "#", text or "")[:60]


def refusals(direction, t0, t1):
    """Original-direction setups between t0 and t1 and what refused them. A setup is (strategy, entry price) for idea
    records, or (strategy, minute) for order/STP records."""
    setups = collections.OrderedDict(); last_idea = {}
    for x in dec:
        t = x["_t"]
        if t is None or not (t0 <= t < t1) or x.get("direction") != direction: continue
        k = x.get("kind")
        if k == "idea":
            key = (x["strategy"], x.get("entry_price"))
            s = setups.setdefault(key, dict(strategy=x["strategy"], first=t, gates=collections.Counter(), opened=False))
            last_idea[x["strategy"]] = (key, t)
            if x.get("allowed") is False: s["gates"][gate(x.get("blocked_by"))] += 1
            elif x.get("already_sent_live"): s["gates"]["already sent (same setup)"] += 1
        elif k in ("order", "STP refused", "STP alignment refused", "entry filter refused"):
            why = "; ".join(x.get("reasons") or []) or x.get("why") or x.get("kind")
            if k == "STP refused": why = "STP refused " + (x.get("why") or "")
            if k == "STP alignment refused": why = "STP alignment refused " + (x.get("why") or "")
            if k == "entry filter refused": why = "entry filter refused " + (x.get("why") or "")
            li = last_idea.get(x["strategy"])
            if li and (t - li[1]) <= timedelta(minutes=10):
                key = li[0]
            else:
                key = (x["strategy"], str(t)[:15])
            s = setups.setdefault(key, dict(strategy=x["strategy"], first=t, gates=collections.Counter(), opened=False))
            if k == "order" and x.get("result") == "opened": s["opened"] = True
            elif k != "order" or x.get("result") not in ("opened",):
                for r in (x.get("reasons") or [why]) if k == "order" else [why]: s["gates"][gate(r)] += 1
    return list(setups.values())


def main_gate(s):
    g = {k: v for k, v in s["gates"].items() if k != "already sent (same setup)"}
    if s.get("opened"): return "OPENED"
    return max(g, key=g.get) if g else "already sent (same setup)"


def first_passage(d, entry, post, up, down):
    for t, (o, h, l, c) in post:
        fav = d * ((h if d > 0 else l) - entry); adv = d * ((l if d > 0 else h) - entry)
        if adv <= -down and fav >= up: return "both", t
        if fav >= up: return "up", t
        if adv <= -down: return "down", t
    return "neither", None


# ---- the 22 episodes ------------------------------------------------------------------------------------------
eps = []
for b in trades:
    if b["owner"]: continue
    As = [a for a in trades if a is not b and a["direction"] != b["direction"] and a["t_open"] < b["t_open"] <= a["t_close"] + H]
    if not As: continue
    a = max(As, key=lambda a: a["t_open"])
    if not (a["pips"] > 0 or (a["best_pips"] or 0) >= 10) or b["pips"] >= 0: continue
    d = sgn(a["direction"])
    post = window(b["t_close"], b["t_close"] + W)
    mfe = max((d * ((x[1] if d > 0 else x[2]) - b["close_price"]) for _, x in post), default=None)
    mae = min((d * ((x[2] if d > 0 else x[1]) - b["close_price"]) for _, x in post), default=None)
    a_stop = float(a["stop_price"]) if a.get("stop_price") else None
    # A's structure: did price trade through A's ORIGINAL stop (its invalidation) between A's close and B's close + 4h?
    breach = None
    if a_stop:
        for t, (o, h, l, c) in window(a["t_close"], b["t_close"] + W):
            if (d > 0 and l <= a_stop) or (d < 0 and h >= a_stop): breach = t; break
    reent = [x for x in trades if x["direction"] == a["direction"] and b["t_close"] < x["t_open"] <= b["t_close"] + W]
    sd_a, st_a, live_a = stp_at(a["t_close"]); sd_b, st_b, live_b = stp_at(b["t_close"])
    want = "BULLISH" if d > 0 else "BEARISH"; want_t = a["direction"].upper()
    eps.append(dict(
        a=a["reference"], b=b["reference"], a_strategy=a["strategy"], a_dir=a["direction"], a_entry=a["entry_price"],
        a_close_t=str(a["t_close"]), a_close=a["close_price"], a_pips=a["pips"], a_best=a["best_pips"], a_exit=exit_kind(a),
        a_owner=a["owner"], a_stop=a_stop, a_stop_pips=float(a["stop_pips"]), a_stp=stp_auth(a), a_state=a.get("market_state"),
        b_strategy=b["strategy"], b_open_t=str(b["t_open"]), b_close_t=str(b["t_close"]), b_close=b["close_price"],
        b_pips=b["pips"], b_stp=stp_auth(b), b_while_a_open=b["t_open"] <= a["t_close"], b_exit=exit_kind(b),
        mfe4h=None if mfe is None else round(mfe, 1), mae4h=None if mae is None else round(mae, 1),
        fp_10_12=first_passage(d, b["close_price"], post, 10, 12)[0], fp_20_12=first_passage(d, b["close_price"], post, 20, 12)[0],
        a_stop_breached=None if breach is None else str(breach),
        state_a_close=state_at(a["t_close"]), state_b_close=state_at(b["t_close"]),
        states_window=sorted(set(map(tuple, states_between(b["t_close"], b["t_close"] + W)))),
        stp_dir_a_close=sd_a, stp_trade_a_close=st_a, stp_dir_b_close=sd_b, stp_trade_b_close=st_b,
        stp_live_same_b_close=sorted(k for k, v in live_b.items() if v["trade"] == want_t),
        stp_live_opp_b_close=sorted(k for k, v in live_b.items() if v["trade"] and v["trade"] != want_t),
        stp_supports=sd_b == want,
        reentries=[dict(ref=x["reference"], strategy=x["strategy"], open=str(x["t_open"]), pips=x["pips"], owner=x["owner"],
                        stp=stp_auth(x), state=x.get("market_state"), mins_after_b=round((x["t_open"] - b["t_close"]).total_seconds() / 60),
                        opp_open=any(y["direction"] != x["direction"] and y["t_open"] < x["t_open"] < y["t_close"] for y in trades))
                   for x in reent],
        setups=[dict(strategy=s["strategy"], first=str(s["first"]), opened=s["opened"], gates=dict(s["gates"]))
                for s in refusals(a["direction"], b["t_close"], b["t_close"] + W)],
    ))

json.dump(eps, open("/home/autobot/research/continuation_reentry_20261203/episodes.json", "w"), indent=1, default=str)

# ---- tables ----------------------------------------------------------------------------------------------------
print(f"Episodes: {len(eps)}; B net {round(sum(e['b_pips'] for e in eps), 1)}; rejoined {sum(bool(e['reentries']) for e in eps)}; not rejoined {sum(not e['reentries'] for e in eps)}")
print("\n== Per episode")
for e in eps:
    tag = "REJOINED" if e["reentries"] else "NO RE-ENTRY"
    print(f"\n{e['b_open_t'][:16]} {tag}: A {e['a_strategy']} {e['a_dir']} {e['a_pips']} (best {e['a_best']}, exit {e['a_exit']}{', STP' if e['a_stp'] else ''}{', OWNER' if e['a_owner'] else ''}) closed {e['a_close_t'][5:16]}"
          f" | B {e['b_strategy']} {e['b_pips']} ({e['b_exit']}{', STP' if e['b_stp'] else ''}; {'A still open' if e['b_while_a_open'] else 'A already closed'}) closed {e['b_close_t'][5:16]}")
    print(f"   after B: MFE {e['mfe4h']} / MAE {e['mae4h']} in A's direction (4h); first +10 vs -12: {e['fp_10_12']}; +20 vs -12: {e['fp_20_12']}; A's original stop {e['a_stop']} breached: {e['a_stop_breached']}")
    print(f"   analyser at A close {e['state_a_close']}, at B close {e['state_b_close']}; in window {e['states_window']}")
    print(f"   STP at A close {e['stp_dir_a_close']}/{e['stp_trade_a_close']}; at B close {e['stp_dir_b_close']}/{e['stp_trade_b_close']}; live same-way {e['stp_live_same_b_close']} opposite {e['stp_live_opp_b_close']}")
    g = collections.Counter(); bystrat = collections.defaultdict(collections.Counter)
    for s in e["setups"]:
        top = main_gate(s) if s["gates"] else ("OPENED" if s["opened"] else "no refusal recorded")
        g[top] += 1; bystrat[s["strategy"]][top] += 1
    print(f"   A-direction setups in 4h: {len(e['setups'])}; by main gate: {dict(g)}")
    for k, v in bystrat.items(): print(f"      {k}: {dict(v)}")
    for r in e["reentries"]: print(f"   re-entry {r['open'][5:16]} {r['strategy']} {r['pips']}{' OWNER' if r['owner'] else ''}{' STP' if r['stp'] else ''} state {r['state']} +{r['mins_after_b']} min{' (opposite trade open)' if r['opp_open'] else ''}")

def tally(sel, title):
    """Setups are counted once even when episodes' windows overlap."""
    uniq = {}
    for e in sel:
        for s in e["setups"]: uniq[(s["strategy"], s["first"])] = s
    sel = [dict(setups=list(uniq.values()))] * 1 + [dict(setups=[])] * (len(sel) - 1)
    g = collections.Counter(); n = 0; strat_g = collections.Counter()
    for e in sel:
        for s in e["setups"]:
            n += 1
            for k in s["gates"]: g[k] += 1
            top = main_gate(s) if s["gates"] else ("OPENED" if s["opened"] else "none recorded")
            strat_g[(s["strategy"], top)] += 1
    print(f"\n== {title}: {len(sel)} episodes, {n} A-direction setups; setups refused at least once by:")
    for k, v in g.most_common(): print(f"   {v:>4} {k}")
    print("   main gate by strategy:")
    for (s, k), v in sorted(strat_g.items(), key=lambda x: -x[1])[:30]: print(f"   {v:>4} {s}: {k}")

tally([e for e in eps if not e["reentries"]], "NO-RE-ENTRY episodes")
tally([e for e in eps if e["reentries"]], "REJOINED episodes")

print("\n== Structure (Q4)")
for lab, sel in (("no re-entry", [e for e in eps if not e["reentries"]]), ("rejoined", [e for e in eps if e["reentries"]])):
    print(f" {lab}: A's original stop breached within the window {sum(bool(e['a_stop_breached']) for e in sel)}/{len(sel)}; "
          f"STP direction agreed with A at B's close {sum(e['stp_supports'] for e in sel)}/{len(sel)}; "
          f"first +10 before -12 after B's close {sum(e['fp_10_12']=='up' for e in sel)}/{len(sel)}; +20 before -12 {sum(e['fp_20_12']=='up' for e in sel)}/{len(sel)}")

print("\n== Option A (Q6)")
blocked = [e for e in eps if e["b_while_a_open"]]
print(f" B opened while A was still open (Option A refuses B): {len(blocked)}/{len(eps)}, B pips {round(sum(e['b_pips'] for e in blocked),1)}")
print(f" B opened after A closed (Option A does not apply): {len(eps)-len(blocked)}, B pips {round(sum(e['b_pips'] for e in eps if not e['b_while_a_open']),1)}")
seen = {}
for e in eps:
    for r in e["reentries"]: seen[r["ref"]] = r
print(f" distinct re-entry trades {len(seen)}; opened while an opposite trade was open (Option A would refuse): {[ (r['open'][5:16], r['strategy'], r['pips']) for r in seen.values() if r['opp_open']]}")
bot_re = [r for r in seen.values() if not r["owner"]]
print(f" bot-closed re-entries {len(bot_re)} net {round(sum(r['pips'] for r in bot_re),1)} winners {sum(r['pips']>0 for r in bot_re)}")
