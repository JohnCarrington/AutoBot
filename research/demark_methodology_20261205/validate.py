"""DeMark analytical validation (owner's decisions, 5 December 2026). Rules frozen in PROTOCOL.md before the run.
Analytical only: no trading rules, no profitability. 4 December 2026 is excluded (data cut at the 3 Dec FX close).

Writes validation_output.txt (all tables) and validation_rows.csv.gz (every measured row, for audit).
Run (needs numpy; the project venv has none, so a separate venv was used):  python validate.py            (full)      python validate.py smoke   (Jan-Apr 2024 only, plumbing check)
"""
import sys, gzip, csv, random, bisect
from datetime import datetime, timedelta, timezone
import numpy as np
import bars, td, momentum as mo

UTC = timezone.utc
SMOKE = len(sys.argv) > 1 and sys.argv[1] == "smoke"
CUT = datetime(2024, 5, 1, tzinfo=UTC) if SMOKE else datetime(2026, 12, 3, 22, tzinfo=UTC)   # 3 Dec FX close
START = datetime(2024, 3, 1, tzinfo=UTC)          # first decision; earlier data is indicator warm-up
TFS = ["15m", "30m", "1h", "2h", "4h", "1dfx", "1duk", "1wfx"]
NOMINAL = {"15m": 900, "30m": 1800, "1h": 3600, "2h": 7200, "4h": 14400, "1dfx": 86400, "1duk": 86400, "1wfx": 604800}
M2_TFS = ["1h", "4h", "1dfx", "1duk"]
PARTNER = {"1h": "4h", "4h": "1dfx", "1dfx": "4h", "1duk": "4h"}
MTF_SET = {"1dfx": ["1h", "2h", "4h", "1dfx", "1wfx"], "1duk": ["1h", "2h", "4h", "1duk", "1wfx"],
           "4h": ["1h", "2h", "4h", "1dfx", "1wfx"], "1h": ["1h", "2h", "4h", "1dfx", "1wfx"]}
RECYCLES = ["perl2008", "da"]
COMBOS = ["v1", "v2a", "v2b"]
KS = [1.5, 1.0, 2.5]            # termination reversal = k x ATR14 of the timeframe; 1.5 primary
HORIZON = 100                   # bars of the timeframe; not terminated by then = censored
GAP = timedelta(hours=12)       # a missing stretch longer than this on a trading day is a data gap
LOOKBACK_CLEAN = 40             # a bar is usable only if no gap lies within its previous 40 bars
NEAR = 0.5                      # "near termination": remaining travel <= 0.5 ATR
HIT = 0.25                      # projection "hit": |projected - actual| <= 0.25 ATR
NCTRL = 5
BOOT = 1000
PERM = 500
RNG = random.Random(20261205)
OUT = []


def p(*a): OUT.append(" ".join(str(x) for x in a))


# ------------------------------------------------------------------ data
c5 = bars.load5("2024-01-01", until=CUT)
T5 = np.array([c["t"].timestamp() for c in c5]); H5 = np.array([c["h"] for c in c5]); L5 = np.array([c["l"] for c in c5])
GAPS = []
for a, b in zip(c5, c5[1:]):
    d = b["t"] - a["t"]
    if d > GAP and not (a["t"].weekday() == 4 and d < timedelta(days=2, hours=6)):
        GAPS.append((a["t"].timestamp() + 300, b["t"].timestamp()))
GAP_STARTS = np.array([g[0] for g in GAPS]) if GAPS else np.array([])
DATA_END = T5[-1] + 300


def next_gap_after(t):
    k = np.searchsorted(GAP_STARTS, t)
    return GAP_STARTS[k] if k < len(GAP_STARTS) else DATA_END


def gap_within(t0, t1):
    k = np.searchsorted(GAP_STARTS, t0)
    return k < len(GAP_STARTS) and GAP_STARTS[k] <= t1


def terminate(down, t0, p0, R, tmax):
    """Termination of the active move after decision time t0 at price p0 (PROTOCOL.md 2.2). down=True: follow 5-minute
    lows; the running extreme starts at p0; the move terminates at the first candle whose high reaches extreme + R
    (the rally is tested against the extreme BEFORE that candle). Returns (travel >= 0, seconds to the extreme,
    censored)."""
    tend = min(tmax, next_gap_after(t0), DATA_END)
    s = np.searchsorted(T5, t0); e = np.searchsorted(T5, tend)
    if e <= s: return None, None, True
    if down:
        ext = np.minimum.accumulate(np.concatenate(([p0], L5[s:e])))[:-1]
        hit = np.nonzero(H5[s:e] >= ext + R)[0]
    else:
        ext = np.maximum.accumulate(np.concatenate(([p0], H5[s:e])))[:-1]
        hit = np.nonzero(L5[s:e] <= ext - R)[0]
    if not len(hit): return None, None, True
    h = hit[0]; x = ext[h]
    travel = (p0 - x) if down else (x - p0)
    if travel <= 0: return 0.0, 0.0, False
    seg = L5[s:s + h] if down else H5[s:s + h]
    j = int(np.argmin(seg)) if down else int(np.argmax(seg))
    return float(travel), float(T5[s + j] - t0), False


# ------------------------------------------------------------------ per-timeframe indicators
def atr14(B):
    tr = [td.true_range(B, j) for j in range(len(B))]
    out = [None] * len(B)
    for i in range(14, len(B)): out[i] = sum(tr[i - 13:i + 1]) / 14
    return out


TF = {}
for tf in TFS:
    B = [b for b in bars.build(c5, tf) if b["known"] <= CUT]
    known = np.array([b["known"].timestamp() for b in B])
    clean = [False] * len(B)
    for i in range(LOOKBACK_CLEAN, len(B)):
        clean[i] = not gap_within(B[i - LOOKBACK_CLEAN]["t"].timestamp(), known[i])
    d = dict(B=B, known=known, atr=atr14(B), rei=mo.rei(B), dem=mo.demarker(B), clean=clean, var={})
    for r in RECYCLES:
        for v in COMBOS:
            S, E = td.sequential(B, dict(recycle=r, combo=v, light=True))
            n = len(B)
            st = {}
            for cnt in ("cd", "combo"):
                for side in ("buy", "sell"):
                    st[(cnt, side)] = [S[i][cnt][side] or 0 for i in range(n)]
            last13 = {(cnt, side): [None] * n for cnt in ("cd", "combo") for side in ("buy", "sell")}
            ev13 = {(cnt, side): {} for cnt in ("cd", "combo") for side in ("buy", "sell")}
            for e in E:
                if e["kind"] in ("cd13", "combo13"):
                    cnt = "cd" if e["kind"] == "cd13" else "combo"
                    st[(cnt, e["side"])][e["i"]] = 13; ev13[(cnt, e["side"])][e["i"]] = e
            for key in last13:
                lst = None
                for i in range(n):
                    if st[key][i] == 13: lst = i
                    last13[key][i] = lst
            extra = dict(cd_setup={s: [S[i]["cd_setup"][s] for i in range(n)] for s in ("buy", "sell")},
                         combo_setup={s: [S[i]["combo_setup"][s] for i in range(n)] for s in ("buy", "sell")},
                         bar8={s: [S[i]["cd_bar8_close"][s] for i in range(n)] for s in ("buy", "sell")},
                         lastc={s: [S[i]["combo_lastc"][s] for i in range(n)] for s in ("buy", "sell")})
            setups = [e for e in E if e["kind"] == "setup9"]
            d["var"][(r, v)] = dict(st=st, last13=last13, ev13=ev13, setups=setups, **extra)
            del S
    TF[tf] = d
    print("built", tf, len(B), flush=True)


def stage(tf, r, v, side, i, which="any"):
    """PROTOCOL.md 2.4: countdown value of the active count; 13 if a 13 completed on this bar or the 2 before."""
    if i is None or i < 0: return 0
    V = TF[tf]["var"][(r, v)]
    out = 0
    for cnt in (("cd", "combo") if which == "any" else (which,)):
        val = V["st"][(cnt, side)][i]
        l13 = V["last13"][(cnt, side)][i]
        if l13 is not None and i - l13 <= 2: val = 13
        out = max(out, val)
    return out


def idx_at(tf, t):
    """last bar of tf closed at or before epoch t"""
    k = np.searchsorted(TF[tf]["known"], t, side="right") - 1
    return int(k) if k >= 0 else None


def week(t):
    y, w, _ = datetime.fromtimestamp(t, UTC).isocalendar(); return f"{y}-{w:02d}"


RUNS = {}


def rei_state(tf, i, down, band=45):
    """PROTOCOL 2.5: consecutive bars up to i beyond the band in the move's direction (oversold for a down move)."""
    R = TF[tf]["rei"]
    if R[i] is None: return "na"
    key = (tf, down, band)
    if key not in RUNS:
        run, k = [0] * len(R), 0
        for j, x in enumerate(R):
            k = k + 1 if (x is not None and ((x < -band) if down else (x > band))) else 0
            run[j] = k
        RUNS[key] = run
    k = RUNS[key][i]
    return "none" if k == 0 else ("mild" if k < 6 else "severe")


def divergence(tf, i, ref, down, osc="rei"):
    if ref is None: return None
    B = TF[tf]["B"]; O = TF[tf][osc]
    if O[i] is None or O[ref] is None: return None
    if down: return B[i]["l"] < B[ref]["l"] and O[i] > O[ref]
    return B[i]["h"] > B[ref]["h"] and O[i] < O[ref]


def measure(tf, i, down):
    d = TF[tf]; B = d["B"]; a = d["atr"][i]
    t0 = d["known"][i]; tmax = t0 + HORIZON * NOMINAL[tf]
    res = {}
    for k in KS:
        tr, sec, cen = terminate(down, t0, B[i]["c"], k * a, tmax)
        res[k] = (tr, sec, cen)
    return res


# ------------------------------------------------------------------ M1: stage events and matched controls
rows_m1, ctrl = [], {}
for tf in TFS:
    d = TF[tf]; B = d["B"]; n = len(B)
    for side in ("buy", "sell"):
        down = side == "buy"; sg = 1 if down else -1
        pool = []
        for i in range(20, n):
            if B[i]["known"] < START or not d["clean"][i] or d["atr"][i] is None: continue
            cl = [B[j]["c"] for j in range(i - 12, i + 1)]
            if (down and B[i]["c"] == min(cl) and B[i]["c"] < B[i - 4]["c"]) or \
               (not down and B[i]["c"] == max(cl) and B[i]["c"] > B[i - 4]["c"]):
                ext = ((max(b["h"] for b in B[i - 19:i + 1]) - B[i]["c"]) if down else
                       (B[i]["c"] - min(b["l"] for b in B[i - 19:i + 1]))) / d["atr"][i]
                pool.append(dict(i=i, ext=ext, m=measure(tf, i, down)))
        if len(pool) < 20: ctrl[(tf, side)] = (pool, [], {}); continue
        qs = list(np.quantile([c["ext"] for c in pool], [0.2, 0.4, 0.6, 0.8]))
        bins = {}
        for c in pool:
            c["bin"] = bisect.bisect(qs, c["ext"]); bins.setdefault(c["bin"], []).append(c)
        ctrl[(tf, side)] = (pool, qs, bins)
    print("controls", tf, flush=True)

COUNTERS = [("cd", r, "v1") for r in RECYCLES] + [("combo", r, v) for r in RECYCLES for v in COMBOS]


def cname(cnt, r, v): return f"SEQ-{r}" if cnt == "cd" else f"COMBO-{v}-{r}"


for tf in TFS:
    d = TF[tf]; B = d["B"]; n = len(B)
    for (cnt, r, v) in COUNTERS:
        V = d["var"][(r, v)]
        for side in ("buy", "sell"):
            down = side == "buy"
            pool, qs, bins = ctrl[(tf, side)]
            s_ = V["st"][(cnt, side)]
            for i in range(1, n):
                if B[i]["known"] < START or not d["clean"][i] or d["atr"][i] is None or i < 20: continue
                prev = s_[i - 1] if s_[i - 1] != 13 else 0
                cur = s_[i]
                stages = [k for k in range(9, 14) if prev < k <= cur]
                if not stages: continue
                m = measure(tf, i, down)
                ext = ((max(b["h"] for b in B[i - 19:i + 1]) - B[i]["c"]) if down else
                       (B[i]["c"] - min(b["l"] for b in B[i - 19:i + 1]))) / d["atr"][i]
                ref = (V["cd_setup"] if cnt == "cd" else V["combo_setup"])[side][i]
                if cur == 13: ref = V["ev13"][(cnt, side)][i]["setup_i"]
                others = 0
                for tf2 in ("15m", "30m", "1h", "2h", "4h", "1dfx", "1wfx"):
                    if tf2 == tf or (tf == "1duk" and tf2 == "1dfx"): continue
                    if stage(tf2, r, v, side, idx_at(tf2, d["known"][i])) >= 11: others += 1
                b_ = bins.get(bisect.bisect(qs, ext), []) if bins else []
                cs = [RNG.choice(b_) for _ in range(NCTRL)] if b_ else []
                risk = V["ev13"][(cnt, side)][i]["risk"] if cur == 13 else None
                for k in stages:
                    rows_m1.append(dict(tf=tf, counter=cname(cnt, r, v), side=side, stage=k, i=i, t=d["known"][i],
                                        atr=d["atr"][i], m=m, ext=ext, ctrls=cs, rei=rei_state(tf, i, down),
                                        rei40=rei_state(tf, i, down, 40), div=divergence(tf, i, ref, down),
                                        divdem=divergence(tf, i, ref, down, "dem"), others=others, risk=risk))
    print("events", tf, len(rows_m1), flush=True)


# ------------------------------------------------------------------ statistics helpers
def cluster_boot(vals, weeks, stat=np.median, nb=BOOT):
    """95% interval of stat(vals) resampling whole weeks."""
    if len(vals) < 5: return (None, None)
    g = {}
    for x, w in zip(vals, weeks): g.setdefault(w, []).append(x)
    keys = list(g)
    rs = []
    rng = np.random.default_rng(7)
    for _ in range(nb):
        pick = rng.integers(0, len(keys), len(keys))
        xs = [x for k in pick for x in g[keys[k]]]
        rs.append(stat(xs))
    return (float(np.percentile(rs, 2.5)), float(np.percentile(rs, 97.5)))


def f(x, nd=2):
    return "-" if x is None or (isinstance(x, float) and np.isnan(x)) else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


def ci(c, nd=2): return f"[{f(c[0], nd)}, {f(c[1], nd)}]"


def m1_summary(rows, k=1.5, label=""):
    ev, ct, dif, wk, near_e, near_c, tm, pips = [], [], [], [], [], [], [], []
    cen = 0
    for r in rows:
        tr, sec, c = r["m"][k]
        if c: cen += 1; continue
        ctr = [x["m"][k][0] / TF[r["tf"]]["atr"][x["i"]] for x in r["ctrls"] if not x["m"][k][2]]
        if not ctr: continue
        e = tr / r["atr"]
        ev.append(e); ct.extend(ctr); dif.append(e - float(np.median(ctr))); wk.append(week(r["t"]))
        near_e.append(e <= NEAR); near_c.append(np.mean([x <= NEAR for x in ctr]))
        tm.append(sec / NOMINAL[r["tf"]]); pips.append(tr)
    if not ev: return None
    dci = cluster_boot(dif, wk)
    nd = [a - b for a, b in zip(near_e, near_c)]
    nci = cluster_boot(nd, wk, np.mean)
    return dict(n=len(ev), cen=cen, med_e=float(np.median(ev)), med_c=float(np.median(ct)), dif=float(np.median(dif)),
                dci=dci, near_e=float(np.mean(near_e)), near_c=float(np.mean(near_c)), nci=nci,
                med_t=float(np.median(tm)), p75_t=float(np.percentile(tm, 75)), med_pips=float(np.median(pips)))


HDR = "  {:<22} {:>5} {:>4} | {:>6} {:>6} {:>6} {:<16} | {:>5} {:>5} {:<15} | {:>6} {:>6} {:>6}".format(
    "group", "n", "cens", "travE", "travC", "diff", "diff 95%CI", "nearE", "nearC", "near diff CI", "pips", "bars", "bars75")


def m1_line(lbl, s):
    if s is None: return f"  {lbl:<22}  (no rows)"
    return "  {:<22} {:>5} {:>4} | {:>6} {:>6} {:>6} {:<16} | {:>5} {:>5} {:<15} | {:>6} {:>6} {:>6}".format(
        lbl, s["n"], s["cen"], f(s["med_e"]), f(s["med_c"]), f(s["dif"]), ci(s["dci"]), f(s["near_e"]), f(s["near_c"]),
        ci(s["nci"]), f(s["med_pips"], 1), f(s["med_t"], 1), f(s["p75_t"], 1))


# ------------------------------------------------------------------ M1 output
p("# DeMark analytical validation: output (rules frozen in PROTOCOL.md)")
p(f"data {c5[0]['t']} .. cut {CUT} (4 Dec 2026 excluded); decisions from {START}; gaps excluded: {len(GAPS)}")
p("All travel in ATR14 units of the event's timeframe unless 'pips'. travE/travC = median remaining travel of events /"
  " of extension-matched controls; diff = median of (event - median of its 5 controls); near = share with remaining"
  " travel <= 0.5 ATR; bars = median remaining time to the termination extreme in bars of the timeframe.")
p("CIs: 95%, resampling whole weeks (rows within a week are not independent).\n")
p("## M1. Remaining travel and time at each countdown stage (sides pooled; k=1.5 termination)")
for tf in TFS:
    p(f"\n### {tf}"); p(HDR)
    for (cnt, r, v) in COUNTERS:
        nm = cname(cnt, r, v)
        for k in range(9, 14):
            rs = [x for x in rows_m1 if x["tf"] == tf and x["counter"] == nm and x["stage"] == k]
            p(m1_line(f"{nm} {k}", m1_summary(rs)))
p("\n### M1 sensitivity: termination k = 1.0 and 2.5 (SEQ-perl2008 and COMBO-v1-perl2008, stages 9 and 13)")
for kk in (1.0, 2.5):
    p(f"k={kk}"); p(HDR)
    for tf in TFS:
        for nm in ("SEQ-perl2008", "COMBO-v1-perl2008"):
            for k in (9, 13):
                rs = [x for x in rows_m1 if x["tf"] == tf and x["counter"] == nm and x["stage"] == k]
                p(m1_line(f"{tf} {nm[:9]} {k}", m1_summary(rs, kk)))
p("\n### M1 by year (stage 13, k=1.5)"); p(HDR)
for tf in TFS:
    for nm in ("SEQ-perl2008", "COMBO-v1-perl2008"):
        for y in (2024, 2025, 2026):
            rs = [x for x in rows_m1 if x["tf"] == tf and x["counter"] == nm and x["stage"] == 13 and
                  datetime.fromtimestamp(x["t"], UTC).year == y]
            p(m1_line(f"{tf} {nm[:9]} {y}", m1_summary(rs)))
p("\n### M1 by side (stage 13, k=1.5)"); p(HDR)
for tf in TFS:
    for nm in ("SEQ-perl2008", "COMBO-v1-perl2008"):
        for sd in ("buy", "sell"):
            rs = [x for x in rows_m1 if x["tf"] == tf and x["counter"] == nm and x["stage"] == 13 and x["side"] == sd]
            p(m1_line(f"{tf} {nm[:9]} {sd}", m1_summary(rs)))

# ------------------------------------------------------------------ M3 / M4 / M5 on stage events
p("\n## M3. Simultaneous progression: events at stage >= 11, by number of OTHER timeframes at stage >= 11 at the same moment")
p(HDR)
for nm in ("SEQ-perl2008", "SEQ-da", "COMBO-v1-perl2008", "COMBO-v1-da", "COMBO-v2a-perl2008", "COMBO-v2b-perl2008"):
    for grp, cond in (("0", lambda o: o == 0), ("1", lambda o: o == 1), ("2+", lambda o: o >= 2)):
        rs = [x for x in rows_m1 if x["counter"] == nm and x["stage"] >= 11 and cond(x["others"]) and x["tf"] != "15m"]
        p(m1_line(f"{nm[:14]} oth={grp}", m1_summary(rs)))
p("per timeframe (SEQ-perl2008 + COMBO-v1-perl2008 pooled, stage >= 11):"); p(HDR)
for tf in TFS:
    for grp, cond in (("0", lambda o: o == 0), ("1", lambda o: o == 1), ("2+", lambda o: o >= 2)):
        rs = [x for x in rows_m1 if x["tf"] == tf and x["counter"] in ("SEQ-perl2008", "COMBO-v1-perl2008")
              and x["stage"] >= 11 and cond(x["others"])]
        p(m1_line(f"{tf} oth={grp}", m1_summary(rs)))

p("\n## M4. Momentum divergence at stage >= 11 (price beyond the setup-9 extreme, oscillator not; PROTOCOL 2.6)")
p(HDR)
for osc in ("div", "divdem"):
    for nm in ("SEQ-perl2008", "COMBO-v1-perl2008", "SEQ-da", "COMBO-v1-da"):
        for val in (True, False):
            rs = [x for x in rows_m1 if x["counter"] == nm and x["stage"] >= 11 and x[osc] is val]
            p(m1_line(f"{osc[:6]} {nm[:12]} {'yes' if val else 'no'}", m1_summary(rs)))
p("per timeframe, REI divergence, SEQ+COMBO-v1 perl2008:"); p(HDR)
for tf in TFS:
    for val in (True, False):
        rs = [x for x in rows_m1 if x["tf"] == tf and x["counter"] in ("SEQ-perl2008", "COMBO-v1-perl2008")
              and x["stage"] >= 11 and x["div"] is val]
        p(m1_line(f"{tf} div {'yes' if val else 'no'}", m1_summary(rs)))

p("\n## M5. TD REI state at the event (none / mild <6 bars beyond band / severe >=6 bars), stage >= 11")
p(HDR)
for band in ("rei", "rei40"):
    for nm in ("SEQ-perl2008", "COMBO-v1-perl2008", "SEQ-da", "COMBO-v1-da"):
        for val in ("none", "mild", "severe"):
            rs = [x for x in rows_m1 if x["counter"] == nm and x["stage"] >= 11 and x[band] == val]
            p(m1_line(f"{'45' if band == 'rei' else '40'} {nm[:12]} {val}", m1_summary(rs)))
p("per timeframe (+-45), SEQ+COMBO-v1 perl2008:"); p(HDR)
for tf in TFS:
    for val in ("none", "mild", "severe"):
        rs = [x for x in rows_m1 if x["tf"] == tf and x["counter"] in ("SEQ-perl2008", "COMBO-v1-perl2008")
              and x["stage"] >= 11 and x["rei"] == val]
        p(m1_line(f"{tf} {val}", m1_summary(rs)))
print("M1/M3-M5 done", flush=True)


# ------------------------------------------------------------------ M6: TD Risk Levels
def risk_case(tf, i, down, level, window_bars):
    """break = first 5-minute candle beyond the level within the window after the bar's close; if broken, the further
    travel beyond the level until termination (same k=1.5 rule, extreme starting at the level)."""
    d = TF[tf]; t0 = d["known"][i]; a = d["atr"][i]
    tw = min(t0 + window_bars * NOMINAL[tf], next_gap_after(t0), DATA_END)
    s = np.searchsorted(T5, t0); e = np.searchsorted(T5, tw)
    if e <= s or t0 + window_bars * NOMINAL[tf] > DATA_END: return None
    seg = L5[s:e] if down else H5[s:e]
    br = np.nonzero(seg < level if down else seg > level)[0]
    if not len(br): return dict(broken=False)
    tb = T5[s + br[0]]
    tr, sec, cen = terminate(down, tb, level, 1.5 * a, tb + HORIZON * NOMINAL[tf])
    if cen: return None
    return dict(broken=True, beyond=tr / a)


p("\n## M6. TD Risk Levels: does a break mean the exhaustion failed? (k=1.5)")
p("For each completed 13 (window 12 bars) and each setup 9 perfected on its bar (window 4 bars): break = a 5-minute"
  " extreme beyond the level inside the window. 'beyond' = further travel past the level after the break (ATR)."
  " Control: extension-matched fresh-extreme bars with a level at the same ATR-scaled distance from the close.")
p("  {:<26} {:>5} {:>7} {:>7} | {:>7} {:>7} {:<16} | {:>7} {:>7}".format(
    "group", "n", "brokE", "brokC", "beyE", "beyC", "beyE-beyC CI", "ge1E", "ge1C"))
risk_rows = []
for tf in TFS:
    d = TF[tf]; B = d["B"]
    for r in RECYCLES:
        for v in COMBOS:
            V = d["var"][(r, v)]
            kinds = [("cd", "13")] if v == "v1" else []
            kinds += [("combo", "13")]
            if v == "v1": kinds += [("setup", "9")]
            for cnt, lab in kinds:
                for side in ("buy", "sell"):
                    down = side == "buy"
                    pool, qs, bins = ctrl[(tf, side)]
                    if cnt == "setup":
                        evs = [(e["i"], e["risk"]) for e in V["setups"] if e["side"] == side and e["perfected"]]
                        W = 4
                    else:
                        evs = [(i, e["risk"]) for i, e in V["ev13"][(cnt, side)].items()]
                        W = 12
                    for i, rl in evs:
                        if B[i]["known"] < START or not d["clean"][i] or d["atr"][i] is None or i < 20: continue
                        rc = risk_case(tf, i, down, rl, W)
                        if rc is None: continue
                        dist = (B[i]["c"] - rl) / d["atr"][i] * (1 if down else -1)
                        ext = ((max(b["h"] for b in B[i - 19:i + 1]) - B[i]["c"]) if down else
                               (B[i]["c"] - min(b["l"] for b in B[i - 19:i + 1]))) / d["atr"][i]
                        b_ = bins.get(bisect.bisect(qs, ext), []) if bins else []
                        cs = []
                        for _ in range(NCTRL if b_ else 0):
                            c = RNG.choice(b_); j = c["i"]
                            lvl = B[j]["c"] - dist * d["atr"][j] if down else B[j]["c"] + dist * d["atr"][j]
                            x = risk_case(tf, j, down, lvl, W)
                            if x is not None: cs.append(x)
                        nm = (f"SEQ-{r}" if cnt == "cd" else (f"COMBO-{v}-{r}" if cnt == "combo" else f"SETUP9P-{r}"))
                        risk_rows.append(dict(tf=tf, kind=nm, side=side, t=d["known"][i], rc=rc, cs=cs, dist=dist))


def risk_line(lbl, rows):
    if not rows: return f"  {lbl:<26}  (no rows)"
    be = [r["rc"]["broken"] for r in rows]
    bc = [np.mean([c["broken"] for c in r["cs"]]) for r in rows if r["cs"]]
    ye = [r["rc"]["beyond"] for r in rows if r["rc"]["broken"]]
    yc = [c["beyond"] for r in rows for c in r["cs"] if c["broken"]]
    dif = []
    wk = []
    for r in rows:
        if r["rc"]["broken"]:
            cc = [c["beyond"] for c in r["cs"] if c["broken"]]
            if cc: dif.append(r["rc"]["beyond"] - float(np.median(cc))); wk.append(week(r["t"]))
    return "  {:<26} {:>5} {:>7} {:>7} | {:>7} {:>7} {:<16} | {:>7} {:>7}".format(
        lbl, len(rows), f(float(np.mean(be))), f(float(np.mean(bc))) if bc else "-",
        f(float(np.median(ye))) if ye else "-", f(float(np.median(yc))) if yc else "-",
        ci(cluster_boot(dif, wk)) if dif else "-",
        f(float(np.mean([y >= 1 for y in ye]))) if ye else "-", f(float(np.mean([y >= 1 for y in yc]))) if yc else "-")


for tf in TFS:
    for nm in sorted(set(r["kind"] for r in risk_rows)):
        p(risk_line(f"{tf} {nm}", [r for r in risk_rows if r["tf"] == tf and r["kind"] == nm]))
p("pooled over timeframes:")
for nm in sorted(set(r["kind"] for r in risk_rows)):
    p(risk_line(f"all {nm}", [r for r in risk_rows if r["kind"] == nm]))
print("M6 done", flush=True)


# ------------------------------------------------------------------ M2: projected termination price accuracy
def range_projection(b):
    o, h, l, c = b["o"], b["h"], b["l"], b["c"]
    X = (h + 2 * l + c) / 2 if c < o else ((2 * h + l + c) / 2 if c > o else (h + l + 2 * c) / 2)
    return X - h, X - l


def points(B, kind):
    out = []
    for j in range(1, len(B) - 1):
        if kind == "low" and B[j]["l"] < B[j - 1]["l"] and B[j]["l"] < B[j + 1]["l"]: out.append(j)
        if kind == "high" and B[j]["h"] > B[j - 1]["h"] and B[j]["h"] > B[j + 1]["h"]: out.append(j)
    return out


def tdline_breaks(B, down):
    """PROTOCOL 2.8 (exploratory; construction and objective secondary-source only). Level-1 points; the line joins the
    most recent confirmed point to the most recent more extreme point to its left (within 60 bars). Returns
    {bar index of break: (objective, qualified)}."""
    pts = points(B, "low" if down else "high")
    out = {}
    known_pts = []
    pi = 0
    for n in range(2, len(B)):
        while pi < len(pts) and pts[pi] + 1 <= n - 1: known_pts.append(pts[pi]); pi += 1
        if len(known_pts) < 2: continue
        p2 = known_pts[-1]
        p1 = None
        for j in reversed(known_pts[:-1]):
            if p2 - j > 60: break
            if (down and B[j]["l"] < B[p2]["l"]) or (not down and B[j]["h"] > B[p2]["h"]): p1 = j; break
        if p1 is None or n <= p2 + 1: continue
        v1 = B[p1]["l"] if down else B[p1]["h"]; v2 = B[p2]["l"] if down else B[p2]["h"]
        sl = (v2 - v1) / (p2 - p1)
        line = lambda j: v1 + sl * (j - p1)
        cur, prev, pp = B[n], B[n - 1], B[n - 2]
        if down and cur["c"] < line(n) and prev["c"] >= line(n - 1):
            dist = max(B[j]["h"] - line(j) for j in range(p1, p2 + 1))
            q1 = prev["c"] > pp["c"] or (prev["c"] < pp["c"] and prev["c"] > prev["o"])
            q2 = cur["o"] < line(n) and cur["l"] < cur["o"]
            q3 = line(n) < prev["c"] - (max(prev["h"], pp["c"]) - prev["c"])
            out[n] = (line(n) - dist, q1 or q2 or q3)
        if not down and cur["c"] > line(n) and prev["c"] <= line(n - 1):
            dist = max(line(j) - B[j]["l"] for j in range(p1, p2 + 1))
            q1 = prev["c"] < pp["c"] or (prev["c"] > pp["c"] and prev["c"] < prev["o"])
            q2 = cur["o"] > line(n) and cur["h"] > cur["o"]
            q3 = line(n) > prev["c"] + (prev["c"] - min(prev["l"], pp["c"]))
            out[n] = (line(n) + dist, q1 or q2 or q3)
    return out


def propulsion(B, i, down, lastpt, frac):
    """PROTOCOL 2.8 (exploratory; secondary formula, own X/Y/Z choice)."""
    j = lastpt
    if j is None or j < 20: return None
    if down:
        Y = B[j]["l"]; X = max(b["h"] for b in B[j - 19:j + 1]); Z = max(b["h"] for b in B[j + 1:i + 1])
        if X <= Y or Z - Y <= 0.236 * (X - Y): return None
        trig, tgt = Z - frac * (X - Y), Z - 2 * frac * (X - Y)
        return tgt if B[i]["c"] < trig and B[i]["c"] > tgt else None
    Y = B[j]["h"]; X = min(b["l"] for b in B[j - 19:j + 1]); Z = min(b["l"] for b in B[j + 1:i + 1])
    if X >= Y or Y - Z <= 0.236 * (Y - X): return None
    trig, tgt = Z + frac * (Y - X), Z + 2 * frac * (Y - X)
    return tgt if B[i]["c"] > trig and B[i]["c"] < tgt else None


PREDS = ["RP", "B1_extreme", "B2_pivot", "B3_typical", "PC", "K2_deeper", "K3_mean", "PROP236", "PROP25", "TDL", "TDLq"]
rows_m2 = []
for tf in M2_TFS:
    d = TF[tf]; B = d["B"]; n = len(B)
    lows_pts, highs_pts = points(B, "low"), points(B, "high")
    tdl = {True: tdline_breaks(B, True), False: tdline_breaks(B, False)}
    for i in range(70, n):
        if B[i]["known"] < START or not d["clean"][i] or d["atr"][i] is None: continue
        if B[i]["c"] < B[i - 4]["c"]: down = True
        elif B[i]["c"] > B[i - 4]["c"]: down = False
        else: continue
        side = "buy" if down else "sell"
        a = d["atr"][i]; b = B[i]
        m = measure(tf, i, down)
        rlo, rhi = range_projection(b)
        P = (b["h"] + b["l"] + b["c"]) / 3
        ext_hist = [(B[j]["c"] - B[j + 1]["l"]) if down else (B[j + 1]["h"] - B[j]["c"]) for j in range(i - 60, i)]
        pr = dict(RP=rlo if down else rhi, B1_extreme=b["l"] if down else b["h"],
                  B2_pivot=(2 * P - b["h"]) if down else (2 * P - b["l"]),
                  B3_typical=(b["c"] - float(np.median(ext_hist))) if down else (b["c"] + float(np.median(ext_hist))))
        pts = lows_pts if down else highs_pts
        k = bisect.bisect_right(pts, i - 1) - 1
        lastpt = pts[k] if k >= 0 else None
        pr["PROP236"] = propulsion(B, i, down, lastpt, 0.236)
        pr["PROP25"] = propulsion(B, i, down, lastpt, 0.25)
        brk = [(j, tdl[down][j]) for j in range(i - 2, i + 1) if j in tdl[down]]
        if brk:
            obj, q = brk[-1][1]
            beyond = (b["c"] > obj) if down else (b["c"] < obj)
            pr["TDL"] = obj if beyond else None
            pr["TDLq"] = obj if (beyond and q) else None
        else:
            pr["TDL"] = pr["TDLq"] = None
        var = {}
        for r in RECYCLES:
            for v in COMBOS:
                V = d["var"][(r, v)]
                s_seq = stage(tf, r, v, side, i, "cd"); s_cmb = stage(tf, r, v, side, i, "combo")
                # next-count requirement (PROTOCOL 2.7)
                pcs = None
                if 0 < V["st"][("cd", side)][i] < 13:
                    pcs = B[i - 1]["l"] if down else B[i - 1]["h"]
                    b8 = V["bar8"][side][i]
                    if V["st"][("cd", side)][i] == 12 and b8 is not None: pcs = min(pcs, b8) if down else max(pcs, b8)
                pcc = None
                cc = V["st"][("combo", side)][i]
                if 0 < cc < 13:
                    lc = V["lastc"][side][i]
                    late = cc >= 10 and v in ("v2a", "v2b")
                    if late and v == "v2a": pcc = lc
                    elif late and v == "v2b": pcc = B[i - 1]["l"] if down else B[i - 1]["h"]
                    else:
                        c_ = [B[i - 1]["l"], b["c"], b["l"]] if down else [B[i - 1]["h"], b["c"], b["h"]]
                        if lc is not None: c_.append(lc)
                        pcc = min(c_) if down else max(c_)
                pc = pcs if (pcs is not None and (pcc is None or V["st"][("cd", side)][i] >= cc)) else pcc
                part = PARTNER[tf]
                ip = idx_at(part, d["known"][i])
                mtf = sum(1 for t2 in MTF_SET[tf] if stage(t2, r, v, side, idx_at(t2, d["known"][i])) >= 11)
                ref = V["cd_setup"][side][i] if V["st"][("cd", side)][i] >= V["st"][("combo", side)][i] else V["combo_setup"][side][i]
                var[(r, v)] = dict(seq=s_seq, cmb=s_cmb, any=max(s_seq, s_cmb), pc=pc,
                                   p_any=stage(part, r, v, side, ip), p_cmb=stage(part, r, v, side, ip, "combo"),
                                   mtf=mtf, div=divergence(tf, i, ref, down))
        rows_m2.append(dict(tf=tf, i=i, t=d["known"][i], down=down, atr=a, close=b["c"], m=m, pr=pr, var=var,
                            rei=rei_state(tf, i, down), year=datetime.fromtimestamp(d["known"][i], UTC).year))
    print("M2 rows", tf, len(rows_m2), flush=True)


def m2_eval(rows, r, v, k=1.5):
    """per predictor: n, MAE (ATR), hit share; plus paired RP-minus-best-baseline difference."""
    res = {}
    keep = []
    for x in rows:
        tr, sec, cen = x["m"][k]
        if cen: continue
        T = x["close"] - tr if x["down"] else x["close"] + tr
        pr = dict(x["pr"]); pc = x["var"][(r, v)]["pc"]
        pr["PC"] = pc
        if pc is not None and pr["RP"] is not None:
            pr["K2_deeper"] = min(pc, pr["RP"]) if x["down"] else max(pc, pr["RP"])
            pr["K3_mean"] = (pc + pr["RP"]) / 2
        else:
            pr["K2_deeper"] = pr["K3_mean"] = None
        errs = {q: (abs(pr[q] - T) / x["atr"] if pr.get(q) is not None else None) for q in PREDS}
        keep.append((x, T, errs, sec))
    for q in PREDS:
        e = [z[2][q] for z in keep if z[2][q] is not None]
        res[q] = (len(e), float(np.mean(e)) if e else None, float(np.mean([y <= HIT for y in e])) if e else None)
    return res, keep


def rp_vs(keep, base):
    d = [z[2]["RP"] - z[2][base] for z in keep if z[2]["RP"] is not None and z[2][base] is not None]
    w = [week(z[0]["t"]) for z in keep if z[2]["RP"] is not None and z[2][base] is not None]
    return (float(np.mean(d)) if d else None), cluster_boot(d, w, np.mean)


def perm_p(keep):
    """offset-shuffled RP: RP's distance from the close (ATR units) permuted across rows."""
    z = [(x, T, er) for x, T, er, _ in keep if er["RP"] is not None]
    if len(z) < 10: return None
    off = [((x["close"] - x["pr"]["RP"]) if x["down"] else (x["pr"]["RP"] - x["close"])) / x["atr"] for x, _, _ in z]
    obs = np.mean([er["RP"] for _, _, er in z])
    rng = np.random.default_rng(11)
    cnt = 0
    for _ in range(PERM):
        o2 = rng.permutation(off)
        mae = np.mean([abs(((x["close"] - o * x["atr"]) if x["down"] else (x["close"] + o * x["atr"])) - T) / x["atr"]
                       for (x, T, _), o in zip(z, o2)])
        cnt += mae <= obs
    return (cnt + 1) / (PERM + 1)


STRATA = [
    ("all active moves", lambda x, V: True),
    ("own SEQ stage 9", lambda x, V: V["seq"] == 9), ("own SEQ stage 10", lambda x, V: V["seq"] == 10),
    ("own SEQ stage 11", lambda x, V: V["seq"] == 11), ("own SEQ stage 12", lambda x, V: V["seq"] == 12),
    ("own SEQ 13 (<=2 bars)", lambda x, V: V["seq"] == 13),
    ("own COMBO stage 9", lambda x, V: V["cmb"] == 9), ("own COMBO stage 10", lambda x, V: V["cmb"] == 10),
    ("own COMBO stage 11", lambda x, V: V["cmb"] == 11), ("own COMBO stage 12", lambda x, V: V["cmb"] == 12),
    ("own COMBO 13 (<=2 bars)", lambda x, V: V["cmb"] == 13),
    ("own any >= 11", lambda x, V: V["any"] >= 11),
    ("PAIR own>=11 & partner>=11", lambda x, V: V["any"] >= 11 and V["p_any"] >= 11),
    ("4DEC own COMBO>=12 & partner COMBO>=11", lambda x, V: V["cmb"] >= 12 and V["p_cmb"] >= 11),
    ("MTF 0 of 5 at >=11", lambda x, V: V["mtf"] == 0), ("MTF 1", lambda x, V: V["mtf"] == 1),
    ("MTF 2", lambda x, V: V["mtf"] == 2), ("MTF 3+", lambda x, V: V["mtf"] >= 3),
    ("own>=11 & REI none", lambda x, V: V["any"] >= 11 and x["rei"] == "none"),
    ("own>=11 & REI mild", lambda x, V: V["any"] >= 11 and x["rei"] == "mild"),
    ("own>=11 & REI severe", lambda x, V: V["any"] >= 11 and x["rei"] == "severe"),
    ("own>=11 & divergence", lambda x, V: V["any"] >= 11 and V["div"] is True),
    ("own>=11 & no divergence", lambda x, V: V["any"] >= 11 and V["div"] is False),
    ("K4 PAIR & REI not severe", lambda x, V: V["any"] >= 11 and V["p_any"] >= 11 and x["rei"] != "severe"),
    ("K5 PAIR & divergence", lambda x, V: V["any"] >= 11 and V["p_any"] >= 11 and V["div"] is True),
    ("REI severe (all)", lambda x, V: x["rei"] == "severe"), ("REI mild (all)", lambda x, V: x["rei"] == "mild"),
    ("REI none (all)", lambda x, V: x["rei"] == "none"),
]

p("\n## M2. Accuracy of projected termination prices (k=1.5): mean |projected - actual termination| in ATR, and hit"
  " share (within 0.25 ATR). RP = TD Range Projection of the next bar. Baselines: B1 current bar extreme, B2 classic"
  " pivot S1/R1, B3 close minus the median next-bar extension of the last 60 bars. PC = next-count requirement price;"
  " K2 = deeper of RP and PC; K3 = their mean. PROP/TDL exploratory (secondary rules). dRP-B = mean paired error"
  " difference RP minus baseline (negative = RP better), week-clustered 95% CI. perm p = share of offset-shuffled RP"
  " levels at least as accurate as RP.")
SUCC = []
for tf in M2_TFS:
    rows_tf = [x for x in rows_m2 if x["tf"] == tf]
    for (r, v) in [(r, v) for r in RECYCLES for v in COMBOS]:
        p(f"\n### {tf}  variant recycle={r} combo={v}")
        p("  {:<40} {:>5} | ".format("stratum", "n") + " ".join(f"{q[:10]:>10}" for q in PREDS) +
          " | {:>7} {:<16} {:>7} {:<16} {:>6}".format("dRP-B1", "CI", "dRP-B3", "CI", "permp"))
        base_keep = None
        for lbl, cond in STRATA:
            if v != "v1" and lbl.startswith("REI") : continue
            rs = [x for x in rows_tf if cond(x, x["var"][(r, v)])]
            if not rs: p(f"  {lbl:<40}     0"); continue
            res, keep = m2_eval(rs, r, v)
            if lbl == "all active moves": base_keep = keep
            d1, c1 = rp_vs(keep, "B1_extreme"); d3, c3 = rp_vs(keep, "B3_typical")
            pp = perm_p(keep) if lbl in ("all active moves", "PAIR own>=11 & partner>=11", "MTF 3+", "own any >= 11",
                                         "4DEC own COMBO>=12 & partner COMBO>=11") else None
            p("  {:<40} {:>5} | ".format(lbl, len(keep)) +
              " ".join(f"{(f(res[q][1]) + '/' + f(res[q][2])) if res[q][0] else '-':>10}" for q in PREDS) +
              " | {:>7} {:<16} {:>7} {:<16} {:>6}".format(f(d1), ci(c1), f(d3), ci(c3), f(pp, 3)))
            if lbl in ("PAIR own>=11 & partner>=11", "MTF 3+", "own any >= 11", "4DEC own COMBO>=12 & partner COMBO>=11"):
                SUCC.append((tf, r, v, lbl, keep))
        p("  (cells: MAE/hit share; '-' = predictor not available in that stratum)")
print("M2 done", flush=True)

# ------------------------------------------------------------------ M2 yearly + k sensitivity for the main strata
p("\n### M2 by year, variant perl2008/v1 (RP vs baselines, MAE ATR)")
for tf in M2_TFS:
    for lbl, cond in STRATA[:1] + [s for s in STRATA if s[0] in ("own any >= 11", "PAIR own>=11 & partner>=11", "MTF 3+")]:
        for y in (2024, 2025, 2026):
            rs = [x for x in rows_m2 if x["tf"] == tf and x["year"] == y and cond(x, x["var"][("perl2008", "v1")])]
            if not rs: continue
            res, keep = m2_eval(rs, "perl2008", "v1")
            p(f"  {tf:<5} {lbl:<28} {y} n={res['RP'][0]:>5}  RP {f(res['RP'][1])}  B1 {f(res['B1_extreme'][1])}"
              f"  B2 {f(res['B2_pivot'][1])}  B3 {f(res['B3_typical'][1])}  PC {f(res['PC'][1])}  K2 {f(res['K2_deeper'][1])}")
p("\n### M2 termination-scale sensitivity, variant perl2008/v1 (k = 1.0 and 2.5)")
for kk in (1.0, 2.5):
    for tf in M2_TFS:
        for lbl, cond in STRATA[:1] + [s for s in STRATA if s[0] in ("PAIR own>=11 & partner>=11", "MTF 3+")]:
            rs = [x for x in rows_m2 if x["tf"] == tf and cond(x, x["var"][("perl2008", "v1")])]
            res, keep = m2_eval(rs, "perl2008", "v1", kk)
            p(f"  k={kk} {tf:<5} {lbl:<28} n={res['RP'][0]:>5}  RP {f(res['RP'][1])}  B1 {f(res['B1_extreme'][1])}"
              f"  B2 {f(res['B2_pivot'][1])}  B3 {f(res['B3_typical'][1])}  PC {f(res['PC'][1])}  K2 {f(res['K2_deeper'][1])}")

# ------------------------------------------------------------------ remaining time: termination on the next bar
p("\n### M2 timing: share of decisions whose termination extreme falls within the next bar / next 3 bars (k=1.5, perl2008/v1)")
for tf in M2_TFS:
    for lbl, cond in STRATA[:1] + [s for s in STRATA if s[0] in ("own any >= 11", "PAIR own>=11 & partner>=11", "MTF 3+",
                                                                  "4DEC own COMBO>=12 & partner COMBO>=11")]:
        rs = [x for x in rows_m2 if x["tf"] == tf and cond(x, x["var"][("perl2008", "v1")]) and not x["m"][1.5][2]]
        if not rs: continue
        s1 = np.mean([x["m"][1.5][1] <= NOMINAL[tf] for x in rs]); s3 = np.mean([x["m"][1.5][1] <= 3 * NOMINAL[tf] for x in rs])
        p(f"  {tf:<5} {lbl:<40} n={len(rs):>5}  next bar {s1:.2f}  within 3 bars {s3:.2f}  median bars "
          f"{np.median([x['m'][1.5][1] / NOMINAL[tf] for x in rs]):.1f}")

# ------------------------------------------------------------------ frozen success criterion (PROTOCOL 4)
p("\n## Success criterion (PROTOCOL.md 4), evaluated mechanically")
for tf, r, v, lbl, keep in SUCC:
    if tf not in ("1dfx", "4h"): continue
    e = {q: [z[2][q] for z in keep if z[2][q] is not None and z[2]["RP"] is not None] for q in PREDS}
    if len(e["RP"]) < 30:
        p(f"  {tf} {r}/{v} {lbl}: n={len(e['RP'])} < 30, not evaluable"); continue
    best = None
    for cand in ("RP", "K2_deeper", "K3_mean"):
        vals = [z for z in keep if z[2][cand] is not None]
        if len(vals) < 30: continue
        okb = True
        for bq in ("B1_extreme", "B2_pivot", "B3_typical"):
            dd = [z[2][cand] - z[2][bq] for z in vals]; ww = [week(z[0]["t"]) for z in vals]
            m_ = float(np.mean(dd)); c_ = cluster_boot(dd, ww, np.mean)
            mb = float(np.mean([z[2][bq] for z in vals]))
            if not (m_ <= -0.10 * mb and c_[1] is not None and c_[1] < 0): okb = False
            yr_ok = all(np.mean([z[2][cand] - z[2][bq] for z in vals if z[0]["year"] == y] or [0]) < 0 for y in (2024, 2025, 2026))
            if not yr_ok: okb = False
        p(f"  {tf} {r}/{v} {lbl} predictor {cand}: n={len(vals)} -> {'MEETS' if okb else 'does not meet'} the criterion")
        if okb: best = cand
    SUCC_FLAG = best

# ------------------------------------------------------------------ write
open("validation_output.txt", "w").write("\n".join(OUT) + "\n")
with gzip.open("validation_rows.csv.gz", "wt", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["table", "tf", "group", "side", "stage", "time_utc", "atr", "travel_k1.5", "secs_k1.5", "censored_k1.5",
                "rei", "div", "others"])
    for x in rows_m1:
        tr, sec, cen = x["m"][1.5]
        w.writerow(["M1", x["tf"], x["counter"], x["side"], x["stage"], datetime.fromtimestamp(x["t"], UTC).isoformat(),
                    round(x["atr"], 2), tr, sec, cen, x["rei"], x["div"], x["others"]])
    for x in rows_m2:
        tr, sec, cen = x["m"][1.5]
        V = x["var"][("perl2008", "v1")]
        w.writerow(["M2", x["tf"], "|".join(f"{q}={round(x['pr'][q], 1) if x['pr'][q] is not None else ''}" for q in x["pr"]),
                    "buy" if x["down"] else "sell", f"seq{V['seq']}/cmb{V['cmb']}/p{V['p_any']}/mtf{V['mtf']}",
                    datetime.fromtimestamp(x["t"], UTC).isoformat(), round(x["atr"], 2), tr, sec, cen, x["rei"], V["div"], ""])
print("written", flush=True)
