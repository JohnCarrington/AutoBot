"""Trend termination methodology (METHOD.md v1): data, move identification, waves, projections (A), exhaustion
readings (B) and confirmation (C). Read-only research code; no trading logic. Sell (chart) prices."""
import csv, gzip, sys, math, bisect
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, "/home/autobot/research/pivot_continuation_20261204")
import os
MINCORR = float(os.environ.get("TM_MINCORR", "0.2"))   # v1 0.2 ADR; v2 (sensitivity) 0.5 ADR
import data  # noqa: E402  (Research 5 loader: validation store to 17 Nov, production snapshot to 3 Dec)

UK = ZoneInfo("Europe/London")
EXTRA = ["/opt/autobot/data/candles/GBPUSD/5m/2026-12-04.csv"]


class Market:
    """5-minute arrays plus per-candle day/week bookkeeping (ADR, AWR, day/week high-low so far)."""

    def __init__(self, until=None):
        rows = {}
        for f in data._files("5m") + EXTRA:
            op = gzip.open if f.endswith(".gz") else open
            with op(f, "rt") as fh:
                for r in csv.DictReader(fh):
                    if not r.get("sell_high"):
                        continue
                    t = data.P(r["start_utc"])
                    rows[t] = (float(r["sell_open"]), float(r["sell_high"]), float(r["sell_low"]), float(r["sell_close"]))
        ts = sorted(rows)
        if until is not None:
            ts = [t for t in ts if t + timedelta(minutes=5) <= until]
        self.T = ts
        self.O = [rows[t][0] for t in ts]; self.H = [rows[t][1] for t in ts]
        self.L = [rows[t][2] for t in ts]; self.C = [rows[t][3] for t in ts]
        self.N = len(ts)
        # days (UK, Sunday joins Monday) and weeks
        dk = []
        for t in ts:
            u = t.astimezone(UK).date()
            if u.weekday() == 6: u = u + timedelta(days=1)
            dk.append(u)
        self.dk = dk
        days = []
        for i, k in enumerate(dk):
            if not days or days[-1][0] != k: days.append([k, i, i + 1])
            else: days[-1][2] = i + 1
        self.days = days
        self.day_of = [0] * self.N
        for j, (_, a, b) in enumerate(days):
            for i in range(a, b): self.day_of[i] = j
        rng = [max(self.H[a:b]) - min(self.L[a:b]) for _, a, b in days]
        self.dH = [max(self.H[a:b]) for _, a, b in days]; self.dL = [min(self.L[a:b]) for _, a, b in days]
        self.dC = [self.C[b - 1] for _, a, b in days]
        full = [j for j, (_, a, b) in enumerate(days) if b - a >= 150]
        self.adr = [None] * len(days)
        for j in range(len(days)):
            prev = [m for m in full if m < j][-20:]
            if len(prev) == 20: self.adr[j] = sum(rng[m] for m in prev) / 20
        # weeks: ISO week of the day key
        wk = [k.isocalendar()[:2] for k, _, _ in days]
        weeks = []
        for j, w in enumerate(wk):
            if not weeks or weeks[-1][0] != w: weeks.append([w, j, j + 1])
            else: weeks[-1][2] = j + 1
        self.week_of_day = [0] * len(days)
        for q, (_, a, b) in enumerate(weeks):
            for j in range(a, b): self.week_of_day[j] = q
        wr = [max(self.dH[a:b]) - min(self.dL[a:b]) for _, a, b in weeks]
        self.awr = [None] * len(weeks)
        for q in range(10, len(weeks)):
            self.awr[q] = sum(wr[q - 10:q]) / 10
        self.weeks = weeks
        self._hourly()

    def ADR(self, i): return self.adr[self.day_of[i]]
    def AWR(self, i): return self.awr[self.week_of_day[self.day_of[i]]]

    def day_hl(self, i):
        a = self.days[self.day_of[i]][1]
        return max(self.H[a:i + 1]), min(self.L[a:i + 1])

    def week_hl(self, i):
        j = self.day_of[i]; q = self.week_of_day[j]; a = self.days[self.weeks[q][1]][1]
        return max(self.H[a:i + 1]), min(self.L[a:i + 1])

    # ---- hourly / 4-hourly bars and indicators -------------------------------------------------------------
    def _bars(self, minutes):
        out = {}
        for i, t in enumerate(self.T):
            ep = int(t.timestamp()) // (minutes * 60) * (minutes * 60)
            b = out.get(ep)
            if b is None: out[ep] = [ep, self.O[i], self.H[i], self.L[i], self.C[i], i, i]
            else:
                b[2] = max(b[2], self.H[i]); b[3] = min(b[3], self.L[i]); b[4] = self.C[i]; b[6] = i
        B = [out[k] for k in sorted(out)]
        return dict(ep=[b[0] for b in B], o=[b[1] for b in B], h=[b[2] for b in B], l=[b[3] for b in B],
                    c=[b[4] for b in B], i0=[b[5] for b in B], i1=[b[6] for b in B], m=minutes)

    def _hourly(self):
        self.h1 = self._bars(60); self.h4 = self._bars(240)
        for B in (self.h1, self.h4):
            c = B["c"]
            B["rsi"] = rsi(c, 14); B["ema50"] = ema(c, 50); B["ema20"] = ema(c, 20)
            e12, e26 = ema(c, 12), ema(c, 26); line = [a - b for a, b in zip(e12, e26)]; sig = ema(line, 9)
            B["hist"] = [a - b for a, b in zip(line, sig)]
            B["atr"] = atr(B["h"], B["l"], c, 14); B["bb"] = boll(c, 20, 2)
        self.dEMA20 = ema(self.dC, 20)

    def last_closed(self, B, i):
        """index of the last bar of B that had finished by the end of 5m candle i (None if none)."""
        end = int(self.T[i].timestamp()) + 300
        k = bisect.bisect_right(B["ep"], end - B["m"] * 60) - 1
        return k if k >= 0 else None

    def bar_at(self, B, i):
        """index of the bar of B containing 5m candle i."""
        return bisect.bisect_right(B["ep"], int(self.T[i].timestamp())) - 1


def rsi(cl, n=14):
    g = l = 0.0; out = [None] * len(cl)
    for i in range(1, len(cl)):
        ch = cl[i] - cl[i - 1]; up, dn = max(ch, 0), max(-ch, 0)
        if i <= n: g += up / n; l += dn / n
        else: g = (g * (n - 1) + up) / n; l = (l * (n - 1) + dn) / n
        if i >= n: out[i] = 100 if l == 0 else 100 - 100 / (1 + g / l)
    return out


def ema(cl, n):
    k = 2 / (n + 1); e = cl[0]; out = []
    for x in cl: e = x * k + e * (1 - k); out.append(e)
    return out


def atr(h, l, c, n=14):
    tr = [h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, len(c))]
    out = []; a = tr[0]
    for i, x in enumerate(tr):
        a = x if i == 0 else (a * (n - 1) + x) / n
        out.append(a)
    return out


def boll(cl, n=20, m=2):
    out = []
    for i in range(len(cl)):
        if i < n - 1: out.append(None); continue
        w = cl[i - n + 1:i + 1]; mu = sum(w) / n; sd = (sum((x - mu) ** 2 for x in w) / n) ** 0.5
        out.append((mu - m * sd, mu, mu + m * sd))
    return out


# ---- 1. move identification ----------------------------------------------------------------------------------
def zigzag(M, fac):
    """Swings of a zigzag with threshold fac x ADR of the candle's day. Each swing: (index, 'H'/'L', confirm_index)."""
    sw = []; d = 0; hi = lo = 0
    for i in range(M.N):
        a = M.ADR(i)
        if a is None: hi = lo = i; continue
        thr = fac * a
        if M.H[i] > M.H[hi]: hi = i
        if M.L[i] < M.L[lo]: lo = i
        if d >= 0 and M.H[hi] - M.L[i] >= thr and hi < i:
            sw.append((hi, "H", i)); d = -1; lo = i
        elif d <= 0 and M.H[i] - M.L[lo] >= thr and lo < i:
            sw.append((lo, "L", i)); d = 1; hi = i
    return sw


def active_move(M, sw, t):
    """The move at decision candle t: from the last swing confirmed at or before t. Returns (origin_i, dir) or None."""
    conf = [s for s in sw if s[2] <= t]
    if not conf: return None
    o, k, _ = conf[-1]
    return o, ("down" if k == "H" else "up")


def waves(M, o, t, d, adr):
    """METHOD 1: impulses and corrections from origin o to candle t. Returns dict with lists of legs
    (start_i, start_px, end_i, end_px, kind) and the state ('impulse'/'correction') of the leg in progress,
    plus decision points (candles where a new impulse was confirmed)."""
    s = -1 if d == "down" else 1
    ext = (lambda i: M.L[i]) if d == "down" else (lambda i: M.H[i])
    opp = (lambda i: M.H[i]) if d == "down" else (lambda i: M.L[i])
    legs = []; new_imp = []
    st_i, st_px = o, opp(o)            # current impulse start
    e = None; ch = None                # extreme index of current impulse; counter-extreme since e
    for i in range(o + 1, t + 1):
        if e is None or (ext(i) - ext(e)) * s > 0:
            if e is not None and ch is not None:
                leg = abs(st_px - ext(e)); back = abs(opp(ch) - ext(e))
                if back >= 0.236 * leg and back >= MINCORR * adr:
                    legs.append((st_i, st_px, e, ext(e), "impulse"))
                    legs.append((e, ext(e), ch, opp(ch), "correction"))
                    st_i, st_px = ch, opp(ch)
                    new_imp.append(i)
            e = i; ch = None
        else:
            if ch is None or (opp(i) - opp(ch)) * s < 0: ch = i
    state = "impulse"; cur = (st_i, st_px, e, ext(e) if e is not None else st_px, "impulse")
    if e is not None and ch is not None:
        leg = abs(st_px - ext(e)); back = abs(opp(ch) - ext(e))
        if back >= 0.236 * leg and back >= MINCORR * adr:
            state = "correction"
    imps = [l for l in legs if l[4] == "impulse"] + [cur]
    cors = [l for l in legs if l[4] == "correction"]
    return dict(legs=legs, cur=cur, state=state, impulses=imps, corrections=cors, wave=2 * len(cors) + 1,
                pending=(ch, opp(ch)) if state == "correction" else None, new_impulse_at=new_imp)


def elliott_checks(W, d):
    I = W["impulses"]; out = {}
    if len(I) >= 3:
        L = [abs(x[1] - x[3]) for x in I[-3:]]
        out["w3_not_shortest"] = not (L[1] < L[0] and L[1] < L[2])
        w1_end = I[-3][3]; w4_end = W["corrections"][-1][3]
        out["w4_overlaps_w1"] = (w4_end >= w1_end) if d == "down" else (w4_end <= w1_end)
    return out


# ---- 2. A. projections ---------------------------------------------------------------------------------------
def projections(W, d, tag=""):
    s = -1 if d == "down" else 1
    I, Cr = W["impulses"], W["corrections"]; k = W["wave"]; P = []
    if W["state"] != "impulse" or k < 3: return P
    start = I[-1][1]
    L = lambda leg: abs(leg[1] - leg[3])
    if k == 3:
        w1 = L(I[-2])
        for r in (1.618, 2.618): P.append(("wave" + tag, f"W3={r}xW1", start + s * r * w1))
    else:
        w1, w3 = I[-3], I[-2]
        for r in (0.618, 1.0): P.append(("wave" + tag, f"W5={r}xW1", start + s * r * L(w1)))
        P.append(("wave" + tag, "W5=0.618x(W1..W3)", start + s * 0.618 * abs(w1[1] - w3[3])))
    prev = L(I[-2])
    for r in (1.0, 1.272, 1.618): P.append(("prop" + tag, f"CD={r}xAB", start + s * r * prev))
    c = Cr[-1]; cl = abs(c[1] - c[3])
    for r in (1.272, 1.618): P.append(("corrext" + tag, f"{r}xcorr", c[3] + s * r * cl))
    return P


def range_projections(M, i, d):
    dh, dl = M.day_hl(i); wh, wl = M.week_hl(i); a = M.ADR(i); w = M.AWR(i); P = []
    if d == "down":
        P.append(("range", "day high - ADR", dh - a))
        if w: P.append(("range", "week high - AWR", wh - w))
    else:
        P.append(("range", "day low + ADR", dl + a))
        if w: P.append(("range", "week low + AWR", wl + w))
    return P


STRUCT = {"wave", "prop", "corrext"}


def zone(P, d, extreme, adr):
    s = -1 if d == "down" else 1
    cand = [p for p in P if (p[2] - extreme) * s > 0 and abs(p[2] - extreme) <= 1.5 * adr]
    if not cand: return None
    best = None
    for c in cand:
        lo, hi = c[2] - 0.1 * adr, c[2] + 0.1 * adr
        mem = [p for p in cand if lo <= p[2] <= hi]
        fam = {p[0].replace("_htf", "") if p[0].startswith("range") else p[0] for p in mem}
        key = (len(fam), -abs(c[2] - extreme))
        if best is None or key > best[0]: best = (key, mem, fam)
    (nf, _), mem, fam = best
    price = sum(p[2] for p in mem) / len(mem)
    sources = {"range" if f == "range" else ("htf" if f.endswith("_htf") else "structure") for f in fam}
    return dict(price=price, lo=price - 0.1 * adr, hi=price + 0.1 * adr, members=mem, families=sorted(fam),
                n_families=nf, sources=sorted(sources), confluence=nf >= 2, independent=len(sources) >= 2)


# ---- 3. B. exhaustion readings -------------------------------------------------------------------------------
def td_state(B, k, n=400):
    """Current TD Sequential and Combo state at bar k (inclusive) on bars B, standard rules (td_core semantics).
    Returns the latest buy/sell setup count in progress, last completed setup bar and active countdown counts."""
    a = max(5, k - n)
    C, H, L = B["c"], B["h"], B["l"]
    cnt = {"buy": 0, "sell": 0}; setup_bars = {"buy": [], "sell": []}
    seq = {"buy": None, "sell": None}; combo = {"buy": None, "sell": None}
    last9 = {"buy": None, "sell": None}
    th = lambda j: max(H[j], C[j - 1]); tl = lambda j: min(L[j], C[j - 1])
    for i in range(a, k + 1):
        for side in ("buy", "sell"):
            sg = -1 if side == "buy" else 1
            if (C[i] - C[i - 4]) * sg > 0:
                if cnt[side] > 0: cnt[side] += 1
                elif (C[i - 1] - C[i - 5]) * sg < 0: cnt[side] = 1
            else: cnt[side] = 0
        for side in ("buy", "sell"):
            if cnt[side] != 9: continue
            opp = "sell" if side == "buy" else "buy"
            s0 = i - 8; hi = max(th(j) for j in range(s0, i + 1)); lo = min(tl(j) for j in range(s0, i + 1))
            last9[side] = i; seq[opp] = None; combo[opp] = None
            tdst = hi if side == "buy" else lo; size = hi - lo
            cur = seq[side]
            if cur is None or cur["size"] <= size <= 1.618 * cur["size"]:
                seq[side] = dict(count=0, c8=None, tdst=tdst, size=size)
            # Combo: countdown from setup bar 1, replayed over bars s0..i, then continues
            cb = dict(count=0, lastc=None, tdst=tdst)
            for j in range(s0, i + 1): _combo_step(cb, side, C, L, H, j)
            combo[side] = cb
        for side in ("buy", "sell"):
            cur = seq[side]
            if cur is not None:
                if (side == "buy" and C[i] > cur["tdst"]) or (side == "sell" and C[i] < cur["tdst"]): seq[side] = None
                elif cur["count"] < 13:
                    ok = C[i] <= L[i - 2] if side == "buy" else C[i] >= H[i - 2]
                    if ok:
                        if cur["count"] < 12:
                            cur["count"] += 1
                            if cur["count"] == 8: cur["c8"] = C[i]
                        elif (L[i] <= cur["c8"]) if side == "buy" else (H[i] >= cur["c8"]):
                            cur["count"] = 13; cur["done"] = i
            cb = combo[side]
            if cb is not None and cb["count"] < 13 and last9[side] is not None and i > last9[side]:
                _combo_step(cb, side, C, L, H, i)
                if cb["count"] == 13: cb["done"] = i
    return dict(setup=cnt, last9=last9, seq={s: (v["count"] if v else None) for s, v in seq.items()},
                seq_done={s: (v.get("done") if v else None) for s, v in seq.items()},
                combo={s: (v["count"] if v else None) for s, v in combo.items()})


def _combo_step(cb, side, C, L, H, j):
    if cb["count"] >= 13: return
    if side == "buy":
        ok = C[j] <= L[j - 2] and L[j] < L[j - 1] and C[j] < C[j - 1] and (cb["lastc"] is None or C[j] < cb["lastc"])
    else:
        ok = C[j] >= H[j - 2] and H[j] > H[j - 1] and C[j] > C[j - 1] and (cb["lastc"] is None or C[j] > cb["lastc"])
    if ok: cb["count"] += 1; cb["lastc"] = C[j]


def exhaustion(M, W, d, t, o):
    s = -1 if d == "down" else 1; side = "buy" if d == "down" else "sell"
    a = M.ADR(t); w = M.AWR(t); dh, dl = M.day_hl(t); wh, wl = M.week_hl(t)
    I = W["impulses"]; ext_i = W["cur"][2] if W["cur"][2] is not None else t
    out = dict(wave=W["wave"], state=W["state"], n_impulses=len(I))
    out["day_range_adr"] = (dh - dl) / a; out["week_range_awr"] = (wh - wl) / w if w else None
    out["move_adr"] = abs((M.H[o] if d == "down" else M.L[o]) - (M.L[ext_i] if d == "down" else M.H[ext_i])) / a
    sp = []
    for leg in I:
        if leg[2] is None: continue
        hrs = max((M.T[leg[2]] - M.T[leg[0]]).total_seconds() / 3600, 1 / 12)
        sp.append((abs(leg[1] - leg[3]), hrs, abs(leg[1] - leg[3]) / hrs))
    out["impulses_size_hours_speed"] = [(round(x, 1), round(h, 1), round(v, 1)) for x, h, v in sp]
    if len(sp) >= 2:
        out["last_slower"] = sp[-1][2] < sp[-2][2]; out["last_smaller"] = sp[-1][0] < sp[-2][0]
    k = M.last_closed(M.h1, t); B = M.h1
    if len(I) >= 2 and I[-2][2] is not None:
        kx = min(M.bar_at(B, ext_i), k); kp = M.bar_at(B, I[-2][2])
        out["rsi_now_prev"] = (round(B["rsi"][kx], 1), round(B["rsi"][kp], 1))
        out["rsi_divergence"] = (B["rsi"][kx] - B["rsi"][kp]) * (-s) > 0
        out["macd_hist_now_prev"] = (round(B["hist"][kx], 2), round(B["hist"][kp], 2))
        out["macd_divergence"] = (B["hist"][kx] - B["hist"][kp]) * (-s) > 0
        out["atr_now_prev"] = (round(B["atr"][kx], 1), round(B["atr"][kp], 1))
        out["atr_contracting"] = B["atr"][kx] < B["atr"][kp]
    out["rsi1h"] = round(B["rsi"][k], 1)
    out["disp_ema50_1h_atr"] = round((B["c"][k] - B["ema50"][k]) / B["atr"][k], 2)
    j = M.day_of[t] - 1
    out["disp_ema20_d_adr"] = round((M.dC[j] - M.dEMA20[j]) / a, 2)
    st = M.T[I[-1][0]]; k0 = M.bar_at(B, I[-1][0])
    outside = [kk for kk in range(k0, k + 1) if B["bb"][kk] and ((B["c"][kk] < B["bb"][kk][0]) if d == "down" else (B["c"][kk] > B["bb"][kk][2]))]
    out["bb_closes_outside_this_impulse"] = len(outside)
    out["bb_last_close_back_inside"] = bool(outside) and outside[-1] != k
    for name, BB in (("1h", M.h1), ("4h", M.h4)):
        kk = M.last_closed(BB, t); ts = td_state(BB, kk)
        out[f"td_{name}"] = dict(setup=ts["setup"][side], seq_countdown=ts["seq"][side], combo_countdown=ts["combo"][side],
                                 last9_bars_ago=(kk - ts["last9"][side]) if ts["last9"][side] is not None else None)
    return out


# ---- 4. C. confirmation --------------------------------------------------------------------------------------
def confirmation(M, Z, d, t, until, sw_minor):
    """After t: first touch of the zone, then first rejection / structure / momentum event, and invalidation."""
    s = -1 if d == "down" else 1; a = M.ADR(t)
    near, far = (Z["hi"], Z["lo"]) if d == "down" else (Z["lo"], Z["hi"])
    touch = next((i for i in range(t + 1, until) if ((M.L[i] <= near) if d == "down" else (M.H[i] >= near))), None)
    out = dict(touch=touch)
    if touch is None: return out
    # 15-minute closes
    rej = inv = None
    for i in range(touch, until):
        if (int(M.T[i].timestamp()) + 300) % 900: continue
        c = M.C[i]
        if inv is None and ((c < far - 0.1 * a) if d == "down" else (c > far + 0.1 * a)): inv = i
        if rej is None and ((c > near) if d == "down" else (c < near)) and i > touch: rej = i
        if rej is not None and inv is not None: break
    out["rejection"] = rej; out["invalidation"] = inv
    # structure: break of the last minor (0.25 ADR) swing against the move, known at the time
    struct = None
    for i in range(touch, until):
        prior = [x for x in sw_minor if x[2] <= i and x[1] == ("H" if d == "down" else "L")]
        if not prior: continue
        lvl = M.H[prior[-1][0]] if d == "down" else M.L[prior[-1][0]]
        if (M.H[i] > lvl) if d == "down" else (M.L[i] < lvl): struct = i; break
    out["structure"] = struct
    B = M.h1; mom = None; k0 = M.bar_at(B, touch)
    for kk in range(k0, len(B["c"])):
        if B["i1"][kk] >= until: break
        r, rp = B["rsi"][kk], B["rsi"][kk - 1]
        h0, h1 = B["hist"][kk - 1], B["hist"][kk]
        if d == "down" and ((rp < 30 <= r) or (h0 < 0 and h1 > h0)): mom = B["i1"][kk]; break
        if d == "up" and ((rp > 70 >= r) or (h0 > 0 and h1 < h0)): mom = B["i1"][kk]; break
    out["momentum"] = mom
    return out
