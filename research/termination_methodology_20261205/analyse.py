"""Summary of history_decisions.csv (METHOD.md v1). Accuracy of the projected end against baselines, and whether the
exhaustion readings tell how much of the move is left. Analytical only."""
import csv, os, random, statistics as st
R = list(csv.DictReader(open(os.environ.get("TM_OUT", "history_decisions.csv"))))
f = lambda r, k: float(r[k]) if r.get(k) not in (None, "", "None") else None
b = lambda r, k: r.get(k) == "True"
def bucket(w):
    w = int(w); return "1" if w == 1 else "3" if w == 3 else "5" if w == 5 else "7+"
Z = [r for r in R if r.get("zone")]
print(f"decisions {len(R)}, with zone {len(Z)}; moves {len({r['move'] for r in R})}\n")
# baselines
med = {}
for yr in {r["year"] for r in Z}:
    for bk in ("1", "3", "5", "7+"):
        xs = [f(r, "remain_adr") for r in Z if r["year"] != yr and bucket(r["wave"]) == bk]
        med[(yr, bk)] = st.median(xs) if xs else 0
def summary(rows, label):
    if not rows: return
    n = len(rows)
    ez = [abs(f(r, "err_adr")) for r in rows]; hz = sum(b(r, "hit") for r in rows) / n
    e1 = [f(r, "remain_adr") for r in rows]; h1 = sum(x <= 0.1 for x in e1) / n
    e2 = [abs(f(r, "remain_adr") - med[(r["year"], bucket(r["wave"]))]) for r in rows]; h2 = sum(x <= 0.1 for x in e2) / n
    # shuffled-distance control: same wave bucket, another decision's zone distance
    random.seed(1); hs = []
    pool = {}
    for r in Z: pool.setdefault(bucket(r["wave"]), []).append(f(r, "zone_dist_adr"))
    for _ in range(200):
        hs.append(sum(abs(f(r, "remain_adr") - random.choice(pool[bucket(r["wave"])])) <= 0.1 for r in rows) / n)
    over = sum(f(r, "err_adr") > 0.1 for r in rows) / n; under = sum(f(r, "err_adr") < -0.1 for r in rows) / n
    print(f"{label:38s} n {n:5d} | zone: median |err| {st.median(ez):.2f} ADR, hit {hz:5.1%} (beyond {over:4.0%}, short {under:4.0%})"
          f" | ends at extreme: {st.median(e1):.2f}, {h1:5.1%} | median-remaining: {st.median(e2):.2f}, {h2:5.1%}"
          f" | shuffled distance: hit {st.mean(hs):5.1%} [{sorted(hs)[5]:.1%}-{sorted(hs)[194]:.1%}]")
print("A. PROJECTED END vs ACTUAL END (error in ADR; hit = actual end within +/-0.1 ADR of the projection)")
summary(Z, "all decisions with a zone")
for bk in ("1", "3", "5", "7+"): summary([r for r in Z if bucket(r["wave"]) == bk], f"in impulse {bk}")
summary([r for r in Z if r.get("independent") == "True"], "independent sources (2+)")
summary([r for r in Z if r.get("independent") != "True"], "structure only (one source)")
summary([r for r in Z if int(r["n_fam"]) >= 4], "4+ families in the zone")
summary([r for r in Z if "range" in r["sources"] and "htf" in r["sources"] and "structure" in r["sources"]], "all three sources")
print("\nB. EXHAUSTION READINGS vs MOVE LEFT (remaining extension beyond the current extreme, ADR)")
def cal(rows, label):
    if not rows: print(f"  {label:44s} n 0"); return
    x = [f(r, "remain_adr") for r in rows]
    print(f"  {label:44s} n {len(rows):5d}  median left {st.median(x):.2f}  ends within 0.1 ADR {sum(v<=0.1 for v in x)/len(x):5.1%}"
          f"  within 0.25 {sum(v<=0.25 for v in x)/len(x):5.1%}  more than 1 ADR left {sum(v>1 for v in x)/len(x):5.1%}")
cal(R, "all decisions")
for bk in ("1", "3", "5", "7+"): cal([r for r in R if bucket(r["wave"]) == bk], f"in impulse {bk}")
for lo, hi in ((0, 1), (1, 2), (2, 3), (3, 99)): cal([r for r in R if lo <= f(r, "move_adr") < hi], f"move so far {lo}-{hi} ADR")
cal([r for r in R if f(r, "week_awr") >= 0.95], "week range >= 95% of AWR")
cal([r for r in R if f(r, "week_awr") < 0.6], "week range < 60% of AWR")
cal([r for r in R if f(r, "day_adr") >= 1.0], "day range >= 1 ADR")
cal([r for r in R if b(r, "last_slower")], "last impulse slower than previous")
cal([r for r in R if r.get("last_slower") == "False"], "last impulse faster than previous")
cal([r for r in R if b(r, "rsi_div")], "1h RSI divergence")
cal([r for r in R if b(r, "macd_div")], "1h MACD histogram divergence")
cal([r for r in R if b(r, "atr_contr")], "1h ATR contracting into the extreme")
cal([r for r in R if abs(f(r, "disp1h")) >= 3], "|1h EMA50 displacement| >= 3 ATR")
cal([r for r in R if abs(f(r, "dispd")) >= 1.5], "|daily EMA20 displacement| >= 1.5 ADR")
cal([r for r in R if int(r["bb_out"]) >= 2], "2+ 1h closes outside Bollinger this impulse")
cal([r for r in R if int(r["td1h_setup"]) >= 9], "1h TD setup count >= 9 now")
cal([r for r in R if int(r["td4h_setup"]) >= 7], "4h TD setup count >= 7 now")
cal([r for r in R if r["td1h_combo"] not in ("", "None") and int(r["td1h_combo"]) >= 10], "1h TD Combo countdown >= 10")
cal([r for r in R if r["td4h_combo"] not in ("", "None") and int(r["td4h_combo"]) >= 10], "4h TD Combo countdown >= 10")
n_mature = lambda r: sum([f(r, "week_awr") >= 0.95, b(r, "last_slower"), b(r, "macd_div"), b(r, "atr_contr"),
                          abs(f(r, "disp1h")) >= 3, abs(f(r, "dispd")) >= 1.5, f(r, "move_adr") >= 2])
for k in range(0, 8): cal([r for r in R if n_mature(r) == k], f"{k} of 7 maturity readings")
print("\nC. CONFIRMATION (decisions whose zone price reached)")
T = [r for r in Z if b(r, "touched")]
print(f"  touched {len(T)} of {len(Z)}; ended within the zone {sum(b(r,'hit') for r in T)/len(T):.1%}; "
      f"invalidated (15m close 0.1 ADR beyond) {sum(b(r,'invalidated') for r in T)/len(T):.1%}")
