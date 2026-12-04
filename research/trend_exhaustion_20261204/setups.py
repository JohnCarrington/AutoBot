"""Research 6, part C (Q6): executable exhaustion / reversal setups built only from existing AutoBot pieces, 2024-2026.
Every rule input is known at the decision; entries 06:00-20:25 UK, the next candle's open at the buy price for a BUY
(sell price for a SELL; IG's real spread in the candles), exits on the closing side, everything closed at 20:30 UK.
A candle reaching both stop and target counts as the stop. Only trend episodes that reached the analyser's "trend"
state (an established trend), both directions.
  FADE       exhaustion alone: at the analyser's trend-end call, enter AGAINST the old trend at once.
  CONFIRMED  reversal confirmation: after the trend-end call, the analyser's FIRST emerging trend the other way the
             same UK day (its own level rejection or breakout), entered at once.
  +STRUCT    CONFIRMED and, at entry, the last finished hourly close is past the last confirmed hourly swing the
             other way (rule 1's swing: 2 candles each side).
  +TIRING    CONFIRMED and rule 3's hourly MACD 35/45/30 test says tiring at entry.
  +BOTH      both.
Stop: 3 pips (the zone allowance) beyond the old trend's extreme X (the structural invalidation of a reversal).
Exits: TP20 (the level reversal's production take profit, 20 pips); STATE (until the analyser leaves the new
direction: consolidation, ranging or the old direction), and 20:30 for both. One trade per episode.
Writes setups_output.txt."""
import json, os, bisect
from datetime import timedelta
from common import load, states, ukh, last_hour_before, stats, fmt, R, ZONE

c5, T, e100, rsi, H, HT = load()
S = states()
E = json.load(open(os.path.join(R, "episodes.json")))["episodes"]
from datetime import datetime
ST = [s["t"] for s in S]
P = datetime.fromisoformat
OUT = []; say = lambda *a: OUT.append(" ".join(str(x) for x in a))


def hourly(t, D_new, since):
    """struct: hourly close past the last swing against the OLD trend; tiring: rule 3 on the OLD trend."""
    from episodes_feats import hourly_feats
    return hourly_feats(t, "down" if D_new == "up" else "up", since)


def sim(i_entry, d_new, X, exit_kind):
    sg = 1 if d_new == "up" else -1
    e = c5[i_entry]
    if ukh(e["t"]) < 6 or ukh(e["t"]) >= 20 + 25 / 60: return None
    entry = e["bo"] if sg == 1 else e["so"]
    stop = X - ZONE if sg == 1 else X + ZONE
    risk = (entry - stop) * sg
    if risk <= 0: return None
    tp = entry + sg * 20 if exit_kind == "TP20" else None
    day = e["t"].astimezone().date()
    for i in range(i_entry, len(c5)):
        c = c5[i]
        lo = c["sl"] if sg == 1 else c["bh"]; hi = c["sh"] if sg == 1 else c["bl"]
        if (lo - stop) * sg <= 0: return dict(p=round(-risk, 1), risk=round(risk, 1), exit="stop", t=c["t"])
        if tp is not None and (hi - tp) * sg >= 0: return dict(p=20.0, risk=round(risk, 1), exit="tp", t=c["t"])
        if ukh(c["t"]) >= 20.5 or (i > i_entry and c["t"] - c5[i - 1]["t"] > timedelta(hours=6)):
            px = c["so"] if sg == 1 else c["bo"]
            return dict(p=round((px - entry) * sg, 1), risk=round(risk, 1), exit="20:30", t=c["t"])
        if exit_kind == "STATE":
            k = bisect.bisect_right(ST, c["t"]) - 1
            if k >= 0 and S[k]["t"] > e["t"] and not (S[k]["state"] in ("emerging trend", "trend") and S[k]["direction"] == d_new):
                px = c5[i + 1]["so"] if sg == 1 else c5[i + 1]["bo"]
                return dict(p=round((px - entry) * sg, 1), risk=round(risk, 1), exit="state", t=c["t"])
    return None


rows = []
for ep in E:
    if not ep["reached_trend"]: continue
    D = ep["D"]; dn = "down" if D == "up" else "up"; X = ep["X"]; tc = P(ep["call"])
    ic = bisect.bisect_left(T, tc)
    # FADE: enter at the next candle after the call
    base = dict(year=tc.year, D_old=D, call=ep["call"], result=ep["result"])
    for ek in ("TP20", "STATE"):
        r = sim(ic + 1, dn, X, ek)
        if r: rows.append(dict(base, setup="FADE", exit_kind=ek, **r))
    # STRUCT-ENTRY: the first finished hourly close past the last confirmed hourly swing against the old trend, the same
    # UK day after the call, provided the old extreme has not been exceeded first
    from episodes_feats import hourly_feats as _hf
    h = tc.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    while h.astimezone().date() == tc.astimezone().date() and ukh(h) < 20.4:
        i_h = bisect.bisect_left(T, h)
        if i_h >= len(c5): break
        if any((c["sh"] > X + ZONE) if D == "up" else (c["sl"] < X - ZONE) for c in c5[ic:i_h]): break
        if _hf(h, D, P(ep["start"]))["struct_break"]:
            for ek in ("TP20", "STATE"):
                r = sim(i_h, dn, X, ek)
                if r: rows.append(dict(base, setup="STRUCT-ENTRY", exit_kind=ek, **r))
            break
        h += timedelta(hours=1)
    # CONFIRMED: the first emerging trend the other way, same UK day, after the call (including the call itself)
    k = bisect.bisect_left(ST, tc)
    conf = None
    while k < len(S) and S[k]["t"].astimezone().date() == tc.astimezone().date():
        s = S[k]
        if s["state"] in ("emerging trend", "trend") and s["direction"] == D: break        # the old trend came back first
        if s["state"] in ("emerging trend", "trend") and s["direction"] == dn: conf = s; break
        k += 1
    if conf is None: continue
    # X may have been exceeded between the call and the confirmation: then the reversal is invalid (old trend went on)
    i_conf = bisect.bisect_left(T, conf["t"])
    seg = c5[ic:i_conf + 1]
    if any((c["sh"] > X + ZONE) if D == "up" else (c["sl"] < X - ZONE) for c in seg): continue
    hf = hourly(c5[i_conf]["e"], dn, P(ep["start"]))
    for ek in ("TP20", "STATE"):
        r = sim(i_conf + 1, dn, X, ek)
        if not r: continue
        rows.append(dict(base, setup="CONFIRMED", exit_kind=ek, struct=hf["struct_break"], tiring=hf["tiring"], **r))

say("Q6 setups, trend episodes that reached 'trend', 2024 - 3 Dec 2026 (exits: TP20 / STATE; all closed by 20:30 UK)")
for setup, filt in (("FADE", lambda r: True), ("CONFIRMED", lambda r: True), ("CONFIRMED +STRUCT", lambda r: r.get("struct")),
                    ("CONFIRMED +TIRING", lambda r: r.get("tiring")), ("CONFIRMED +BOTH", lambda r: r.get("struct") and r.get("tiring")),
                    ("CONFIRMED, neither", lambda r: not r.get("struct") and not r.get("tiring")), ("STRUCT-ENTRY", lambda r: True)):
    name = setup.split()[0]
    for ek in ("TP20", "STATE"):
        q = sorted([r for r in rows if r["setup"] == name and r["exit_kind"] == ek and filt(r)], key=lambda r: r["t"])
        if not q: continue
        rk = sorted(r["risk"] for r in q)
        say(f"  {setup:<20} {ek:<5} {fmt(stats([r['p'] for r in q]))}  median risk {rk[len(rk)//2]}")
        for y in (2024, 2025, 2026):
            qy = [r for r in q if r["year"] == y]
            if qy: say(f"        {y}: {fmt(stats([r['p'] for r in qy]))}")
        for D in ("up", "down"):
            qd = [r for r in q if r["D_old"] == D]
            say(f"        after a trend {D:<4} ({'SELL' if D == 'up' else 'BUY'}s): {fmt(stats([r['p'] for r in qd]))}")
open(os.path.join(R, "setups_output.txt"), "w").write("\n".join(OUT) + "\n")
json.dump(rows, open(os.path.join(R, "setups.json"), "w"), default=str)
print("\n".join(OUT))
