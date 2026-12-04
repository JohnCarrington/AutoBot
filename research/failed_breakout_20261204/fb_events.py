"""Research 7, part A: breakouts of the bot's structural levels and what became of them, GBPUSD 2024 - 3 Dec 2026.
Read only. Every threshold is one of the bot's own settings:
  * ZONE 3 pips: [rejection] near_level_within_pips (a level is a zone of +-3 pips; session_sweep.beyond_pips is 3 too);
  * MERGE 5 pips: [levels] line_up_within_pips (levels this close are one zone);
  * AWAY 20 pips: [levels] turning_min_move_pips (the bot's "price clearly moved away" from a level);
  * horizon 24 h, as in Research 6.
LEVELS (the bot's own definitions, chart = sell price, docs/LEVELS.md):
  TURN   hourly turning highs / lows: above (below) the 3 hourly candles before, not below (above) the 3 after, and a
         20-pip move away within 6 hourly candles; known when both are true; listed for 2 weeks (levels.turning_*);
  PDHL   the previous day's high / low (the bot's daily candle, midnight to midnight UK), for the UK day;
  ASIA   the Asian high / low, 00:00-07:00 UK, from 07:00 for the UK day (session sweep / Asian range breakout);
  LON    the London high / low, 07:00-12:00 UK, from 12:00 for the UK day (session sweep);
  R2S2   the daily R2 (highs) and S2 (lows) and RN00 the round 00 numbers (both sides): the level reversal's levels,
         reported apart as reference levels.
A level is ARMED once a 5-minute close is on its inner side (below a high's zone top, above a low's zone bottom).
BREAKOUT: a 5-minute CLOSE beyond the zone (above L+3 for a high) while armed. A wick beyond with no close beyond is a
PROBE (a sweep), not a breakout. While a breakout is unresolved, a breakout of another level within MERGE on the same
side is the same zone (merged into the first).
OUTCOME, from the candle after the breakout, within 24 h:
  SUSTAINED  price reaches L+20 (clearly moved away) before any 5-minute close back below L-3;
  FAILED     a 5-minute close back below L-3 (through the whole zone: the level reclaimed) before L+20. Closes back
             inside the zone (L-3..L+3) are retests, not failures;
  UNRESOLVED neither.
After SUSTAINED the level is used up; after FAILED or UNRESOLVED it re-arms (a later break is a re-break).
Writes events.json and probes count."""
import json, os, sys, bisect
from datetime import timedelta
from zoneinfo import ZoneInfo
sys.path.insert(0, "/home/autobot/research/trend_exhaustion_20261204")
from common import load, states, ukh
import data

R = os.path.dirname(os.path.abspath(__file__))
UK = ZoneInfo("Europe/London")
ZONE, MERGE, AWAY = 3.0, 5.0, 20.0
c5, T, e100, rsi, H, HT = load()
S = states(); ST = [s["t"] for s in S]
d1 = data.read("1d")
N = len(c5)
ukday = [c["t"].astimezone(UK).date() for c in c5]
print(len(c5), "candles", flush=True)

# ---------------------------------------------------------------- levels: (family, side, price, active_from, active_until)
L = []
for i in range(3, len(H) - 6):
    h = H[i]
    if all(h["h"] > H[j]["h"] for j in range(i - 3, i)) and all(h["h"] >= H[j]["h"] for j in range(i + 1, i + 4)):
        mv = next((j for j in range(i + 1, i + 7) if H[j]["l"] <= h["h"] - AWAY), None)
        if mv is not None:
            k = max(i + 3, mv)
            L.append(("TURN", "high", h["h"], H[k]["t"] + timedelta(hours=1), h["t"] + timedelta(days=14)))
    if all(h["l"] < H[j]["l"] for j in range(i - 3, i)) and all(h["l"] <= H[j]["l"] for j in range(i + 1, i + 4)):
        mv = next((j for j in range(i + 1, i + 7) if H[j]["h"] >= h["l"] + AWAY), None)
        if mv is not None:
            k = max(i + 3, mv)
            L.append(("TURN", "low", h["l"], H[k]["t"] + timedelta(hours=1), h["t"] + timedelta(days=14)))
# days: first and last candle index of each UK day
days = {}
for i, d in enumerate(ukday):
    days.setdefault(d, [i, i])[1] = i
dkeys = sorted(days)
prev = None
for d in d1:
    day = d["t"].astimezone(UK).date()
    if prev is not None and day in days:
        a, b = days[day]
        L.append(("PDHL", "high", prev["sh"], c5[a]["t"], c5[b]["e"]))
        L.append(("PDHL", "low", prev["sl"], c5[a]["t"], c5[b]["e"]))
        p = (prev["sh"] + prev["sl"] + prev["sc"]) / 3
        L.append(("R2S2", "high", p + (prev["sh"] - prev["sl"]), c5[a]["t"], c5[b]["e"]))
        L.append(("R2S2", "low", p - (prev["sh"] - prev["sl"]), c5[a]["t"], c5[b]["e"]))
    if d["parts"]: prev = d
for day in dkeys:
    a, b = days[day]
    for fam, f, u in (("ASIA", 0, 7), ("LON", 7, 12)):
        seg = [c5[i] for i in range(a, b + 1) if f <= ukh(c5[i]["t"]) < u]
        if len(seg) < (u - f) * 12 * 0.8: continue
        start = seg[-1]["e"]
        L.append((fam, "high", max(c["sh"] for c in seg), start, c5[b]["e"]))
        L.append((fam, "low", min(c["sl"] for c in seg), start, c5[b]["e"]))
for day in dkeys:
    a, b = days[day]
    seg = c5[a:b + 1]
    lo, hi = min(c["sl"] for c in seg), max(c["sh"] for c in seg)
    for r in range(int(lo // 100) * 100 - 100, int(hi // 100) * 100 + 200, 100):
        for side in ("high", "low"):
            L.append(("RN00", side, float(r), c5[a]["t"], c5[b]["e"]))
# CONTROL: every structural level shifted 15-35 pips up or down (seeded), same window and rules: breakouts of prices
# that are NOT structural levels, to show what the same rules give without structure
import random
rnd = random.Random(7)
for fam, side, px, a_t, b_t in [x for x in L if x[0] in ("TURN", "PDHL", "ASIA", "LON")]:
    off = rnd.uniform(15, 35) * rnd.choice((-1, 1))
    L.append(("SHAM", side, px + off, a_t, b_t))
print(len(L), "levels", flush=True)

# ---------------------------------------------------------------- scan
def state_at(t):
    k = bisect.bisect_right(ST, t) - 1
    return (S[k]["state"], S[k]["direction"]) if k >= 0 else ("?", "?")


events = []; probes = {f: 0 for f in ("TURN", "PDHL", "ASIA", "LON", "R2S2", "RN00", "SHAM")}
for fam, side, px, a_t, b_t in L:
    sg = 1 if side == "high" else -1
    i = bisect.bisect_left(T, a_t); iend = bisect.bisect_left(T, b_t)
    armed = False; nbreak = 0; touches = 0; last_touch = None; last_probe = None
    while i < min(iend, N):
        c = c5[i]
        beyond_close = (c["sc"] - px) * sg > ZONE
        if not armed:
            if not beyond_close: armed = True
            i += 1; continue
        # touches of the zone (approaches), debounced 1 hour
        if (c["sh"] - px if sg == 1 else px - c["sl"]) >= -ZONE:
            if last_touch is None or c["t"] - last_touch > timedelta(hours=1): touches += 1
            last_touch = c["t"]
        if not beyond_close:
            if (c["sh"] - px if sg == 1 else px - c["sl"]) > ZONE and (last_probe is None or c["t"] - last_probe > timedelta(hours=1)):
                probes[fam] += 1; last_probe = c["t"]
            i += 1; continue
        # breakout at candle i: resolve
        b = i; ext = 0.0; res = "UNRESOLVED"; j_res = None; t_end = c["t"] + timedelta(hours=24)
        furthest = c["sh"] if sg == 1 else c["sl"]
        ext = (furthest - px) * sg
        hour_close_beyond = None
        j = i + 1
        while j < N and c5[j]["t"] < t_end:
            cj = c5[j]
            far = (cj["sh"] - px) * sg if sg == 1 else (px - cj["sl"])
            if far >= AWAY: res = "SUSTAINED"; j_res = j; break
            if (cj["sc"] - px) * sg < -ZONE: res = "FAILED"; j_res = j; break
            ext = max(ext, far); furthest = max(furthest, cj["sh"]) if sg == 1 else min(furthest, cj["sl"])
            j += 1
        # hourly close of the breakout candle's hour (known at the hour end)
        hk = c["t"].replace(minute=0)
        jh = bisect.bisect_left(T, hk + timedelta(minutes=55))
        if jh < N and c5[jh]["t"] == hk + timedelta(minutes=55):
            hour_close_beyond = (c5[jh]["sc"] - px) * sg > ZONE
        st, sd = state_at(c["t"])
        brk_dir = "up" if sg == 1 else "down"
        dopen = c5[days[ukday[i]][0]]["so"]
        prevday = next((x for x in reversed(d1) if x["t"].astimezone(UK).date() < ukday[i] and x["parts"]), None)
        e = dict(fam=fam, side=side, L=px, i=b, t=c["t"].isoformat(), year=c["t"].year, dir=brk_dir,
                 res=res, j_res=j_res, t_res=c5[j_res]["t"].isoformat() if j_res else None,
                 mins_to_res=round((c5[j_res]["t"] - c["t"]).total_seconds() / 60) if j_res else None,
                 ext=round(ext, 1), furthest=furthest, nbreak=nbreak, touches=touches,
                 close_beyond=round((c["sc"] - px) * sg, 1), body=round((c["sc"] - c["so"]) * sg, 1),
                 rng=round(c["sh"] - c["sl"], 1), approach60=round((c["sc"] - c5[max(0, i - 12)]["sc"]) * sg, 1),
                 uk=round(ukh(c["t"]), 2), state=st, state_dir=sd,
                 with_trend=(st in ("emerging trend", "trend") and sd == brk_dir),
                 against_trend=(st in ("emerging trend", "trend") and sd not in (brk_dir, "none")),
                 with_day=((c["sc"] - dopen) * sg > 0), prev_range=round(prevday["sh"] - prevday["sl"], 1) if prevday else None,
                 age_h=round((c["t"] - a_t).total_seconds() / 3600, 1), spread=round(c["bc"] - c["sc"], 1) if "bc" in c else None,
                 hour_close_beyond=hour_close_beyond,
                 e100_side=(e100[i] is not None and (c["sc"] - e100[i]) * sg > 0), merged=[])
        events.append(e)
        nbreak += 1
        if res == "SUSTAINED": break
        i = (j_res + 1) if j_res else j
        armed = False
events.sort(key=lambda e: (e["i"], ("TURN", "PDHL", "ASIA", "LON", "R2S2", "RN00", "SHAM").index(e["fam"])))
kept = []
for e in events:
    host = next((k for k in reversed(kept) if k["side"] == e["side"] and (k["fam"] == "SHAM") == (e["fam"] == "SHAM") and abs(k["L"] - e["L"]) <= MERGE
                 and k["i"] <= e["i"] <= (k["j_res"] or k["i"] + 288)), None)
    if host is not None: host["merged"].append(e["fam"])
    else: kept.append(e)
events = kept
json.dump(dict(events=events, probes=probes), open(os.path.join(R, "events.json"), "w"), default=str)
import collections
print(len(events), "breakout events", collections.Counter((e["fam"], e["res"]) for e in events), probes)
