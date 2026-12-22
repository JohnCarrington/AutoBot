"""Early reversal when the chance of a genuine reversal is high enough (PREREGISTRATION.md, last correction)."""
import json, sys
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
import sar
from sar import P, D, N
L = sar.lib(); CAP = 200000

def events(m, x):
    """Every first x-pip pullback: tick, outcome (1 reached 30, 0 new extreme, -1 open), inputs known at that tick."""
    S = [m.swings(300, 1), m.swings(300, 2), m.swings(900, 2)]; br = []
    for et, es, ep in S:
        oi, rs, lg, mn, bk = np.empty(CAP, np.int64), np.empty(CAP, np.int32), np.empty(CAP), np.empty(CAP), np.empty(CAP, np.int32)
        k = L.pullbacks(D(x), D(30), N(len(m.t)), P(m.t), P(m.mid), N(len(et)), P(et), P(es), P(ep), N(CAP), P(oi), P(rs), P(lg), P(mn), P(bk)); br.append(bk[:k].copy())
    i, rs, lg, mn = oi[:k].copy(), rs[:k].copy(), lg[:k].copy(), mn[:k].copy()
    z, zd, zr = sar.signals(L, m, sar.SPECS["DC 30"]); q = np.searchsorted(z, i, side="right") - 1; ok = q >= 1; d = np.where(ok, zd[q], 0)
    e, h, l, c = m.bars(60); b = np.searchsorted(e, m.t[i], side="right") - 1                     # last finished minute
    F = []
    for n in range(len(i)):
        t = m.t[i[n]]; p = m.mid[i[n]]; dd = d[n] or 1; r = []
        for w in (60, 240, 1440):
            a = np.searchsorted(e, t - w * 60); s = slice(a, b[n] + 1); hi, lo = (h[s].max(), l[s].min()) if b[n] >= a else (p, p); r += [hi - lo]
        pos = (p - lo) / (hi - lo) if hi > lo else .5
        tex = t - mn[n] * 60; j = np.searchsorted(e, tex) ; ex = p + dd * x
        run = [dd * (ex - c[max(np.searchsorted(e, tex - w * 60) - 1, 0)]) for w in (15, 60)]
        hr = (t % 86400) / 3600; prev = abs(zr[q[n]] - zr[q[n] - 1]) if ok[n] else 0; age = (t - m.t[z[q[n]]]) / 3600 if ok[n] else 0
        F.append([lg[n], age, mn[n], np.sin(hr * np.pi / 12), np.cos(hr * np.pi / 12), *r, pos if dd > 0 else 1 - pos, *run, prev, br[0][n], br[1][n], br[2][n]])
    return i, rs, d, np.array(F), ok

def early(m, ev, prob, c):
    """DC 30, reversed early at an event with chance >= c; back again on a new extreme."""
    i, rs, d, _, ok = ev; z, zd, _ = sar.signals(L, m, sar.SPECS["DC 30"]); out = [(int(a), int(b)) for a, b in zip(z, zd)]
    ends = np.r_[z, len(m.t)]
    for n in np.flatnonzero(ok & (prob >= c)):
        a = int(i[n]); e = int(ends[np.searchsorted(z, a, side="right")]); x = m.mid[a:e]
        k0 = int(z[np.searchsorted(z, a, side="right") - 1]); ext = d[n] * (d[n] * m.mid[k0:a + 1]).max()
        out.append((a, -int(d[n]))); back = np.flatnonzero(d[n] * (x - ext) > 0)
        if len(back): out.append((a + int(back[0]), int(d[n])))
    out.sort(); cur = 0; keep = []
    for a, b in out:
        if b != cur: keep.append((a, b)); cur = b
    return np.array([k[0] for k in keep], np.int64), np.array([k[1] for k in keep], np.int32), None

MODELS = {"logistic": lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)), "trees": lambda: HistGradientBoostingClassifier(random_state=0)}
if __name__ == "__main__":
    A, B = sar.Market(*sar.archive_year(2024)), sar.Market(*sar.archive_year(2025)); H = ("00:00", "20:30")
    da = [d for d in sar.trading_days(A, "2024-07-01", *H)]; db = sar.trading_days(B, "2025-01-08", *H); cut = sar.dt.datetime(2024, 7, 1, tzinfo=sar.UTC).timestamp()
    def score(m, s, days):
        tr = sar.trades(m, s, days); pn = sar.pips(m, tr); return pn.sum() / len(days), len(tr) / len(days), tr, pn
    print("DC 30 alone: Jul-Dec 2024 %+.2f/day, 2025 %+.2f/day" % (score(A, early(A, events(A, 10), np.zeros(CAP)[:len(events(A, 10)[0])], 1), da)[0], score(B, sar.signals(L, B, sar.SPECS["DC 30"]), db)[0]))
    best = None
    for x in (10, 15):
        ea, eb = events(A, x), events(B, x); T = A.t[ea[0]]; tr_, va = ea[4] & (ea[1] >= 0) & (T < cut - 86400), ea[4] & (ea[1] >= 0) & (T >= cut); te = eb[4] & (eb[1] >= 0)
        for n, f in MODELS.items():
            g = f().fit(ea[3][tr_], ea[1][tr_]); pa, pb = g.predict_proba(ea[3])[:, 1], g.predict_proba(eb[3])[:, 1]
            print(f"x {x} {n}: trained on {tr_.sum()}; AUC (0.50 = no information) Jul-Dec 2024 {roc_auc_score(ea[1][va], pa[va]):.3f}, 2025 {roc_auc_score(eb[1][te], pb[te]):.3f} ({te.sum()} cases)")
            top = pb >= np.quantile(pb[te], .8); print(f"    2025: genuine in all cases {eb[1][te].mean():.1%}, in the fifth the model likes most {eb[1][te & top].mean():.1%}")
            for c in np.arange(.35, .71, .05):
                v, k, *_ = score(A, early(A, ea, pa, c), da); w = score(B, early(B, eb, pb, c), db)
                print(f"    c {c:.2f}: Jul-Dec 2024 {v:+6.2f}/day ({k:.1f} trades) | 2025 {w[0]:+6.2f}/day ({w[1]:.1f} trades)")
                if best is None or v > best[0]: best = (v, x, n, round(float(c), 2), w[0], w[1], sar.drawdown(B, w[2], w[3]))
    print("CHOSEN on Jul-Dec 2024: x %d %s c %.2f, %+.2f/day -> 2025 %+.2f/day, %.1f trades/day, max drawdown %.0f" % (best[1], best[2], best[3], best[0], best[4], best[5], best[6]))
