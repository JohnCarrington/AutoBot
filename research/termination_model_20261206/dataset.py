"""Termination model (owner's brief, 6 December 2026): decision dataset. Analytical research only; read-only data;
no trading logic, no profitability.

For timeframe TF (1h primary, 4h secondary) a causal zigzag with reversal 1.5 x ATR14(TF) defines the ACTIVE MOVE
(origin = last confirmed swing, extreme = running extreme). Two row types:

  X rows (extension): every TF bar that sets a fresh extreme of the active move and closes with the move still live.
     Outcome = further travel beyond that extreme before a 1.5 x ATR pullback on the 5-minute path (the termination
     truth of the DeMark validation, PROTOCOL 2.2), horizon 100 TF bars; censored rows are kept but flagged.
  R rows (reversal): the TF bar that confirms a swing (the move has terminated). Outcome = the full extent of the new
     move measured from the terminated extreme, until the new move itself terminates by the same rule.

Every feature is known at the bar's close. Families (for the ablation in model.py):
  GEO  move geometry and wave position      FIB  leg-ratio (Fibonacci / measured-move) projections
  LVL  pivots, TD Range Projection, prior day/week extremes, round numbers
  SES  session clock      VOL  volatility and day/week range used      MOM  RSI, divergence, speed, REI
  TD   TD setup / Sequential / Combo counts on TF and higher timeframes      HTF  higher-timeframe direction
Run: python dataset.py [1h|4h]  ->  rows_<tf>_X.csv.gz, rows_<tf>_R.csv.gz
"""
import sys, os, csv, gzip, json, math
from datetime import timedelta, timezone
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "demark_methodology_20261205"))
import bars, td, momentum as mo  # noqa: E402

UTC = timezone.utc
K = 1.5                 # zigzag and termination reversal, x ATR14 of the timeframe
HORIZON = 100           # bars
GAP = timedelta(hours=12)
CLEAN = 20              # no data gap within the previous 20 bars
FIBS = [0.618, 1.0, 1.272, 1.618, 2.0, 2.618]
RETR = [0.382, 0.5, 0.618, 0.786, 1.0]
HTF = {"1h": "4h", "4h": "1dfx"}
CUT = bars.P("2026-12-03T22:00:00+00:00")   # the 3 Dec FX close: 4 December 2026 is excluded (development case)


def load(until=None, start="2024-01-01"):
    c5 = bars.load5(start, until=until)
    T5 = np.array([c["t"].timestamp() for c in c5]); H5 = np.array([c["h"] for c in c5]); L5 = np.array([c["l"] for c in c5])
    gaps = []
    for a, b in zip(c5, c5[1:]):
        d = b["t"] - a["t"]
        if d > GAP and not (a["t"].weekday() == 4 and d < timedelta(days=2, hours=6)):
            gaps.append(a["t"].timestamp() + 300)
    return c5, T5, H5, L5, np.array(gaps), T5[-1] + 300


def terminate(T5, H5, L5, gaps, dend, down, t0, p0, R, tmax):
    k = np.searchsorted(gaps, t0)
    tend = min(tmax, gaps[k] if k < len(gaps) else dend, dend)
    s = np.searchsorted(T5, t0); e = np.searchsorted(T5, tend)
    if e <= s: return None, None
    if down:
        ext = np.minimum.accumulate(np.concatenate(([p0], L5[s:e])))[:-1]; hit = np.nonzero(H5[s:e] >= ext + R)[0]
    else:
        ext = np.maximum.accumulate(np.concatenate(([p0], H5[s:e])))[:-1]; hit = np.nonzero(L5[s:e] <= ext - R)[0]
    if not len(hit): return None, None
    h = hit[0]; x = ext[h]; trav = (p0 - x) if down else (x - p0)
    if trav <= 0: return 0.0, 0.0
    seg = L5[s:s + h] if down else H5[s:s + h]
    j = int(np.argmin(seg)) if down else int(np.argmax(seg))
    return float(trav), float(T5[s + j] - t0)


def atr14(B):
    tr = [td.true_range(B, j) for j in range(len(B))]
    out = [math.nan] * len(B)
    for i in range(14, len(B)): out[i] = sum(tr[i - 13:i + 1]) / 14
    return np.array(out)


def rsi14(C):
    out = np.full(len(C), np.nan); g = l = 0.0
    for i in range(1, len(C)):
        d = C[i] - C[i - 1]; up, dn = max(d, 0), max(-d, 0)
        if i <= 14: g += up / 14; l += dn / 14
        else: g = (g * 13 + up) / 14; l = (l * 13 + dn) / 14
        if i >= 14: out[i] = 100 - 100 / (1 + g / l) if l else 100.0
    return out


def zigzag(B, atr):
    """Causal zigzag on bar extremes. Yields per bar: state after the bar plus events. Swing list entries:
    (kind 'H'/'L', price, i_ext, i_conf)."""
    H = [b["h"] for b in B]; L = [b["l"] for b in B]
    st = []; swings = []
    d = None; E = iE = None
    for i in range(len(B)):
        ev = dict(fresh=False, rev=False)
        if math.isnan(atr[i]):
            st.append(None); continue
        R = K * atr[i]
        if d is None:
            d, E, iE = "up", H[i], i; swings.append(("L", L[i], i, i))
        elif d == "down":
            if L[i] < E: E, iE = L[i], i; ev["fresh"] = True
            if H[i] >= E + R:
                swings.append(("L", E, iE, i)); ev["rev"] = True; ev["term"] = ("down", E, iE)
                j = max(range(iE, i + 1), key=lambda k: H[k]); d, E, iE = "up", H[j], j; ev["fresh"] = False
        else:
            if H[i] > E: E, iE = H[i], i; ev["fresh"] = True
            if L[i] <= E - R:
                swings.append(("H", E, iE, i)); ev["rev"] = True; ev["term"] = ("up", E, iE)
                j = min(range(iE, i + 1), key=lambda k: L[k]); d, E, iE = "down", L[j], j; ev["fresh"] = False
        st.append(dict(d=d, E=E, iE=iE, nsw=len(swings), **ev))
    return st, swings


def leg_stats(swings, nsw, d):
    """Previous swings known at this bar. For a down move the origin is swings[nsw-1] (a high).
    Returns origin, previous same-direction leg (start, end), counter-move, and the wave position proxy leg_n:
    1 + the number of consecutive earlier same-direction legs in a lower-high/lower-low sequence (mirror for up)."""
    if nsw < 3: return None
    O = swings[nsw - 1]; A = swings[nsw - 3]; Bp = swings[nsw - 2]   # down: A high, B low, O high
    sg = -1 if d == "down" else 1
    n = 1; k = nsw - 1
    while k - 2 >= 0:
        if (swings[k][1] - swings[k - 2][1]) * sg > 0 and k - 3 >= 0 and (swings[k - 1][1] - swings[k - 3][1]) * sg > 0:
            n += 1; k -= 2
        else: break
    return O, A, Bp, n


def main(tf, until=None, live=False, start="2024-01-01"):
    """live=True (observe.py): return the rows (outcomes of recent rows stay blank) instead of writing files."""
    end_t = until or CUT
    c5, T5, H5, L5, gaps, dend = load(until=end_t, start=start)
    B = [b for b in bars.build(c5, tf) if b["known"] <= end_t]
    atr = atr14(B); C = np.array([b["c"] for b in B]); rsi = rsi14(C); rei = mo.rei(B)
    known = np.array([b["known"].timestamp() for b in B])
    S, _ = td.sequential(B, dict(light=True))
    st, swings = zigzag(B, atr)
    nominal = (B[1]["known"] - B[1]["t"]).total_seconds() if tf != "1dfx" else 86400
    # higher timeframe: last closed bar's zigzag direction, TD counts
    hB = bars.build(c5, HTF[tf]); hB = [b for b in hB if b["known"] <= end_t]
    hknown = np.array([b["known"].timestamp() for b in hB]); hatr = atr14(hB); hst, _ = zigzag(hB, hatr)
    hS, _ = td.sequential(hB, dict(light=True))
    # FX day and week
    D = bars.build(c5, "1dfx"); Dk = np.array([b["known"].timestamp() for b in D]); Dt = np.array([b["t"].timestamp() for b in D])
    W = bars.build(c5, "1wfx"); Wk = np.array([b["known"].timestamp() for b in W])
    Dc = np.array([b["c"] for b in D]); ema = np.full(len(D), np.nan); a = 2 / 21
    for i in range(len(D)): ema[i] = Dc[i] if i == 0 else ema[i - 1] + a * (Dc[i] - ema[i - 1])
    rng = np.array([b["h"] - b["l"] for b in D])
    # running day extremes per 5-minute candle
    day_of5 = np.searchsorted(Dt, T5, side="right") - 1
    dh = np.empty(len(T5)); dl = np.empty(len(T5))
    for j in range(len(T5)):
        if j == 0 or day_of5[j] != day_of5[j - 1]: dh[j], dl[j] = H5[j], L5[j]
        else: dh[j], dl[j] = max(dh[j - 1], H5[j]), min(dl[j - 1], L5[j])
    gapk = lambda t0, t1: (lambda k: k < len(gaps) and gaps[k] <= t1)(np.searchsorted(gaps, t0))

    def context(i, d, E):
        t = known[i]; sg = -1 if d == "down" else 1; a_ = atr[i]
        f = {}
        # FX day containing the decision, and the previous complete day
        di = np.searchsorted(Dt, t - 1, side="right") - 1
        pd_ = di - 1
        while pd_ >= 0 and Dk[pd_] > t: pd_ -= 1
        if pd_ < 20: return None
        P = D[pd_]; adr = rng[pd_ - 19:pd_ + 1].mean()
        j5 = np.searchsorted(T5, t - 300, side="right") - 1
        f["adr_atr"] = adr / a_
        f["day_used"] = (dh[j5] - dl[j5]) / adr if day_of5[j5] == di else 0.0
        f["ext_is_day_ext"] = float((E <= dl[j5] + 1e-9) if d == "down" else (E >= dh[j5] - 1e-9)) if day_of5[j5] == di else 0.0
        f["from_day_open_adr"] = sg * (E - D[di]["o"]) / adr
        wi = np.searchsorted(Wk, t, side="right") - 1
        # levels: candidates ahead (beyond E in the move direction), in ATR; also how many already passed
        piv = (P["h"] + P["l"] + P["c"]) / 3
        lv = {}
        if d == "down":
            lv["S1"] = 2 * piv - P["h"]; lv["S2"] = piv - (P["h"] - P["l"]); lv["S3"] = P["l"] - 2 * (P["h"] - piv)
            lv["PDL"] = P["l"]
            if wi >= 0: lv["PWL"] = W[wi]["l"]
        else:
            lv["R1"] = 2 * piv - P["l"]; lv["R2"] = piv + (P["h"] - P["l"]); lv["R3"] = P["h"] + 2 * (piv - P["l"])
            lv["PDH"] = P["h"]
            if wi >= 0: lv["PWH"] = W[wi]["h"]
        x = P["h"] + 2 * P["l"] + P["c"] if P["c"] < P["o"] else (2 * P["h"] + P["l"] + P["c"] if P["c"] > P["o"] else P["h"] + P["l"] + 2 * P["c"])
        lv["RP"] = (x / 2 - P["h"]) if d == "down" else (x / 2 - P["l"])
        rn = math.floor(E / 50) * 50 if d == "down" else math.ceil(E / 50) * 50
        if rn == E: rn += 50 * sg
        lv["R50"] = rn
        for k_, v in lv.items():
            f["lvl_" + k_] = sg * (v - E) / a_          # >0 ahead, <0 already passed
        f["ema20_align"] = float(sg * (Dc[pd_] - ema[pd_]) > 0)
        f["hour_uk"] = B[i]["known"].astimezone(bars.UK).hour + B[i]["known"].astimezone(bars.UK).minute / 60
        f["dow"] = B[i]["known"].astimezone(bars.UK).weekday()
        f["day_frac"] = (t - D[di]["t"].timestamp()) / 86400
        return f, lv

    def common(i, d, E, iE, nsw):
        a_ = atr[i]; sg = -1 if d == "down" else 1
        ls = leg_stats(swings, nsw, d)
        if ls is None: return None
        O, A, Bp, legn = ls
        f = {}
        f["move_atr"] = sg * (E - O[1]) / a_
        f["move_bars"] = i - O[2]
        f["pull_atr"] = -sg * (C[i] - E) / a_
        f["leg_n"] = legn
        prev = abs(Bp[1] - A[1]); cm = abs(O[1] - Bp[1])
        f["leg_ratio"] = f["move_atr"] * a_ / prev if prev else np.nan
        f["counter_retr"] = cm / prev if prev else np.nan
        f["beyond_prev"] = float(sg * (E - Bp[1]) > 0)
        fl = {}
        if prev:
            for r in FIBS:
                fl["F%.3f" % r] = O[1] + sg * r * prev
            ahead = [sg * (v - E) / a_ for v in fl.values() if sg * (v - E) > 0]
            f["fib_next"] = min(ahead) if ahead else np.nan
        else: f["fib_next"] = np.nan
        f["atr_ratio"] = a_ / np.nanmean(atr[max(0, i - 100):i + 1])
        f["speed6"] = sg * (C[i] - C[max(0, i - 6)]) / a_
        f["rsi"] = rsi[i] if d == "up" else 100 - rsi[i]
        # divergence: the move is beyond the previous same-direction extreme but RSI is not
        if f["beyond_prev"]:
            rb = rsi[Bp[2]] if d == "up" else 100 - rsi[Bp[2]]
            f["rsi_div"] = float(f["rsi"] < rb)
        else: f["rsi_div"] = -1.0
        r_ = rei[i]
        f["rei"] = (r_ if d == "up" else -r_) if r_ is not None else np.nan
        side = "buy" if d == "down" else "sell"     # exhaustion side of a down move is the buy setup
        f["td_setup"] = S[i]["setup"][side] or 0
        f["td_seq"] = S[i]["cd"][side] or 0
        f["td_combo"] = S[i]["combo"][side] or 0
        hi = np.searchsorted(hknown, known[i], side="right") - 1
        if hi >= 0 and hst[hi]:
            f["htf_align"] = float(hst[hi]["d"] == d)
            f["htf_setup"] = hS[hi]["setup"][side] or 0
            f["htf_seq"] = hS[hi]["cd"][side] or 0
            f["htf_combo"] = hS[hi]["combo"][side] or 0
        f["origin_t"] = B[O[2]]["t"].isoformat()
        if live: f["origin_p"] = O[1]; f["extreme_t"] = B[iE]["t"].isoformat()
        return f, fl

    X, Rr, St = [], [], []
    for i in range(len(B)):
        s = st[i]
        if s is None or i < CLEAN + 100 or gapk(B[i - CLEAN]["t"].timestamp(), known[i]): continue
        t0 = known[i]; a_ = atr[i]; tmax = t0 + HORIZON * nominal
        if s["fresh"] and not s["rev"]:
            d, E = s["d"], s["E"]
            cm = common(i, d, E, s["iE"], s["nsw"]); cx = context(i, d, E)
            if cm and cx:
                f, fl = cm; g, lv = cx; f.update(g)
                trav, secs = terminate(T5, H5, L5, gaps, dend, d == "down", t0, E, K * a_, tmax)
                sg = -1 if d == "down" else 1
                cands = {**fl, **lv}
                X.append(dict(t=B[i]["known"].isoformat(), dir=d, E=E, atr=a_, close=C[i],
                              y=(trav / a_) if trav is not None else "", secs=secs if secs is not None else "",
                              term=(E + sg * trav) if trav is not None else "", cens=int(trav is None),
                              cands=json.dumps({k_: round(v, 1) for k_, v in cands.items()}), **f))
        if live and i == len(B) - 1 and not s["fresh"] and not s["rev"]:
            # observation only: the active move's state at the latest bar (no new extreme, no reversal)
            d, E = s["d"], s["E"]
            cm = common(i, d, E, s["iE"], s["nsw"]); cx = context(i, d, E)
            if cm and cx:
                f, fl = cm; g, lv = cx; f.update(g)
                St.append(dict(t=B[i]["known"].isoformat(), dir=d, E=E, atr=a_, close=C[i],
                               cands=json.dumps({k_: round(v, 1) for k_, v in {**fl, **lv}.items()}), **f))
        if s["rev"]:
            od, E0, iE0 = s["term"]; d = s["d"]; En = s["E"]           # terminated old move; new move direction d
            cm = common(i, d, En, s["iE"], s["nsw"]); cx = context(i, d, En)
            if cm and cx:
                f, fl = cm; g, lv = cx; f.update(g)
                old = abs(E0 - swings[s["nsw"] - 2][1])                  # terminated move: previous swing -> E0
                trav, secs = terminate(T5, H5, L5, gaps, dend, d == "down", t0, En, K * a_, tmax)
                sg = -1 if d == "down" else 1
                ret = {"T%.3f" % r: E0 + sg * r * old for r in RETR}
                cands = {**ret, **lv}
                Rr.append(dict(t=B[i]["known"].isoformat(), dir=d, E0=E0, En=En, atr=a_, close=C[i], old_move=old,
                               old_atr=old / a_, sofar_atr=sg * (En - E0) / a_,
                               y=(sg * (En + sg * trav - E0) / a_) if trav is not None else "",
                               term=(En + sg * trav) if trav is not None else "", cens=int(trav is None),
                               secs=secs if secs is not None else "",
                               cands=json.dumps({k_: round(v, 1) for k_, v in cands.items()}), **f))
    if live: return X, Rr, St
    for name, rows in (("X", X), ("R", Rr)):
        keys = []
        for r in rows:
            for k_ in r:
                if k_ not in keys: keys.append(k_)
        with gzip.open(os.path.join(HERE, f"rows_{tf}_{name}.csv.gz"), "wt", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=keys); w.writeheader(); w.writerows(rows)
        print(tf, name, len(rows), "rows", flush=True)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "1h")
