"""Research 5, part 2: achievable trading results of executable daily pivot continuation rules (no hindsight).

Rule (BUY shown; SELL is the mirror with R1/R2, P, S1-S3):
  1. Day: the 00:00 UK open (first 5-minute sell open) at or above the daily pivot P ("aligned"). Control: the same rule
     on days that opened below P.
  2. Zone touch: the first 5-minute candle from 06:00 UK whose chart (sell) low comes within 3 pips of the level L
     (S1 or S2; [rejection] near_level_within_pips = the bot's touch allowance).
  3. Confirmation: the first 5-minute candle (the touch candle included) that CLOSES back above L (sell close > L), as
     long as price has not reached the next level down (S2 for S1, S3 for S2) first; otherwise no trade at L.
  4. Entry: the next candle's open at the BUY price (IG's real spread), from 06:00 to 20:30 UK, not after 20:25.
  5. Stop, two versions: "swing" = 3 pips below the lowest chart low since the touch; "next" = 3 pips below the next
     pivot level (S2 for S1, S3 for S2). Executed on the sell price (a long position closes at the bid).
  6. Target (a limit on the sell price): P, R1, R2 or R3; and the owner's intended pair: half at R2, half at R3.
  7. Close at 20:30 UK at the sell price if still open. A candle that reaches both stop and target counts as the stop.
  One trade per level per day. Everything used at entry is known by then; nothing about the day after the entry is used.
Writes trades.json (every simulated trade with its entry features)."""
import json, os
from zoneinfo import ZoneInfo
import data

R = os.path.dirname(os.path.abspath(__file__))
UK = ZoneInfo("Europe/London")
NEAR, BUF = 3.0, 3.0
c5 = data.read("5m")
d1 = data.read("1d")
byday = {}
for c in c5:
    byday.setdefault(c["t"].astimezone(UK).date(), []).append(c)


def ukhm(t):
    x = t.astimezone(UK)
    return x.hour + x.minute / 60


TARGETS = {"buy": ["P", "R1", "R2", "R3", "R2+R3"], "sell": ["P", "S1", "S2", "S3", "S2+S3"]}
NEXT = {"S1": "S2", "S2": "S3", "R1": "R2", "R2": "R3"}
out = []
prev = None
for d in d1:
    day = d["t"].astimezone(UK).date()
    ok_prev = prev is not None
    if not ok_prev or day.weekday() >= 5 or len(byday.get(day, [])) < 200:
        prev = d if d["parts"] else prev
        continue
    cs = byday[day]
    pv = data.pivots(prev)
    opn = cs[0]["so"]
    side = "above" if opn >= pv["P"] else "below"
    for direction in ("buy", "sell"):
        sgn = 1 if direction == "buy" else -1
        for lv in (("S1", "S2") if direction == "buy" else ("R1", "R2")):
            L, NX = pv[lv], pv[NEXT[lv]]
            idx = [i for i, c in enumerate(cs) if 6.0 <= ukhm(c["t"]) < 20.5]
            touch = conf = None
            ext = None
            for i in idx:
                c = cs[i]
                lo = c["sl"] if direction == "buy" else c["sh"]
                if touch is None:
                    if (lo - L) * sgn <= NEAR:
                        touch, ext = i, lo
                    else:
                        continue
                ext = min(ext, lo) if direction == "buy" else max(ext, lo)
                if (ext - NX) * sgn <= 0:          # reached the next level before confirming: no trade at this level
                    break
                if (c["sc"] - L) * sgn > 0:
                    conf = i
                    break
            if conf is None or conf + 1 >= len(cs) or ukhm(cs[conf + 1]["t"]) >= 20.42:
                continue
            e = cs[conf + 1]
            entry = e["bo"] if direction == "buy" else e["so"]
            feats = dict(day=str(day), year=day.year, wd=day.weekday(), side=side, aligned=(side == "above") == (direction == "buy"),
                         direction=direction, level=lv, entry_time=e["t"].isoformat(), entry_uk=round(ukhm(e["t"]), 2),
                         entry=entry, touch_uk=round(ukhm(cs[touch]["t"]), 2), candles_to_confirm=conf - touch,
                         overshoot_at_entry=round((L - ext) * sgn, 1), open_from_P=round((opn - pv["P"]) * sgn, 1),
                         prev_range=round(prev["sh"] - prev["sl"], 1),
                         approach_60=round((cs[max(0, touch - 12)]["so"] - (cs[touch]["sl"] if direction == "buy" else cs[touch]["sh"])) * sgn, 1),
                         day_range_before=round(max(c["sh"] for c in cs[:conf + 1]) - min(c["sl"] for c in cs[:conf + 1]), 1),
                         hourly_close_beyond=any(c["t"].minute == 55 and (c["sc"] - L) * sgn < 0 for c in cs[touch:conf + 1]))
            for stop_kind in ("swing", "next"):
                stop = (ext - BUF * sgn) if stop_kind == "swing" else (NX - BUF * sgn)
                risk = round((entry - stop) * sgn, 1)
                if risk <= 0:
                    continue
                for tg in TARGETS[direction]:
                    legs = tg.split("+")
                    res = []
                    for leg in legs:
                        T = pv[leg]
                        if (T - entry) * sgn <= 0:          # the target is already behind the entry: no trade for this target
                            res = None
                            break
                        pips = None
                        for c in cs[conf + 1:]:
                            exitside_low = c["sl"] if direction == "buy" else c["bh"]   # adverse extreme on the closing side
                            exitside_high = c["sh"] if direction == "buy" else c["bl"]  # favourable extreme on the closing side
                            if (exitside_low - stop) * sgn <= 0:
                                pips = (stop - entry) * sgn; kind = "stop"; t_exit = c["t"]; break
                            if (exitside_high - T) * sgn >= 0:
                                pips = (T - entry) * sgn; kind = "target"; t_exit = c["t"]; break
                            if ukhm(c["t"]) >= 20.5:
                                px = c["so"] if direction == "buy" else c["bo"]
                                pips = (px - entry) * sgn; kind = "20:30"; t_exit = c["t"]; break
                        if pips is None:
                            last = cs[-1]
                            px = last["sc"] if direction == "buy" else last["bc"]
                            pips = (px - entry) * sgn; kind = "day end"; t_exit = last["t"]
                        res.append((pips, kind, t_exit))
                    if res is None:
                        continue
                    pips = sum(p for p, _, _ in res) / len(res)
                    out.append(dict(feats, stop_kind=stop_kind, target=tg, risk=risk, reward=round((pv[legs[-1]] - entry) * sgn, 1),
                                    pips=round(pips, 1), exit="/".join(k for _, k, _ in res), exit_time=max(t for _, _, t in res).isoformat()))
    prev = d if d["parts"] else prev
json.dump(out, open(os.path.join(R, "trades.json"), "w"), indent=0)
print(len(out), "simulated trade rows")
