"""Research 6 extension, executable part: TD Sequential trades on GBPUSD 2024 - 3 Dec 2026, Research 6's execution:
entries 06:00-20:25 UK at the next 5-minute open on the buy price for a BUY (sell price for a SELL; IG's spread in
the candles), exits on the closing side, everything closed at 20:30 UK, a candle reaching both stop and target counts
as the stop, one trade per signal (signals may overlap).
  FADE        the count alone: enter against the exhausted move at the decision after the count bar closes
              (setup 9; setup 9 perfected; countdown 13), 15m / 1h / 4h.
              stops: X3 = 3 pips beyond the move's extreme X (Research 6), or TDRISK = DeMark's TD risk level.
              exits: TP20 (the level reversal's production take profit) or EOD (stop or 20:30 only).
  COUNT+CONF  the count, then the existing reversal confirmation: the analyser's first emerging trend (or trend) the
              other way the same UK day (already on at the count counts), before the old direction returns and before
              price goes beyond X by more than 3 pips; entered at once. Stop X3; exits TP20 or STATE (until the analyser
              leaves the new direction), as Research 6's CONFIRMED. +TIRING: also rule 3's hourly MACD says the old
              trend is tiring at entry.
  CONF+COUNT  Research 6's CONFIRMED trades (trend-end call, then the first opposite emerging trend), split by whether
              a count in the old trend's direction completed during the trend episode (known at the call).
Also: the bot's own reversal-type trades (live 9 Nov - 3 Dec; 6e50e66 replay; 6e50e66 refused setups), split by
whether a count in the faded direction completed in the last four bars before entry.
Writes td_trades_output.txt."""
import json, os, bisect, sys
from datetime import datetime, timedelta
from td_core import TFS, load, states, ukh, stats, fmt, ZONE
sys.path.insert(0, "/home/autobot/research/trend_exhaustion_20261204")
from episodes_feats import hourly_feats

R = os.path.dirname(os.path.abspath(__file__))
R6 = "/home/autobot/research/trend_exhaustion_20261204"
P = lambda x: datetime.fromisoformat(str(x).replace("Z", "+00:00"))
c5, T, e100, rsi, H, HT = load()
S = states(); ST = [s["t"] for s in S]
EV = json.load(open(os.path.join(R, "td_events.json")))
OUT = []; say = lambda *a: OUT.append(" ".join(str(x) for x in a))


def sim(i_entry, d_new, stop, exit_kind):
    sg = 1 if d_new == "up" else -1
    if i_entry >= len(c5): return None
    e = c5[i_entry]
    if ukh(e["t"]) < 6 or ukh(e["t"]) >= 20 + 25 / 60: return None
    entry = e["bo"] if sg == 1 else e["so"]
    risk = (entry - stop) * sg
    if risk <= 0: return None
    tp = entry + sg * 20 if exit_kind == "TP20" else None
    for i in range(i_entry, len(c5)):
        c = c5[i]
        lo = c["sl"] if sg == 1 else c["bh"]; hi = c["sh"] if sg == 1 else c["bl"]
        if (lo - stop) * sg <= 0: return dict(p=round(-risk, 1), risk=round(risk, 1), exit="stop", t=c["t"])
        if tp is not None and (hi - tp) * sg >= 0: return dict(p=20.0, risk=round(risk, 1), exit="tp", t=c["t"])
        if ukh(c["t"]) >= 20.5 or (i > i_entry and c["t"] - c5[i - 1]["t"] > timedelta(hours=6)):
            px = c["so"] if sg == 1 else c["bo"]
            return dict(p=round((px - entry) * sg, 1), risk=round(risk, 1), exit="20:30", t=c["t"])
        if exit_kind == "STATE" and i + 1 < len(c5):
            k = bisect.bisect_right(ST, c["t"]) - 1
            if k >= 0 and S[k]["t"] > e["t"] and not (S[k]["state"] in ("emerging trend", "trend") and S[k]["direction"] == d_new):
                px = c5[i + 1]["so"] if sg == 1 else c5[i + 1]["bo"]
                return dict(p=round((px - entry) * sg, 1), risk=round(risk, 1), exit="state", t=c["t"])
    return None


def report(title, rows, by_year=True):
    rows = sorted(rows, key=lambda r: r["t"])
    if not rows:
        say(f"  {title:<46} n=   0"); return
    rk = sorted(r["risk"] for r in rows)
    say(f"  {title:<46} {fmt(stats([r['p'] for r in rows]))}  med risk {rk[len(rk) // 2]}")
    if by_year:
        say("        " + " | ".join(f"{y}: n{s['n']} {s['net']:+.1f} PF {s['pf']}" for y in (2024, 2025, 2026)
                                    for s in [stats([r['p'] for r in rows if r['year'] == y])]))
        say("        " + " | ".join(f"after {lab}: {fmt(stats([r['p'] for r in rows if r['D_old'] == D]))}" for D, lab in (("up", "up moves (SELLs)"), ("down", "down moves (BUYs)"))))


rows = []
for tf, evs in EV.items():
    for e in evs:
        D = e["D"]; dn = "down" if D == "up" else "up"; X = e["X"]
        known = P(e["known"]); i0 = e["i0"]
        base = dict(tf=tf, kind=e["kind"], perfected=e["perfected"], D_old=D, year=known.year)
        for stop_kind, stop in (("X3", X - ZONE if dn == "up" else X + ZONE), ("TDRISK", e["risk"])):
            for ek in ("TP20", "EOD"):
                r = sim(i0, dn, stop, ek)
                if r: rows.append(dict(base, setup="FADE", stop_kind=stop_kind, exit_kind=ek, **r))
        # COUNT+CONF
        day = known.astimezone().date()
        k = bisect.bisect_right(ST, known) - 1
        conf_i = None
        if k >= 0 and S[k]["state"] in ("emerging trend", "trend") and S[k]["direction"] == dn:
            conf_i = i0
        else:
            k += 1
            while k < len(S) and S[k]["t"].astimezone().date() == day:
                s = S[k]
                if s["state"] in ("emerging trend", "trend") and s["direction"] == D: break
                if s["state"] in ("emerging trend", "trend") and s["direction"] == dn:
                    ic = bisect.bisect_left(T, s["t"])
                    if not any((c["sh"] > X + ZONE) if D == "up" else (c["sl"] < X - ZONE) for c in c5[i0:ic + 1]):
                        conf_i = ic + 1
                    break
                k += 1
        if conf_i is not None and conf_i < len(c5):
            tir = hourly_feats(c5[conf_i]["t"], D, P(e["start"]))["tiring"]
            for ek in ("TP20", "STATE"):
                r = sim(conf_i, dn, X - ZONE if dn == "up" else X + ZONE, ek)
                if r: rows.append(dict(base, setup="COUNT+CONF", stop_kind="X3", exit_kind=ek, tiring=tir, **r))

say("=" * 118)
say("FADE: the count alone (enter against the exhausted move), 2024 - 3 Dec 2026")
for tf in TFS:
    for kind, f in (("setup 9", lambda r: r["kind"] == "setup9"), ("setup 9 perfected", lambda r: r["kind"] == "setup9" and r["perfected"]),
                    ("countdown 13", lambda r: r["kind"] == "cd13")):
        for sk in ("X3", "TDRISK"):
            for ek in ("TP20", "EOD"):
                report(f"{tf} {kind} stop {sk} exit {ek}", [r for r in rows if r["setup"] == "FADE" and r["tf"] == tf and f(r)
                                                            and r["stop_kind"] == sk and r["exit_kind"] == ek], by_year=(sk == "X3"))
say("=" * 118)
say("COUNT+CONF: the count, then the analyser's opposite emerging trend the same day (stop X3)")
for tf in TFS:
    for kind in ("setup9", "cd13"):
        for ek in ("TP20", "STATE"):
            q = [r for r in rows if r["setup"] == "COUNT+CONF" and r["tf"] == tf and r["kind"] == kind and r["exit_kind"] == ek]
            report(f"{tf} {kind} exit {ek}", q)
            report(f"{tf} {kind} exit {ek} +TIRING", [r for r in q if r["tiring"]], by_year=False)

# CONF+COUNT on Research 6's CONFIRMED trades
say("=" * 118)
say("CONF+COUNT: Research 6's CONFIRMED trades (trend-end call, then the opposite emerging trend), with / without a count")
say("            in the old trend's direction completed during the trend episode (known at the call)")
E6 = {(e["call"], e["D"]): e for e in json.load(open(os.path.join(R6, "episodes.json")))["episodes"]}
S6 = [r for r in json.load(open(os.path.join(R6, "setups.json"))) if r["setup"] == "CONFIRMED"]
for r in S6: r["t"] = P(r["t"])
for tf in TFS:
    for kind in ("setup9", "cd13"):
        ks = {D: sorted(P(e["known"]) for e in EV[tf] if e["kind"] == kind and e["D"] == D) for D in ("up", "down")}
        for ek in ("TP20", "STATE"):
            w, wo = [], []
            for r in S6:
                if r["exit_kind"] != ek: continue
                ep = E6[(r["call"], r["D_old"])]; v = ks[r["D_old"]]
                has = bisect.bisect_right(v, P(ep["call"])) > bisect.bisect_left(v, P(ep["start"]))
                (w if has else wo).append(r)
            report(f"{tf} {kind} {ek} WITH a count", w)
            report(f"{tf} {kind} {ek} without", wo, by_year=False)

# the bot's own reversal-type trades
say("=" * 118)
say("THE BOT'S OWN REVERSAL-TYPE TRADES, with / without a count in the faded direction in the last 4 bars before entry")
REV = ("Bollinger bounce", "Bollinger bounce 5m", "level reversal", "session sweep", "New York open reversal")
MO = "/home/autobot/worktrees/autobot-missed-opps/research/missed_opportunities_20261203"
MO2 = "/home/autobot/research/missed_opportunities_20261203"
live = []
for l in open("/home/autobot/research/remaining_travel_20261204/snap/records/GBPUSD/trades.jsonl"):
    e = json.loads(l)
    if e["event"] == "closed" and e.get("closed_by") != "owner" and e.get("pips") not in (None, "None") and e["strategy"] in REV:
        live.append(dict(t=P(e["opened_utc"]), direction=e["direction"], p=float(e["pips"])))
rep = [dict(t=P(b["opened"]), direction=b["direction"], p=float(b["pips"])) for b in json.load(open(os.path.join(MO, "out.json"))) if b["strategy"] in REV]
seen = {}
for r in json.load(open(os.path.join(MO2, "refused_simulated.json"))):
    if any("trading hours" in g for g in r["gates"]) or r["strategy"] not in REV: continue
    seen.setdefault((r["strategy"], r["direction"], r["entry"], r["closed"]), r)
ref = [dict(t=P(r["time"]), direction=r["direction"], p=float(r["pips"])) for r in seen.values()]
for tf in TFS:
    m = TFS[tf]
    for kind in ("setup9", "cd13"):
        ks = {D: sorted(P(e["known"]) for e in EV[tf] if e["kind"] == kind and e["D"] == D) for D in ("up", "down")}
        parts = []
        for name, book in (("live", live), ("replay", rep), ("refused", ref)):
            w, wo = [], []
            for x in sorted(book, key=lambda x: x["t"]):
                D = "down" if x["direction"] == "buy" else "up"         # a BUY fades a down move
                v = ks[D]
                (w if bisect.bisect_right(v, x["t"]) > bisect.bisect_left(v, x["t"] - timedelta(minutes=4 * m)) else wo).append(x["p"])
            sw, so = stats(w), stats(wo)
            parts.append(f"{name}: with n{sw['n']} {sw['net']:+.1f} WR {sw['wr']}% / without n{so['n']} {so['net']:+.1f} WR {so['wr']}%")
        say(f"  {tf:<3} {kind:<7} " + " | ".join(parts))
open(os.path.join(R, "td_trades_output.txt"), "w").write("\n".join(OUT) + "\n")
print("\n".join(OUT))
