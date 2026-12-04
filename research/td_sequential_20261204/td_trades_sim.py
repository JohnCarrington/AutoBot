"""td_trades.py's loader and sim(), importable without running the study."""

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


