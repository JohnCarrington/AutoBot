"""Part B: what happens after a rejection at a daily pivot level (2024-01 .. 2026-12-03, 5m sell prices).
2024-25 are vendor prices close to IG's; 2026 vendor until 22 Mar, IG's mid from 23 Mar; from 25 Oct the bot's own store.
Event (described for an approach upwards; mirrored for downwards):
  touch     : first 5m candle of the day whose high comes within 3 pips of a level L (P, R1-3, S1-3, PDH, PDL)
              from below, after an approach: the lowest low of the previous 24 candles (2 h) is >= 20 pips below L
  rejection : within 12 candles of the touch, a 5m close >= 8 pips below the running high H since the touch, with
              price never more than 10 pips beyond L before it (otherwise it was a breakout, not a rejection)
  outcome   : from the rejection close, first within 4 h (48 candles):
              CONTINUATION (temporary rejection) = price exceeds H by >= 5 pips
              REVERSAL = price falls max(20, 0.618 x approach) below H
              STALL = neither
"""
import collections, json, math, sys
from datetime import timedelta
from common import *

c5 = load_5m([f"{ROOT}/research/candles_ig161/GBPUSD/5m", f"{ROOT}/research/candles_ig161_2026/GBPUSD/5m", f"{ROOT}/candles/GBPUSD/5m"])
T = list(c5); O = [c5[t] for t in T]; N = len(T)
daily = daily_from_5m(c5); piv = pivot_table(daily)

def ema(vals, n):
    k = 2 / (n + 1); out = []; e = None
    for v in vals:
        e = v if e is None else e + k * (v - e); out.append(e)
    return out
closes = [x[3] for x in O]
e21 = ema(closes, 21); e100 = ema(closes, 100)
# hourly closes (UTC hour) and their 50 EMA, known at the end of each hour
hours = {}
for i, t in enumerate(T): hours[t.replace(minute=0)] = closes[i]
hk = sorted(hours); h50 = dict(zip(hk, ema([hours[k] for k in hk], 50)))
hidx = {k: j for j, k in enumerate(hk)}

def h_context(t):
    """last finished hour's 50 EMA slope over 6 hours and price side."""
    k = t.replace(minute=0) - timedelta(hours=1)
    j = hidx.get(k)
    if j is None or j < 6: return None
    slope = h50[hk[j]] - h50[hk[j - 6]]
    return slope, hours[hk[j]] - h50[hk[j]]

def session(t):
    h = t.hour
    return "Asia" if h < 7 else "London" if h < 12 else "NewYork" if h < 17 else "late"

def swing_low_before(i0, i1, d):
    """the last 5m swing point (2 candles each side) against direction d between i0 and i1 (exclusive of the last 2)."""
    best = None
    for j in range(i0 + 2, i1 - 1):
        if d > 0:
            v = O[j][2]
            if all(v <= O[k][2] for k in (j - 2, j - 1, j + 1, j + 2)): best = v
        else:
            v = O[j][1]
            if all(v >= O[k][1] for k in (j - 2, j - 1, j + 1, j + 2)): best = v
    return best

events = []
day_start = {}
for i, t in enumerate(T):
    day_start.setdefault(t.date(), i)
for day, levels in piv.items():
    if day not in day_start: continue
    i0 = day_start[day]
    used = {}
    i = i0
    while i < N and T[i].date() == day:
        if i < 24: i += 1; continue
        o, h, l, c = O[i]
        for name, L in levels.items():
            for d in (1, -1):
                key = (name, d)
                if key in used and i - used[key][0] < 24: continue
                ext = h if d > 0 else l
                if d * (ext - L) < -3: continue                     # not touched
                prev = O[i - 24:i]
                lo = min(x[2] for x in prev) if d > 0 else max(x[1] for x in prev)
                approach = d * (L - lo)
                if approach < 20: continue
                if any(d * ((x[1] if d > 0 else x[2]) - L) >= -3 for x in O[i - 6:i]): continue  # already at the level
                test_no = used.get(key, (0, 0))[1] + 1
                used[key] = (i, test_no)
                # rejection search
                H = ext; rej = None
                for j in range(i, min(i + 13, N)):
                    if T[j].date() != day and j > i: break
                    H = max(H, O[j][1]) if d > 0 else min(H, O[j][2])
                    if d * (H - L) > 10: break                          # broke through first
                    if d * (H - O[j][3]) >= 8: rej = j; break
                if rej is None: continue
                # approach low index
                seg = range(i - 24, i)
                ilo = min(seg, key=lambda k: O[k][2]) if d > 0 else max(seg, key=lambda k: O[k][1])
                appr = d * (H - (O[ilo][2] if d > 0 else O[ilo][1]))
                rev_dist = max(20, 0.618 * appr)
                out = "STALL"; when = None; mfe_against = 0
                for k in range(rej + 1, min(rej + 49, N)):
                    hi, lo2 = O[k][1], O[k][2]
                    up = hi if d > 0 else lo2; dn = lo2 if d > 0 else hi
                    c_hit = d * (up - H) >= 5; r_hit = d * (H - dn) >= rev_dist
                    if c_hit and r_hit: out = "BOTH"; when = k; break
                    if c_hit: out = "CONTINUATION"; when = k; break
                    if r_hit: out = "REVERSAL"; when = k; break
                # a 12-pip-stop reversal trade at the rejection close: stop 12 beyond, which comes first, -12 or +12
                entry = O[rej][3]; tr = "open"
                for k in range(rej + 1, min(rej + 49, N)):
                    hi, lo2 = O[k][1], O[k][2]
                    adverse = d * ((hi if d > 0 else lo2) - entry) >= 12; fav = d * (entry - (lo2 if d > 0 else hi)) >= 12
                    if adverse: tr = "stop first"; break
                    if fav: tr = "+12 first"; break
                sym = {}
                for dist in (12, 20):
                    sym[dist] = "open"
                    for k in range(rej + 1, min(rej + 49, N)):
                        hi, lo2 = O[k][1], O[k][2]
                        if d * ((hi if d > 0 else lo2) - entry) >= dist: sym[dist] = "continued"; break
                        if d * (entry - (lo2 if d > 0 else hi)) >= dist: sym[dist] = "reversed"; break
                hc = h_context(T[rej])
                sw = swing_low_before(ilo, rej, d)
                ev = dict(test_no=test_no, t=str(T[rej])[:16], touch=str(T[i])[:16], level=name, L=round(L, 1), dir="up" if d > 0 else "down",
                          approach=round(appr, 1), approach_min=(rej - ilo) * 5, pull=round(d * (H - O[rej][3]), 1),
                          pull_frac=round(d * (H - O[rej][3]) / appr, 2), beyond=round(d * (H - L), 1),
                          ema100_side=round(d * (O[rej][3] - e100[rej]), 1), ema21_side=round(d * (O[rej][3] - e21[rej]), 1),
                          h1_slope_with=None if hc is None else round(d * hc[0], 1), h1_side_with=None if hc is None else round(d * hc[1], 1),
                          broke_swing=None if sw is None else d * (O[rej][3] - sw) < 0, session=session(T[rej]),
                          crossed_today=any(d * ((x[1] if d < 0 else x[2]) - L) > 0 if False else ((x[1] >= L >= x[2])) for x in O[i0:ilo]),
                          rej_body=round(abs(O[rej][3] - O[rej][0]), 1), outcome=out, trade12=tr, sym20=sym[20],
                          minutes_to=None if when is None else (when - rej) * 5)
                events.append(ev)
        i += 1
json.dump(events, open("level_events.json", "w"), indent=0)
print(len(events), "events", events[0]["t"], events[-1]["t"])
