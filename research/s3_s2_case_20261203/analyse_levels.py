"""Tables for Part B (level_events.json from level_base_rate.py). Events whose 4-hour window is not complete are left out."""
import json, collections
ev = [e for e in json.load(open("level_events.json")) if e["t"] < "2026-12-03 07:00"]
def tab(name, key, rows=ev):
    g = collections.defaultdict(list)
    for e in rows:
        k = key(e)
        if k is not None: g[k].append(e)
    print(f"\n{name}")
    print(f"  {'group':<28}{'n':>5}{'cont%':>7}{'rev%':>7}{'stall%':>8}{'stop12 first%':>15}{'sym20 cont%':>13}{'sym20 rev%':>12}")
    for k in sorted(g, key=str):
        r = g[k]; n = len(r); c = collections.Counter(x["outcome"] for x in r); s = sum(x["trade12"] == "stop first" for x in r)
        print(f"  {str(k):<28}{n:>5}{100*c['CONTINUATION']/n:>7.0f}{100*c['REVERSAL']/n:>7.0f}{100*(c['STALL']+c['BOTH'])/n:>8.0f}{100*s/n:>15.0f}{100*sum(x['sym20']=='continued' for x in r)/n:>13.0f}{100*sum(x['sym20']=='reversed' for x in r)/n:>12.0f}")
tab("All rejections", lambda e: "all")
tab("By year", lambda e: e["t"][:4])
grp = {"P": "P", "R1": "1", "S1": "1", "R2": "2", "S2": "2", "R3": "3", "S3": "3", "PDH": "PDH/PDL", "PDL": "PDH/PDL"}
tab("By level (1 = R1/S1 ...)", lambda e: grp[e["level"]])
tab("By test of the level from this side today", lambda e: "1st" if e["test_no"] == 1 else "2nd+")
tab("Approach vs hourly 50 EMA slope (6 h)", lambda e: None if e["h1_slope_with"] is None else ("approach WITH hourly trend" if e["h1_slope_with"] > 2 else "approach AGAINST hourly trend (pullback)" if e["h1_slope_with"] < -2 else "hourly flat"))
tab("Rejection close vs 5m 100 EMA", lambda e: "still on approach side" if e["ema100_side"] > 0 else "back across 100 EMA")
tab("Rejection close vs 5m 21 EMA", lambda e: "still on approach side" if e["ema21_side"] > 0 else "back across 21 EMA")
tab("Rejection close broke the last 5m swing (2 each side) of the approach", lambda e: e["broke_swing"])
tab("Pullback at the rejection close as a share of the approach", lambda e: "<0.30" if e["pull_frac"] < 0.3 else "0.30-0.50" if e["pull_frac"] < 0.5 else ">=0.50")
tab("Approach size (pips)", lambda e: "20-30" if e["approach"] < 30 else "30-45" if e["approach"] < 45 else "45+")
tab("Approach speed (minutes from approach extreme to rejection)", lambda e: "<=60" if e["approach_min"] <= 60 else "65-120" if e["approach_min"] <= 120 else ">120")
tab("How far beyond the level the high went", lambda e: "short of it" if e["beyond"] < 0 else "0-5 beyond" if e["beyond"] <= 5 else "5-10 beyond")
tab("Session of the rejection", lambda e: e["session"])
tab("Level traded through earlier today (a retest)", lambda e: e["crossed_today"])
ag = [e for e in ev if e["h1_slope_with"] is not None and e["h1_slope_with"] < -2]
tab("AGAINST-hourly approaches (today's case) by 100 EMA side", lambda e: "still on approach side" if e["ema100_side"] > 0 else "back across 100 EMA", ag)
tab("AGAINST-hourly approaches by test", lambda e: "1st" if e["test_no"] == 1 else "2nd+", ag)
like = [e for e in ev if e["ema100_side"] > 0 and e["ema21_side"] > 0 and e["pull_frac"] < 0.5]
tab("Shallow rejections (pull < 0.5 of approach, close still above 21 and 100 EMA) by hourly", lambda e: None if e["h1_slope_with"] is None else ("with" if e["h1_slope_with"] > 2 else "against" if e["h1_slope_with"] < -2 else "flat"), like)
tab("Today-like: against hourly, 2nd+ test, close still on approach side of 100 EMA", lambda e: "today-like", [e for e in ag if e["test_no"] > 1 and e["ema100_side"] > 0])
tab("Combined: depth and 21 EMA", lambda e: ("deep>=0.5" if e["pull_frac"] >= 0.5 else "mid" if e["pull_frac"] >= 0.3 else "shallow<0.3") + (" & back across 21" if e["ema21_side"] <= 0 else " & 21 not crossed"))
