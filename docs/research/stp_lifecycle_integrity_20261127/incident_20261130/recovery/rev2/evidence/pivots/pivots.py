"""OR-4 / D-5: Monday pivot conventions, descriptive only. Reads the candle store read-only.

Source: /opt/autobot/data/candles/GBPUSD/1d (what production levels/current.py reads).
  parts == 0  -> IG's own daily candle from the long-history fill (7 Nov 2026), up to 24 Oct 2026
  parts  > 0  -> built by the bot from IG's 5m stream, from 25 Oct 2026
Sell (bid) side, like production ([chart] price = sell). 1 pip = 1 point (GBPUSD x10000).
"""
import csv, gzip, statistics, sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

UK = ZoneInfo("Europe/London")
SRC = Path("/opt/autobot/data/candles/GBPUSD/1d")
OUT = Path(__file__).resolve().parent


def load():
    rows = []
    for f in sorted(SRC.iterdir()):
        if not f.name.endswith((".csv", ".csv.gz")):
            continue
        op = gzip.open if f.name.endswith(".gz") else open
        with op(f, "rt") as fh:
            for r in csv.DictReader(fh):
                s = datetime.fromisoformat(r["start_utc"].replace("Z", "+00:00"))
                e = datetime.fromisoformat(r["end_utc"].replace("Z", "+00:00"))
                d = dict(start=s, end=e, ukdate=s.astimezone(UK).date(),
                         parts=int(r["parts"]), exp=int(r["expected_parts"]), file=f.name)
                for k in ("buy_open", "buy_high", "buy_low", "buy_close", "sell_open", "sell_high", "sell_low", "sell_close"):
                    d[k] = float(r[k])
                rows.append(d)
    by = {}
    for d in rows:
        by[d["ukdate"]] = d          # one per UK date
    return by


def piv(h, l, c):
    p = (h + l + c) / 3
    return dict(P=p, R1=2 * p - l, S1=2 * p - h, R2=p + (h - l), S2=p - (h - l), R3=h + 2 * (p - l), S3=l - 2 * (h - p))


def q(xs, p):
    xs = sorted(xs)
    if not xs:
        return float("nan")
    k = (len(xs) - 1) * p
    lo = int(k); hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def main():
    by = load()
    days = sorted(by)
    LV = ("P", "R1", "R2", "R3", "S1", "S2", "S3")
    out = []
    for m in days:
        if m.weekday() != 0:
            continue
        mon = by[m]
        sun = by.get(m - timedelta(days=1))
        fri = by.get(m - timedelta(days=3))
        tue = by.get(m + timedelta(days=1))
        rec = dict(monday=m.isoformat(), source="bot-built" if mon["parts"] else "IG history",
                   sunday_present=sun is not None, friday_present=fri is not None)
        # (A) production: previous trading day = Sunday if present (levels/current.py:60-69)
        prevA = sun if sun is not None else fri
        if prevA is None or fri is None:
            rec["note"] = "missing Friday or Sunday"
            out.append(rec); continue
        if sun is None:
            rec["note"] = "no Sunday candle: production would use Friday (A == B)"
        A = piv(prevA["sell_high"], prevA["sell_low"], prevA["sell_close"])
        B = piv(fri["sell_high"], fri["sell_low"], fri["sell_close"])
        if sun is not None:
            ch, cl, cc = max(fri["sell_high"], sun["sell_high"]), min(fri["sell_low"], sun["sell_low"]), sun["sell_close"]
        else:
            ch, cl, cc = fri["sell_high"], fri["sell_low"], fri["sell_close"]
        C = piv(ch, cl, cc)
        mh, ml, mo = mon["sell_high"], mon["sell_low"], mon["sell_open"]
        rec.update(fri_H=fri["sell_high"], fri_L=fri["sell_low"], fri_C=fri["sell_close"], fri_range=round(fri["sell_high"] - fri["sell_low"], 1))
        if sun is not None:
            rec.update(sun_H=sun["sell_high"], sun_L=sun["sell_low"], sun_C=sun["sell_close"], sun_O=sun["sell_open"],
                       sun_range=round(sun["sell_high"] - sun["sell_low"], 1),
                       sun_parts=f'{sun["parts"]}/{sun["exp"]}' if sun["exp"] else "IG (n/a)",
                       sun_open_spread=round(sun["buy_open"] - sun["sell_open"], 1),
                       sun_close_spread=round(sun["buy_close"] - sun["sell_close"], 1),
                       weekend_gap=round(sun["sell_open"] - fri["sell_close"], 1),
                       sun_buy_range=round(sun["buy_high"] - sun["buy_low"], 1),
                       sun_inside_fri=(sun["sell_high"] <= fri["sell_high"] and sun["sell_low"] >= fri["sell_low"]))
        rec.update(mon_H=mh, mon_L=ml, mon_O=mo, mon_range=round(mh - ml, 1),
                   mon_parts=f'{mon["parts"]}/{mon["exp"]}' if mon["exp"] else "IG (n/a)")
        for name, S in (("A", A), ("B", B), ("C", C)):
            for k in LV:
                rec[f"{name}_{k}"] = round(S[k], 1)
            rec[f"{name}_width_S1R1"] = round(S["R1"] - S["S1"], 1)
            rec[f"{name}_band_S3R3"] = round(S["R3"] - S["S3"], 1)
            for k in LV:
                lv = S[k]
                rec[f"{name}_{k}_in_range"] = ml <= lv <= mh                 # Monday traded through the level
                rec[f"{name}_{k}_touch2"] = (ml - 2) <= lv <= (mh + 2)        # within 2 pips of Monday's range
            rec[f"{name}_reached_R1"] = mh >= S["R1"]
            rec[f"{name}_reached_S1"] = ml <= S["S1"]
            rec[f"{name}_reached_R2"] = mh >= S["R2"]
            rec[f"{name}_reached_S2"] = ml <= S["S2"]
            rec[f"{name}_open_vs_P"] = "above" if mo > S["P"] else "below" if mo < S["P"] else "on"
            # how many of the 7 levels lie inside Monday's range
            rec[f"{name}_levels_inside_mon"] = sum(ml <= S[k] <= mh for k in LV)
        for k in ("P", "R1", "S1", "R2", "S2"):
            rec[f"dAB_{k}"] = round(abs(A[k] - B[k]), 1)
            rec[f"dAC_{k}"] = round(abs(A[k] - C[k]), 1)
            rec[f"dBC_{k}"] = round(abs(B[k] - C[k]), 1)
        # (D) Tuesday effect if Sunday were folded into Monday instead
        if tue is not None and sun is not None:
            T0 = piv(mh, ml, mon["sell_close"])
            T1 = piv(max(mh, sun["sell_high"]), min(ml, sun["sell_low"]), mon["sell_close"])
            rec["tue_fold_dP"] = round(abs(T0["P"] - T1["P"]), 1)
            rec["tue_fold_dR1"] = round(abs(T0["R1"] - T1["R1"]), 1)
            rec["tue_fold_dS1"] = round(abs(T0["S1"] - T1["S1"]), 1)
            rec["tue_fold_changes"] = (sun["sell_high"] > mh) or (sun["sell_low"] < ml)
        out.append(rec)

    keys = []
    for r in out:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(OUT / "monday_pivots.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(out)

    # completeness of bot-built dailies
    comp = []
    for d in days:
        r = by[d]
        if r["exp"]:
            comp.append((d.isoformat(), d.strftime("%a"), r["parts"], r["exp"], round(100 * r["parts"] / r["exp"], 1)))
    with open(OUT / "daily_completeness.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["uk_date", "weekday", "parts", "expected", "pct"]); w.writerows(comp)

    # ---- summary ----
    full = [r for r in out if "A_P" in r and r.get("sunday_present")]
    ig = [r for r in full if r["source"] == "IG history"]
    bot = [r for r in full if r["source"] == "bot-built"]
    S = []
    def line(s):
        S.append(s); print(s)
    line(f"Mondays total {len(out)}; with Fri+Sun+Mon {len(full)} (IG history {len(ig)}, bot-built {len(bot)})")
    line(f"Mondays skipped/notes: " + "; ".join(f'{r["monday"]}: {r.get("note")}' for r in out if r.get("note")))
    def dist(name, xs):
        return f"{name}: n={len(xs)} median {q(xs,.5):.1f} p90 {q(xs,.9):.1f} max {max(xs):.1f} mean {statistics.mean(xs):.1f}"
    for pair in ("AB", "AC", "BC"):
        for k in ("P", "R1", "S1", "R2", "S2"):
            line(dist(f"|{pair[0]}-{pair[1]}| {k} (pips)", [r[f"d{pair}_{k}"] for r in full]))
    line(dist("Sunday range", [r["sun_range"] for r in full]))
    line(dist("Friday range", [r["fri_range"] for r in full]))
    line(dist("Monday range", [r["mon_range"] for r in full]))
    line(dist("Sunday open spread", [r["sun_open_spread"] for r in full]))
    line(dist("Sunday close spread", [r["sun_close_spread"] for r in full]))
    line(dist("Weekend gap |Sun open - Fri close|", [abs(r["weekend_gap"]) for r in full]))
    line(f"Sunday inside Friday's range: {sum(r['sun_inside_fri'] for r in full)}/{len(full)}")
    line(dist("Sunday buy-side range", [r["sun_buy_range"] for r in full]))
    line(dist("Sunday |buy range - sell range|", [abs(r["sun_buy_range"] - r["sun_range"]) for r in full]))
    line(f"A S3-R3 band under 30 pips: {sum(r['A_band_S3R3'] < 30 for r in full)}; under 50: {sum(r['A_band_S3R3'] < 50 for r in full)}; A S1-R1 under 10: {sum(r['A_width_S1R1'] < 10 for r in full)}")
    for n in ("A", "B", "C"):
        line(dist(f"{n} S1-R1 width", [r[f"{n}_width_S1R1"] for r in full]))
        line(dist(f"{n} S3-R3 band", [r[f"{n}_band_S3R3"] for r in full]))
    def pct(xs):
        return f"{sum(xs)}/{len(xs)} ({100*sum(xs)/len(xs):.0f}%)"
    for grp, rs in (("all", full), ("IG history", ig), ("bot-built", bot)):
        if not rs: continue
        line(f"-- Monday interaction ({grp}, n={len(rs)})")
        for n in ("A", "B", "C"):
            line(f"{n}: reached R1 {pct([r[f'{n}_reached_R1'] for r in rs])}, S1 {pct([r[f'{n}_reached_S1'] for r in rs])}, "
                 f"R1-or-S1 {pct([r[f'{n}_reached_R1'] or r[f'{n}_reached_S1'] for r in rs])}, "
                 f"R2 {pct([r[f'{n}_reached_R2'] for r in rs])}, S2 {pct([r[f'{n}_reached_S2'] for r in rs])}, "
                 f"P in range {pct([r[f'{n}_P_in_range'] for r in rs])}, P within 2 {pct([r[f'{n}_P_touch2'] for r in rs])}, "
                 f"R1 within 2 {pct([r[f'{n}_R1_touch2'] for r in rs])}, S1 within 2 {pct([r[f'{n}_S1_touch2'] for r in rs])}, "
                 f"median levels inside Monday range {q([r[f'{n}_levels_inside_mon'] for r in rs], .5):.0f}, "
                 f"mean {statistics.mean([r[f'{n}_levels_inside_mon'] for r in rs]):.2f}")
    # concentration: how often all 7 A levels inside Monday's range (degenerate)
    line(f"A: all 7 levels inside Monday's range on {sum(r['A_levels_inside_mon']==7 for r in full)} Mondays; "
         f"B: {sum(r['B_levels_inside_mon']==7 for r in full)}; C: {sum(r['C_levels_inside_mon']==7 for r in full)}")
    line(f"A S3-R3 band narrower than Monday's range: {sum(r['A_band_S3R3'] < r['mon_range'] for r in full)}/{len(full)}; "
         f"B: {sum(r['B_band_S3R3'] < r['mon_range'] for r in full)}; C: {sum(r['C_band_S3R3'] < r['mon_range'] for r in full)}")
    line(f"Open vs P agree A/B: {pct([r['A_open_vs_P']==r['B_open_vs_P'] for r in full])}; A/C: {pct([r['A_open_vs_P']==r['C_open_vs_P'] for r in full])}")
    td = [r for r in full if "tue_fold_dP" in r]
    line(f"(D) Sunday folded into Monday changes Tuesday's pivots on {sum(r['tue_fold_changes'] for r in td)}/{len(td)} weeks; "
         + dist("|dP|", [r["tue_fold_dP"] for r in td]) + "; " + dist("|dR1|", [r["tue_fold_dR1"] for r in td]))
    # completeness distribution
    line("-- bot-built daily completeness (parts/expected)")
    from collections import Counter
    for wd in ("Sun", "Mon", "Tue", "Wed", "Thu", "Fri"):
        xs = [c for c in comp if c[1] == wd]
        line(f"{wd}: " + ", ".join(f"{c[0]} {c[2]}/{c[3]}" for c in xs))
    pcts = [c[4] for c in comp]
    line(f"all bot-built dailies n={len(comp)}: complete {sum(p==100 for p in pcts)}, >=95% {sum(p>=95 for p in pcts)}, "
         f">=90% {sum(p>=90 for p in pcts)}, >=80% {sum(p>=80 for p in pcts)}, <80% {sum(p<80 for p in pcts)}")
    (OUT / "summary.txt").write_text("\n".join(S) + "\n")


if __name__ == "__main__":
    main()
