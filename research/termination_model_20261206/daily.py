"""Termination model, day scale (owner's brief, 6 December 2026): projected FX-day low and high, re-estimated at every
hourly close. Analytical only; read-only data; 4 December 2026 excluded (data cut at the 3 Dec FX close).

Row = (FX day, hourly close inside it, side). side 'low': the down move's termination = the day's final low;
side 'high' mirrors it. Outcome y = further extension beyond the extreme so far, in ADR20 units
(0 = the extreme is already in). Projected termination price = extreme so far -/+ q50 x ADR.
Run: python daily.py  ->  rows_day.csv.gz
"""
import os, sys, csv, gzip, json, math
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dataset as ds  # noqa: E402
bars, td, mo = ds.bars, ds.td, ds.mo


def main(until=None, live=False, start="2024-01-01"):
    """live=True (observe.py): keep the current, incomplete FX day, leave its outcome blank, return the rows."""
    until = until or ds.CUT
    c5, T5, H5, L5, gaps, dend = ds.load(until=until, start=start)
    D = [b for b in bars.build(c5, "1dfx") if b["known"] <= until or live]
    W = bars.build(c5, "1wfx"); Wk = np.array([b["known"].timestamp() for b in W])
    Dt = np.array([b["t"].timestamp() for b in D]); Dk = np.array([b["known"].timestamp() for b in D])
    rng = np.array([b["h"] - b["l"] for b in D]); Dc = np.array([b["c"] for b in D])
    ema = np.zeros(len(D)); a = 2 / 21
    for i in range(len(D)): ema[i] = Dc[i] if i == 0 else ema[i - 1] + a * (Dc[i] - ema[i - 1])
    tfs = {}
    for tf in ("1h", "4h", "1dfx"):
        B = [b for b in bars.build(c5, tf) if b["known"] <= until]
        S, _ = td.sequential(B, dict(light=True))
        C = np.array([b["c"] for b in B])
        tfs[tf] = dict(B=B, k=np.array([b["known"].timestamp() for b in B]), S=S, rsi=ds.rsi14(C), rei=mo.rei(B),
                       atr=ds.atr14(B), C=C)
    h1 = tfs["1h"]
    z4, sw4 = ds.zigzag(tfs["4h"]["B"], tfs["4h"]["atr"])
    day_of5 = np.searchsorted(Dt, T5, side="right") - 1
    dh = np.empty(len(T5)); dl = np.empty(len(T5))
    for j in range(len(T5)):
        if j == 0 or day_of5[j] != day_of5[j - 1]: dh[j], dl[j] = H5[j], L5[j]
        else: dh[j], dl[j] = max(dh[j - 1], H5[j]), min(dl[j - 1], L5[j])
    n5 = np.bincount(day_of5, minlength=len(D))
    rows = []
    for di in range(25, len(D)):
        d = D[di]; t0, t1 = Dt[di], Dk[di]
        cur = live and di == len(D) - 1
        if live and not cur: continue
        if not cur and n5[di] < 0.8 * (t1 - t0) / 300: continue                       # incomplete day (holiday, data gap)
        k = np.searchsorted(gaps, t0 - 86400 * 3)
        if k < len(gaps) and gaps[k] <= t1: continue
        P = D[di - 1]; adr = rng[di - 20:di].mean(); adr5 = rng[di - 5:di].mean()
        piv = (P["h"] + P["l"] + P["c"]) / 3
        x = P["h"] + 2 * P["l"] + P["c"] if P["c"] < P["o"] else (2 * P["h"] + P["l"] + P["c"] if P["c"] > P["o"] else P["h"] + P["l"] + 2 * P["c"])
        wi = np.searchsorted(Wk, t0, side="right") - 1
        lv = {"low": dict(S1=2 * piv - P["h"], S2=piv - (P["h"] - P["l"]), S3=P["l"] - 2 * (P["h"] - piv), PDL=P["l"],
                          RP=x / 2 - P["h"], PWL=W[wi]["l"] if wi >= 0 else math.nan),
              "high": dict(R1=2 * piv - P["l"], R2=piv + (P["h"] - P["l"]), R3=P["h"] + 2 * (piv - P["l"]), PDH=P["h"],
                           RP=x / 2 - P["l"], PWH=W[wi]["h"] if wi >= 0 else math.nan)}
        hi0 = np.searchsorted(h1["k"], t0, side="right")
        hi1 = np.searchsorted(h1["k"], t1 - 1, side="right")           # 1h bars closing inside the day, before its end
        for hi in range(hi0, hi1):
            t = h1["k"][hi]
            j5 = np.searchsorted(T5, t - 300, side="right") - 1
            if j5 < 0 or day_of5[j5] != di: continue
            Hs, Ls, c = dh[j5], dl[j5], h1["C"][hi]
            i4 = np.searchsorted(tfs["4h"]["k"], t, side="right") - 1
            for side in ("low", "high"):
                sg = -1 if side == "low" else 1
                ext = Ls if side == "low" else Hs
                fin = d["l"] if side == "low" else d["h"]
                y = sg * (fin - ext) / adr if not cur else float("nan")
                f = dict(t=h1["B"][hi]["known"].isoformat(), day=d["t"].isoformat(), side=side, ext=ext, adr=adr,
                         final=fin, y=round(y, 5), close=c)
                f["hours_in"] = (t - t0) / 3600
                f["hour_uk"] = h1["B"][hi]["known"].astimezone(bars.UK).hour
                f["dow"] = d["known"].astimezone(bars.UK).weekday()
                f["used"] = (Hs - Ls) / adr
                f["pull"] = -sg * (c - ext) / adr                         # distance of the close from the extreme
                f["from_open"] = sg * (ext - d["o"]) / adr                 # how far the extreme is from the open
                f["active"] = float(f["pull"] < 0.5 * f["used"])           # close nearer this extreme than the other
                f["adr5_20"] = adr5 / adr
                f["atr1h_adr"] = h1["atr"][hi] / adr
                f["prev_range"] = rng[di - 1] / adr
                f["prev_cloc"] = (P["c"] - P["l"]) / (P["h"] - P["l"]) if P["h"] > P["l"] else 0.5
                if side == "low": f["prev_cloc"] = 1 - f["prev_cloc"]
                f["prev_dir"] = sg * (P["c"] - P["o"]) / adr
                f["ema20_align"] = float(sg * (Dc[di - 1] - ema[di - 1]) > 0)
                for k_, v in lv[side].items():
                    f["lvl_" + k_] = sg * (v - ext) / adr               # >0 still ahead
                other = Hs if side == "low" else Ls
                f["lvl_ADR"] = sg * ((other + sg * adr) - ext) / adr     # one ADR from the opposite extreme
                f["lvl_EQ"] = sg * ((other + sg * rng[di - 1]) - ext) / adr   # equal leg: yesterday's range
                rn = math.floor(ext / 50) * 50 if side == "low" else math.ceil(ext / 50) * 50
                if rn == ext: rn += 50 * sg
                f["lvl_R50"] = sg * (rn - ext) / adr
                es = "buy" if side == "low" else "sell"                     # exhaustion side
                for tf, nm in (("1h", "h1"), ("4h", "h4"), ("1dfx", "d1")):
                    T = tfs[tf]; ii = np.searchsorted(T["k"], t, side="right") - 1
                    if ii < 0: continue
                    st = T["S"][ii]
                    f[nm + "_setup"] = st["setup"][es] or 0; f[nm + "_seq"] = st["cd"][es] or 0; f[nm + "_combo"] = st["combo"][es] or 0
                    r_ = T["rsi"][ii]; f[nm + "_rsi"] = (100 - r_) if side == "low" else r_
                    rr = T["rei"][ii]; f[nm + "_rei"] = (-rr if side == "low" else rr) if rr is not None else math.nan
                # 1h divergence: the extreme is a new day extreme made in the last 3 bars; RSI vs the RSI at the previous
                # 1h swing extreme of the same kind within the last 48 bars
                lo = max(0, hi - 48)
                seg = [h1["B"][q]["l"] if side == "low" else h1["B"][q]["h"] for q in range(lo, hi + 1)]
                q_ext = lo + (int(np.argmin(seg)) if side == "low" else int(np.argmax(seg)))
                f["h1_div"] = -1.0
                if hi - q_ext <= 2:
                    prior = [q for q in range(lo, q_ext - 6)]
                    if prior:
                        pv = [h1["B"][q]["l"] if side == "low" else h1["B"][q]["h"] for q in prior]
                        qp = prior[int(np.argmin(pv)) if side == "low" else int(np.argmax(pv))]
                        rs = lambda q: (100 - h1["rsi"][q]) if side == "low" else h1["rsi"][q]
                        f["h1_div"] = float(rs(q_ext) < rs(qp))
                if i4 >= 0 and z4[i4]: f["h4_dir_align"] = float(z4[i4]["d"] == ("down" if side == "low" else "up"))
                f["cands"] = json.dumps({k_: round(v, 1) for k_, v in {**lv[side], "ADR": other + sg * adr,
                                         "EQ": other + sg * rng[di - 1], "R50": rn}.items() if not math.isnan(v)})
                rows.append(f)
    if live: return rows
    keys = []
    for r in rows:
        for k_ in r:
            if k_ not in keys: keys.append(k_)
    with gzip.open(os.path.join(HERE, "rows_day.csv.gz"), "wt", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys); w.writeheader(); w.writerows(rows)
    print("day rows", len(rows), "days", len(set(r["day"] for r in rows)))


if __name__ == "__main__":
    main()
