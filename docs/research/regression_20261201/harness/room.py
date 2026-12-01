"""Travel room at entry for every live trade 23 Nov - 1 Dec (read-only; 695cfed code in sandbox A; guard on).
Measured from the EXECUTABLE entry (IG open price) in the trade's direction:
  stp_room    to the near edge of the nearest live OPPOSING STP opportunity zone ahead (reconstructed state at the
              open time, stpstate.py); <= 0 means the fill was inside/past that zone; None = no opposing zone ahead
  lvl_room    to the nearest IMPORTANT level of the bot's level map (levels.current.build at the open time) ahead
  any_room    to the nearest level of any kind ahead (> 0.5 pip)
"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sb = os.path.join(HERE, "sb", "A_695cfed_now")
os.environ["REGR_SANDBOX"] = sb; sys.path.insert(0, HERE); import guard  # noqa
sys.path.insert(0, os.path.join(sb, "code")); os.chdir(os.path.join(sb, "code"))
os.environ["AUTOBOT_ENV_FILE"] = os.path.join(sb, "switches.env")
from decimal import Decimal as D
from config.settings_loader import load_settings
from prices.store import CandleStore
from levels.current import build
import stpstate
s = load_settings(os.path.join(sb, "code/config/settings.toml"), switches_from=os.path.join(sb, "switches.env")).for_pair("GBPUSD")
store = CandleStore(s.candles.folder, s.candles.compress_after_days)
T = json.load(open(os.path.join(HERE, "trades_2311_0112.json")))
out = []
for t in T:
    at = stpstate.P(t["opened_utc"]); buy = t["direction"] == "buy"
    trig = D(t["entry_price"]); fill = trig if (buy and os.environ.get("BASIS") == "bid") else D(t.get("open_price") or t["entry_price"])
    ahead = (lambda p: p - fill) if buy else (lambda p: fill - p)
    st = stpstate.state_at(at)
    opp = []
    for o in st["opportunities"]:
        if o["trade"] == ("BUY" if buy else "SELL") or o["status"] not in ("WAITING", "ACTIVE"):
            continue
        lo, hi = D(o["entry_zone"]["low"]), D(o["entry_zone"]["high"])
        near, far = (lo, hi) if buy else (hi, lo)
        if ahead(far) <= 0:            # wholly behind the fill
            continue
        opp.append((ahead(near), o["id"][-7:], f"{lo}-{hi}", o["status"]))
    opp.sort()
    lv = build(s, store, at)
    lvls = [(ahead(D(l.price)), l.type, str(l.price), l.important) for l in lv.levels if ahead(D(l.price)) > D("0.5")]
    lvls.sort()
    imp = [x for x in lvls if x[3]]
    tp = t.get("take_profit_pips"); stop = t.get("stop_pips")
    out.append({"opened": t["opened_utc"], "strategy": t["strategy"], "direction": t["direction"],
                "closed_by": t.get("closed_by"), "pips": t.get("pips"), "best": t.get("best_pips"),
                "fill": str(fill), "trigger": str(trig), "stop": stop, "tp": tp, "state": t.get("market_state"),
                "stp_room": float(opp[0][0]) if opp else None, "stp_zone": opp[0][1:] if opp else None,
                "lvl_room": float(imp[0][0]) if imp else None, "lvl": imp[0][1:3] if imp else None,
                "any_room": float(lvls[0][0]) if lvls else None, "any": lvls[0][1:3] if lvls else None})
json.dump(out, open(os.path.join(HERE, "room_" + os.environ.get("BASIS", "exec") + ".json"), "w"), indent=1)
for r in out:
    print(r["opened"][5:16], r["strategy"][:16].ljust(16), r["direction"][:4], r["fill"], str(r["pips"]).rjust(6), (r["closed_by"] or "open")[:5],
          "| STP", "-" if r["stp_room"] is None else f"{r['stp_room']:+6.1f} {r['stp_zone']}",
          "| imp", "-" if r["lvl_room"] is None else f"{r['lvl_room']:5.1f} {r['lvl']}",
          "| any", "-" if r["any_room"] is None else f"{r['any_room']:5.1f} {r['any'][0]}")
