"""Research 5, part 1: statistical price progression (no trading). For every weekday with a previous daily candle:
  * the day's side: the 00:00 UK open (first 5-minute sell open) at or above the daily pivot P = an "above" day
    (the owner's BUY day), below = a "below" day (SELL day);
  * hypothesis setups: on above days, BUY after a pullback to S1 or S2; on below days, SELL after a rally to R1 or R2;
  * control setups: the same touches on the other days (BUY at S1/S2 on below days, SELL at R1/R2 on above days), so
    the effect of the open's side can be seen.
A level is a zone: a touch is the chart (sell) price coming within 3 pips of it ([rejection] near_level_within_pips,
the bot's touch allowance) between 00:00 and 20:30 UK. Overshoot = how far beyond the level price went afterwards.
Near misses (closest approach 3-10 pips without touching) are counted separately. Progression after the first touch
is measured on the chart price until 20:30 UK and until the day's end (00:00 UK). Writes progression.json."""
import json, os
from datetime import timedelta
from zoneinfo import ZoneInfo
import data

R = os.path.dirname(os.path.abspath(__file__))
UK = ZoneInfo("Europe/London")
NEAR = 3.0
c5 = data.read("5m")
d1 = data.read("1d")
print(len(c5), "5m candles;", len(d1), "daily", c5[0]["t"], c5[-1]["t"])

# index 5m candles by UK date
byday = {}
for c in c5:
    byday.setdefault(c["t"].astimezone(UK).date(), []).append(c)

LADDER_BUY = ["S3", "S2", "S1", "P", "R1", "R2", "R3"]


def ukhm(t):
    x = t.astimezone(UK)
    return x.hour + x.minute / 60


rows = []
prev = None
for d in d1:
    day = d["t"].astimezone(UK).date()
    if prev is None or prev["parts"] == 0:
        prev = d if d["parts"] else prev
        continue
    if day.weekday() >= 5:            # Saturday never; Sunday short candle: kept as Monday's previous day only
        prev = d if d["parts"] else prev
        continue
    cs = byday.get(day, [])
    if len(cs) < 200:                 # incomplete day (missing data): skipped
        prev = d if d["parts"] else prev
        continue
    pv = data.pivots(prev)
    opn = cs[0]["so"]
    side = "above" if opn >= pv["P"] else "below"
    rng = prev["sh"] - prev["sl"]
    for direction in ("buy", "sell"):
        for lv in (("S1", "S2") if direction == "buy" else ("R1", "R2")):
            L = pv[lv]
            sgn = 1 if direction == "buy" else -1        # favourable direction
            window = [c for c in cs if ukhm(c["t"]) < 20.5]
            touch = None
            closest = None
            for i, c in enumerate(window):
                ext = c["sl"] if direction == "buy" else c["sh"]          # the extreme towards the level
                dist = (ext - L) * sgn                                    # >0: not yet at the level
                closest = dist if closest is None else min(closest, dist)
                if dist <= NEAR:
                    touch = i
                    break
            row = dict(day=str(day), year=day.year, wd=day.weekday(), side=side, direction=direction, level=lv,
                       aligned=(side == "above") == (direction == "buy"), level_price=round(L, 1),
                       open=opn, open_from_P=round((opn - pv["P"]), 1), prev_range=round(rng, 1),
                       touched=touch is not None, closest=round(closest, 1) if closest is not None else None)
            if touch is not None:
                tc = window[touch]
                row["touch_time"] = tc["t"].isoformat()
                row["touch_uk"] = round(ukhm(tc["t"]), 2)
                # approach: pips moved towards the level in the 60 minutes before the touch
                j0 = max(0, touch - 12)
                row["approach_60"] = round((window[j0]["so"] - (tc["sl"] if direction == "buy" else tc["sh"])) * sgn, 1)
                after = [c for c in cs if c["t"] >= tc["t"]]
                targets = (["S1", "P", "R1", "R2", "R3"] if lv == "S2" else ["P", "R1", "R2", "R3"]) if direction == "buy" else \
                          (["R1", "P", "S1", "S2", "S3"] if lv == "R2" else ["P", "S1", "S2", "S3"])
                nxt = {"S1": "S2", "S2": "S3", "R1": "R2", "R2": "R3"}[lv]
                worst = 0.0
                hit = {}
                mae_before = {}
                rejected_close = None
                hourly_close_beyond = False
                next_level_hit = None
                for k, c in enumerate(after):
                    lowx = c["sl"] if direction == "buy" else c["sh"]
                    highx = c["sh"] if direction == "buy" else c["sl"]
                    worst = max(worst, (L - lowx) * sgn)                 # overshoot beyond the level
                    if next_level_hit is None and (lowx - pv[nxt]) * sgn <= 0:
                        next_level_hit = c["t"]
                    if rejected_close is None and (c["sc"] - L) * sgn > 0 and k >= 0:
                        rejected_close = k
                    if c["t"].minute == 55 and (c["sc"] - L) * sgn < 0:   # an hourly close beyond the level
                        hourly_close_beyond = True
                    for tg in targets:
                        if tg not in hit and (highx - pv[tg]) * sgn >= 0:
                            hit[tg] = c["t"]
                            mae_before[tg] = round(worst, 1)
                fav = [((c["sh"] - L) if direction == "buy" else (L - c["sl"])) for c in after if ukhm(c["t"]) < 20.5]
                row["overshoot_day"] = round(worst, 1)
                row["mfe_to_2030"] = round(max(fav), 1) if fav else None
                row["next_level_hit"] = next_level_hit.isoformat() if next_level_hit else None
                row["closed_back_in_5m"] = rejected_close
                row["hourly_close_beyond"] = hourly_close_beyond
                for tg in targets:
                    t = hit.get(tg)
                    row[f"hit_{tg}"] = t.isoformat() if t else None
                    row[f"hit_{tg}_by2030"] = bool(t and ukhm(t) < 20.5)
                    row[f"min_{tg}"] = round((t - tc["t"]).total_seconds() / 60) if t else None
                    row[f"mae_{tg}"] = mae_before.get(tg)
                row["dist"] = {tg: round((pv[tg] - L) * sgn, 1) for tg in targets}
            rows.append(row)
    prev = d if d["parts"] else prev

json.dump(rows, open(os.path.join(R, "progression.json"), "w"), indent=0)
print(len(rows), "setup-days;", len({r["day"] for r in rows}), "days")
