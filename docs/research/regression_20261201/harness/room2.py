"""Structural room research (read-only; offline). Every live trade 18 Nov - 1 Dec 2026, against STP's opportunities as
production had them at the open (stpstate.py, rebuilt from production's own journal).

Price basis (consistent): everything on the BID, the series STP builds its zones from.
  * entry: a SELL's fill is a bid; a BUY's bid at entry is taken from the trade's own record ("bid X, offer Y" when the
    live price reached it), else the strategy's trigger price (a bid-side price);
  * room: bid-to-bid distance from the entry to the near edge of the nearest live (WAITING/ACTIVE) opposing zone ahead;
  * profit available at that edge = room - spread at entry (a buy enters at the offer, a sell exits at the offer).
Coverage: before 25 Nov 09:15 UTC STP tracked SELL opportunities only, so a SELL trade then has NO evidence of opposing
(BUY) zones ("one-sided"); from then both directions are tracked ("two-sided").
Classes (first that applies):
  INSIDE      entry inside a live opposing zone, or past its far edge but short of its own break price (S4 a/b-like)
  PAST-UNCONFIRMED  entry past an opposing zone STP still holds ACTIVE (no confirmed break: S4 b-like)
  BEYOND      entry at/past an opposing zone STP holds BROKEN in the trade's direction (S6-like), nothing INSIDE
  APPROACH    a live opposing zone ahead within the trade's take-profit distance (NEAR: within 3 pips, STP's own NEAR)
  REVERSAL    reversal-family strategy whose entry is at a live agreeing zone (rejection from structure), no opposing
              zone within its target
  CONTINUE    trend/breakout family, no opposing zone within its target
  CLEAR       reversal family, no agreeing zone, no opposing zone within its target
  NO-EVIDENCE one-sided coverage and a SELL trade (opposing zones not tracked)
MFE: the trade manager's own best pips (tick + IG candle based) where recorded, else IG 5-minute candles."""
import os, re, sys, json, csv, glob
from decimal import Decimal as D
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import stpstate
REV = {"Bollinger bounce", "Bollinger bounce 5m", "level reversal", "session sweep", "New York open reversal", "range trade"}
TWO_SIDED_FROM = stpstate.P("2026-11-25T09:15:00Z")
rows = [json.loads(l) for l in open("/opt/autobot/data/records/GBPUSD/trades.jsonl")]
T = {}
for r in rows:
    ref = r["reference"]
    if r["event"] == "opened":
        T.setdefault(ref, {}).update(r)
    elif r["event"] == "closed":
        T.setdefault(ref, {}).update({k: v for k, v in r.items() if k != "event"}); T[ref]["closed"] = True
    elif r["event"] == "close corrected":
        T[ref].update({k: r[k] for k in ("close_price", "pips", "gbp", "closed_utc") if k in r})
trades = sorted((t for t in T.values() if "2026-11-18" <= t.get("opened_utc", "") < "2026-12-02"), key=lambda t: t["opened_utc"])
SRC = os.environ.get("ROOM_SOURCE")          # a replay output instead of the live record (hypothetical outcomes)
if SRC:
    trades = []
    for f in SRC.split(","):
        for x in json.load(open(os.path.join(HERE, f))):
            if x["idea_time"] < "2026-11-25T09:15" or x["pips"] is None:
                continue
            tpm = {"slow grind": 20, "EMA pullback": 30, "breakout": 50, "level reversal": 20}.get(x["strategy"], 100)
            trades.append({"opened_utc": x["idea_time"][:19].replace("+00:00", "") + "Z", "strategy": x["strategy"], "direction": x["direction"],
                           "entry_price": x["entry"], "open_price": x["entry"], "closed_by": "replay", "pips": x["pips"],
                           "take_profit_pips": tpm, "stop_pips": x["stop_pips"], "best_pips": None if x["best"] in (None, "", "None") else x["best"], "closed": True,
                           "closed_utc": x["closed"], "steps": []})
    trades.sort(key=lambda t: t["opened_utc"])
C = {}
for f in glob.glob("/opt/autobot/data/candles/GBPUSD/5m/2026-11-1[8-9].csv") + glob.glob("/opt/autobot/data/candles/GBPUSD/5m/2026-11-[23]*.csv") + glob.glob("/opt/autobot/data/candles/GBPUSD/5m/2026-12-01.csv"):
    for r in csv.DictReader(open(f)):
        C[r["start_utc"]] = r
keys = sorted(C)
out = []
for t in trades:
    at = stpstate.P(t["opened_utc"]); buy = t["direction"] == "buy"; want = "BUY" if buy else "SELL"
    fill = D(t.get("open_price") or t["entry_price"])
    m = None
    for s in t.get("steps") or []:
        m = re.search(r"bid ([\d.]+), offer ([\d.]+)", s) or m
    bid = D(m[1]) if m else (fill if not buy else D(t["entry_price"]))
    spread = (D(m[2]) - D(m[1])) if m else None
    entry = fill if not buy else bid
    ahead = (lambda p: p - entry) if buy else (lambda p: entry - p)
    st = stpstate.state_at(at)
    inside, beyond, opp_ahead, agree_at, past_unconf = [], [], [], [], []
    for o in st["opportunities"]:
        lo, hi = D(o["entry_zone"]["low"]), D(o["entry_zone"]["high"])
        near, far = (lo, hi) if buy else (hi, lo)
        zb = o["invalidation"].get("zone_break_close")
        if o["trade"] != want:
            if o["status"] in ("WAITING", "ACTIVE"):
                if ahead(near) > 0:
                    opp_ahead.append((float(ahead(near)), o["id"][-7:], f"{lo}-{hi}", o["status"]))
                elif ahead(far) >= 0 or zb is None or ahead(D(zb)) > 0:
                    inside.append((o["id"][-7:], f"{lo}-{hi}", o["status"]))
                elif o["status"] == "ACTIVE":
                    past_unconf.append((o["id"][-7:], f"{lo}-{hi}"))
            elif o["status"] == "BROKEN" and ahead(far) <= 0:
                beyond.append((o["id"][-7:], f"{lo}-{hi}"))
        elif o["status"] in ("WAITING", "ACTIVE") and lo - 3 <= entry <= hi + 3:
            agree_at.append((o["id"][-7:], f"{lo}-{hi}"))
    opp_ahead.sort()
    tp = float(t.get("take_profit_pips") or 0); stop = float(t.get("stop_pips") or 0)
    two = at >= TWO_SIDED_FROM
    room = opp_ahead[0][0] if opp_ahead else None
    if not two and not buy:
        cls = "NO-EVIDENCE"
    elif inside:
        cls = "INSIDE"
    elif past_unconf and not (room is not None and room <= tp):
        cls = "PAST-UNCONFIRMED"
    elif beyond and not (room is not None and room <= tp):
        cls = "BEYOND"
    elif room is not None and room <= tp:
        cls = "APPROACH-NEAR" if room <= 3 else "APPROACH"
    elif t["strategy"] in REV:
        cls = "REVERSAL" if agree_at else "CLEAR"
    else:
        cls = "CONTINUE"
    best = t.get("best_pips")
    mfe, src = (float(best), "manager") if best not in (None, "") else (None, None)
    if mfe is None and t.get("closed"):
        o_, c_ = at, stpstate.P(t["closed_utc"])
        cs = [C[k] for k in keys if stpstate.P(C[k]["start_utc"]) <= c_ and stpstate.P(C[k]["end_utc"]) > o_]
        if cs:
            mfe = float(max(D(x["sell_high"]) for x in cs) - fill) if buy else float(fill - min(D(x["buy_low"]) for x in cs))
            src = "candles"
    out.append({"opened": t["opened_utc"], "strategy": t["strategy"], "direction": t["direction"], "who": t.get("closed_by") or "open",
                "pips": float(t["pips"]) if t.get("pips") not in (None, "") else None, "tp": tp, "stop": stop,
                "entry_bid": str(entry), "fill": str(fill), "spread": None if spread is None else float(spread),
                "coverage": "two-sided" if two else "one-sided", "class": cls, "room": room,
                "opp": opp_ahead[0][1:] if opp_ahead else None, "inside": inside, "beyond": beyond, "past_unconfirmed": past_unconf, "agree_at": agree_at,
                "mfe": mfe, "mfe_source": src, "how": t.get("how_closed")})
json.dump(out, open(os.path.join(HERE, "room2_replay.json" if SRC else "room2.json"), "w"), indent=1)
print(len(out), "trades")
