"""One timeframe's S1 analysis and the reversal-model (R row) features, exactly as the recorder computes them
(research/termination_model_20261206/dataset.py main(), common(), context(); recorder commit b458cfd).

Frame(c5, tf, end) prepares what dataset.main prepares for timeframe tf from the 5-minute candles c5 (dicts t, o,
h, l, c, sell price) up to `end`:
  B   the tf bars known at or before end;   atr, rsi, rei, td state (light) on B;   the zigzag st/swings;
  the higher timeframe (1h -> 4h, 4h -> 1dfx): its bars known at or before end, zigzag and td state;
  the FX days (1dfx, all built bars, as the recorder) for the context gate and day_frac;
  the data gaps (more than 12 h, not a weekend) for the row gate.
Only the features of the R models are computed (1h: GEO FIB SES MOM TD; 4h: GEO FIB TD; plus dirup), but every
gate the recorder applies to a row is applied: the ATR warm-up, CLEAN + 100 bars, no gap in the last 20 bars,
three swings known (leg_stats), and 21 complete FX days (context).
"""
import math
from bisect import bisect_left, bisect_right
from datetime import timedelta

from planner.projection import bars as bars_mod
from planner.projection import swings as sw
from planner.projection import td

GAP = timedelta(hours=12)
CLEAN = 20
HTF = {"1h": "4h", "4h": "1dfx"}
RETR = (0.382, 0.5, 0.618, 0.786, 1.0)


def data_gaps(c5):
    """dataset.load: the end of the candle before each gap longer than 12 h that is not a weekend closure."""
    gaps = []
    for a, b in zip(c5, c5[1:]):
        d = b["t"] - a["t"]
        if d > GAP and not (a["t"].weekday() == 4 and d < timedelta(days=2, hours=6)):
            gaps.append(a["t"].timestamp() + 300)
    return gaps


class Frame:
    def __init__(self, c5, tf, end, *, built=None, original=False):
        """built: optional {tf: bars} already built from the same c5 (all bars, unfiltered), to share work.
        original: the recorder's uncorrected zigzag (tests and equivalence checks only; see swings.zigzag)."""
        built = built if built is not None else {}

        def get(t):
            if t not in built:
                built[t] = bars_mod.build(c5, t)
            return built[t]

        self.tf = tf
        self.end = end
        self.B = B = [b for b in get(tf) if b["known"] <= end]
        self.atr = sw.atr14(B)
        self.C = [b["c"] for b in B]
        self.rsi = sw.rsi14(self.C)
        self.rei = sw.rei(B)
        self.known = [b["known"].timestamp() for b in B]
        self.S, self.E = td.sequential(B, dict(light=True))
        self.st, self.swings = sw.zigzag(B, self.atr, original=original)
        self.hB = hB = [b for b in get(HTF[tf]) if b["known"] <= end]
        self.hknown = [b["known"].timestamp() for b in hB]
        self.hst, _ = sw.zigzag(hB, sw.atr14(hB), original=original)
        self.hS, _ = td.sequential(hB, dict(light=True))
        self.D = D = get("1dfx")
        self.Dk = [b["known"].timestamp() for b in D]
        self.Dt = [b["t"].timestamp() for b in D]
        self.gaps = data_gaps(c5)

    # ---- gates -----------------------------------------------------------------------------------------------
    def gapk(self, t0, t1):
        k = bisect_left(self.gaps, t0)
        return k < len(self.gaps) and self.gaps[k] <= t1

    def row_allowed(self, i):
        """The recorder's row gate at bar i (before common/context)."""
        return (self.st[i] is not None and i >= CLEAN + 100
                and not self.gapk(self.B[i - CLEAN]["t"].timestamp(), self.known[i]))

    # ---- dataset.context, the parts the R models use (and its gate) ----------------------------------------
    def context(self, i):
        t = self.known[i]
        di = bisect_right(self.Dt, t - 1) - 1
        pd_ = di - 1
        while pd_ >= 0 and self.Dk[pd_] > t:
            pd_ -= 1
        if pd_ < 20:
            return None
        k = self.B[i]["known"].astimezone(bars_mod.UK)
        return dict(hour_uk=k.hour + k.minute / 60, dow=k.weekday(), day_frac=(t - self.Dt[di]) / 86400)

    # ---- dataset.common, the parts the R models use ------------------------------------------------------------
    def common(self, i, d, E, iE, nsw):
        a_ = self.atr[i]
        sg = -1 if d == "down" else 1
        ls = sw.leg_stats(self.swings, nsw, d)
        if ls is None:
            return None
        O, A, Bp, legn = ls
        C, rsi = self.C, self.rsi
        f = {}
        f["move_atr"] = sg * (E - O[1]) / a_
        f["move_bars"] = i - O[2]
        f["pull_atr"] = -sg * (C[i] - E) / a_
        f["leg_n"] = legn
        prev = abs(Bp[1] - A[1])
        cm = abs(O[1] - Bp[1])
        f["leg_ratio"] = f["move_atr"] * a_ / prev if prev else math.nan
        f["counter_retr"] = cm / prev if prev else math.nan
        f["beyond_prev"] = float(sg * (E - Bp[1]) > 0)
        fl = sw.fib_levels(O, A, Bp, d)
        if fl:
            ahead = [sg * (v - E) / a_ for v in fl.values() if sg * (v - E) > 0]
            f["fib_next"] = min(ahead) if ahead else math.nan
        else:
            f["fib_next"] = math.nan
        f["speed6"] = sg * (C[i] - C[max(0, i - 6)]) / a_
        f["rsi"] = rsi[i] if d == "up" else 100 - rsi[i]
        if f["beyond_prev"]:
            rb = rsi[Bp[2]] if d == "up" else 100 - rsi[Bp[2]]
            f["rsi_div"] = float(f["rsi"] < rb)
        else:
            f["rsi_div"] = -1.0
        r_ = self.rei[i]
        f["rei"] = (r_ if d == "up" else -r_) if r_ is not None else math.nan
        side = "buy" if d == "down" else "sell"
        S = self.S
        f["td_setup"] = S[i]["setup"][side] or 0
        f["td_seq"] = S[i]["cd"][side] or 0
        f["td_combo"] = S[i]["combo"][side] or 0
        hi = bisect_right(self.hknown, self.known[i]) - 1
        if hi >= 0 and self.hst[hi]:
            f["htf_align"] = float(self.hst[hi]["d"] == d)
            f["htf_setup"] = self.hS[hi]["setup"][side] or 0
            f["htf_seq"] = self.hS[hi]["cd"][side] or 0
            f["htf_combo"] = self.hS[hi]["combo"][side] or 0
        return f, fl, (O, A, Bp, legn)

    # ---- the R row at a reversal bar -----------------------------------------------------------------------------
    def reversal_row(self, i):
        """The recorder's R row at bar i (a bar that confirmed a swing), or None if the recorder makes none."""
        s = self.st[i] if 0 <= i < len(self.st) else None
        if s is None or not s["rev"] or not self.row_allowed(i):
            return None
        od, E0, iE0 = s["term"]
        d = s["d"]
        En = s["E"]
        cm = self.common(i, d, En, s["iE"], s["nsw"])
        cx = self.context(i)
        if not (cm and cx):
            return None
        f, fl, legs = cm
        f.update(cx)
        a_ = self.atr[i]
        sg = -1 if d == "down" else 1
        old = abs(E0 - self.swings[s["nsw"] - 2][1])
        f["old_atr"] = old / a_
        f["sofar_atr"] = sg * (En - E0) / a_
        f["dirup"] = 1.0 if d == "up" else 0.0
        return dict(i=i, dir=d, E0=E0, iE0=iE0, En=En, atr=a_, close=self.C[i], old_move=old, feats=f,
                    retracements={"T%.3f" % r: E0 + sg * r * old for r in RETR})
