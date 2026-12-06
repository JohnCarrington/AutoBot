"""Termination model (owner's brief, 6 December 2026): conditional termination-price model and its analytical
evaluation (PROTOCOL.md). Accuracy only: no trading rules, no profitability.

  python model.py dev  <tf>   fit 2024-03..2025-06, evaluate 2025-07..2025-12 (development; grid allowed)
  python model.py test <tf>   fit 2024-03..2025-12, evaluate 2026-01..2026-12-03 (frozen config, one run)
  python model.py final <tf>  fit 2024-03..2026-12-03 and save the models for prospective observation
"""
import sys, os, json, gzip, csv, pickle
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor, HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

HERE = os.path.dirname(os.path.abspath(__file__))
Q = [0.1, 0.25, 0.5, 0.75, 0.9]
EXH = 0.5                     # "exhausted": less than 0.5 ATR of further travel remains
HIT = 0.25
GROUPS = {
    "GEO": ["move_atr", "move_bars", "pull_atr", "leg_n", "counter_retr", "beyond_prev", "old_atr", "sofar_atr"],
    "FIB": ["leg_ratio", "fib_next"],
    "LVL": ["lvl_S1", "lvl_S2", "lvl_S3", "lvl_R1", "lvl_R2", "lvl_R3", "lvl_PDL", "lvl_PDH", "lvl_PWL", "lvl_PWH",
            "lvl_RP", "lvl_R50"],
    "SES": ["hour_uk", "dow", "day_frac"],
    "VOL": ["atr_ratio", "adr_atr", "day_used", "ext_is_day_ext", "from_day_open_adr"],
    "MOM": ["speed6", "rsi", "rsi_div", "rei"],
    "TD": ["td_setup", "td_seq", "td_combo", "htf_setup", "htf_seq", "htf_combo"],
    "HTF": ["htf_align", "ema20_align"],
}
CFG = json.load(open(os.path.join(HERE, "frozen_config.json"))) if os.path.exists(os.path.join(HERE, "frozen_config.json")) else None
PERIODS = {"dev": (("2024-03-01", "2025-07-01"), ("2025-07-01", "2026-01-01")),
           "test": (("2024-03-01", "2026-01-01"), ("2026-01-01", "2026-12-04")),
           "final": (("2024-03-01", "2026-12-04"), None)}
OUT = []


def p(*a):
    s = " ".join(str(x) for x in a); OUT.append(s); print(s, flush=True)


def load(tf, kind):
    rows = list(csv.DictReader(gzip.open(os.path.join(HERE, f"rows_{tf}_{kind}.csv.gz"), "rt")))
    return rows


def matrix(rows, feats):
    M = np.full((len(rows), len(feats)), np.nan)
    for i, r in enumerate(rows):
        for j, f in enumerate(feats):
            v = r.get(f, "")
            if v not in ("", None): M[i, j] = float(v)
    return M


def lw(rows):
    """sell-side flag as a feature: direction"""
    return np.array([1.0 if r["dir"] == "up" else 0.0 for r in rows])


def fit_q(Xtr, ytr, prm):
    ms = []
    for q in Q:
        m = HistGradientBoostingRegressor(loss="quantile", quantile=q, max_iter=prm["iter"], learning_rate=0.05,
                                          max_leaf_nodes=15, min_samples_leaf=prm["leaf"], l2_regularization=1.0,
                                          random_state=7)
        ms.append(m.fit(Xtr, ytr))
    return ms


def pred_q(ms, X):
    P = np.column_stack([m.predict(X) for m in ms]); P.sort(axis=1); return np.maximum(P, 0)


def pinball(P, y):
    return np.mean([np.mean(np.maximum(q * (y - P[:, k]), (q - 1) * (y - P[:, k]))) for k, q in enumerate(Q)])


def weeks(rows):
    import datetime as dt
    return np.array([(lambda c: c[0] * 100 + c[1])(dt.datetime.fromisoformat(r["t"]).isocalendar()) for r in rows])


def boot_diff(a, b, wk, n=1000, seed=20261206):
    """week-clustered bootstrap of mean(a - b); returns (mean, lo, hi)"""
    rng = np.random.default_rng(seed); u = np.unique(wk); idx = {w: np.nonzero(wk == w)[0] for w in u}
    d = a - b; out = []
    for _ in range(n):
        s = np.concatenate([idx[w] for w in rng.choice(u, len(u))]); out.append(d[s].mean())
    return d.mean(), np.percentile(out, 2.5), np.percentile(out, 97.5)


def snap(rows, P, kind):
    """point = the structural candidate inside [q25, q75] nearest to q50 (else q50); in ATR beyond the reference"""
    out = []
    for r, pr in zip(rows, P):
        sg = 1 if r["dir"] == "up" else -1; a = float(r["atr"])
        ref = float(r["E"]) if kind == "X" else float(r["E0"])
        best = pr[2]; bd = None
        for v in json.loads(r["cands"]).values():
            x = sg * (v - ref) / a
            if pr[1] <= x <= pr[3] and (bd is None or abs(x - pr[2]) < bd): best, bd = x, abs(x - pr[2])
        out.append(best)
    return np.array(out)


def evaluate(name, P, y, atr, wk, base_abs=None):
    e = np.abs(P[:, 2] - y)
    r = dict(name=name, mae=e.mean(), med=np.median(e), med_pips=np.median(e * atr), hit=np.mean(e <= HIT),
             pin=pinball(P, y), c80=np.mean((y >= P[:, 0]) & (y <= P[:, 4])), c50=np.mean((y >= P[:, 1]) & (y <= P[:, 3])))
    p(f"  {name:<28} medAE {r['med']:.3f} ATR ({r['med_pips']:.1f} pips)  meanAE {r['mae']:.3f}  within0.25 {r['hit']:.1%}"
      f"  pinball {r['pin']:.4f}  cover80 {r['c80']:.1%}  cover50 {r['c50']:.1%}")
    return r, e


def run(mode, tf, kind):
    rows = [r for r in load(tf, kind) if r["y"] != ""]
    allr = load(tf, kind)
    p(f"\n=== {tf} {kind} rows: {len(allr)} total, {len(allr) - len(rows)} censored (excluded) ===")
    feats = [f for g in GROUPS.values() for f in g if f in rows[0]] + ["dirup"]
    for r in rows: r["dirup"] = 1.0 if r["dir"] == "up" else 0.0
    (a0, a1), ev = PERIODS[mode]
    tr = [r for r in rows if a0 <= r["t"][:10] < a1]
    te = [r for r in rows if ev and ev[0] <= r["t"][:10] < ev[1]]
    prm = CFG[f"{tf}_{kind}"] if CFG and mode != "dev" else dict(iter=300, leaf=100)
    use = list(feats)
    if CFG and mode != "dev":
        drop = set(f for g in CFG[f"{tf}_{kind}"].get("drop", []) for f in GROUPS[g])
        use = [f for f in feats if f not in drop]
    ytr = np.array([float(r["y"]) for r in tr])
    Xtr = matrix(tr, use)
    if mode == "final":
        ms = fit_q(Xtr, ytr, prm)
        clf = HistGradientBoostingClassifier(max_iter=prm["iter"], learning_rate=0.05, max_leaf_nodes=15,
                                             min_samples_leaf=prm["leaf"], l2_regularization=1.0, random_state=7).fit(Xtr, ytr < EXH)
        pickle.dump(dict(feats=use, q=ms, clf=clf, Q=Q, tf=tf, kind=kind, n=len(tr)),
                    open(os.path.join(HERE, f"model_{tf}_{kind}.pkl"), "wb"))
        p(f"saved model_{tf}_{kind}.pkl on {len(tr)} rows, features {len(use)}"); return
    yte = np.array([float(r["y"]) for r in te]); Xte = matrix(te, use)
    atr = np.array([float(r["atr"]) for r in te]); wk = weeks(te)
    p(f"train {a0}..{a1}: {len(tr)}   evaluate {ev[0]}..{ev[1]}: {len(te)}   params {prm}   features {len(use)}")
    p(f"outcome y (ATR): train median {np.median(ytr):.3f}, share < {EXH}: {np.mean(ytr < EXH):.1%};"
      f"  eval median {np.median(yte):.3f}, share < {EXH}: {np.mean(yte < EXH):.1%}")
    res = {}
    # baselines
    p("-- point and distribution accuracy (eval period)")
    if kind == "X":
        P0 = np.zeros((len(te), 5)); res["B1"] = evaluate("B1 ends at current extreme", P0, yte, atr, wk)
    else:
        so = np.array([float(r["sofar_atr"]) for r in te]); oa = np.array([float(r["old_atr"]) for r in te])
        res["B1"] = evaluate("B1 ends where it is now", np.column_stack([so] * 5), yte, atr, wk)
        for fr in (0.382, 0.5, 0.618):
            fx = np.maximum(fr * oa, so)
            res[f"FIB{fr}"] = evaluate(f"fixed retracement {fr}", np.column_stack([fx] * 5), yte, atr, wk)
    uq = np.quantile(ytr, Q); res["M0"] = evaluate("M0 unconditional quantiles", np.tile(uq, (len(te), 1)), yte, atr, wk)
    ms = fit_q(Xtr, ytr, prm); Pf = pred_q(ms, Xte); res["FULL"] = evaluate("FULL combined model", Pf, yte, atr, wk)
    Ps = Pf.copy(); Ps[:, 2] = snap(te, Pf, kind); res["SNAP"] = evaluate("FULL + structural snap", Ps, yte, atr, wk)
    for k_ in ("B1", "M0"):
        m, lo, hi = boot_diff(res["FULL"][1], res[k_][1], wk)
        p(f"  FULL - {k_}: mean abs error difference {m:+.3f} ATR (95% CI {lo:+.3f} .. {hi:+.3f}; week-clustered)")
    # ablations
    p("-- contribution of each analytical family (pinball loss, lower is better; FULL = %.4f)" % res["FULL"][0]["pin"])
    gp = {}
    for g, fs in GROUPS.items():
        u2 = [f for f in use if f not in fs]
        if len(u2) == len(use): continue
        P2 = pred_q(fit_q(matrix(tr, u2), ytr, prm), matrix(te, u2))
        gp[g] = pinball(P2, yte)
        e2 = np.abs(P2[:, 2] - yte)
        p(f"  without {g:<4} pinball {gp[g]:.4f} ({gp[g] - res['FULL'][0]['pin']:+.4f})  medAE {np.median(e2):.3f}  within0.25 {np.mean(e2 <= HIT):.1%}")
    base = [f for f in use if f in GROUPS["SES"] + GROUPS["VOL"] + ["dirup"]]
    Pb = pred_q(fit_q(matrix(tr, base), ytr, prm), matrix(te, base)); pb = pinball(Pb, yte)
    p(f"  base (SES+VOL) alone           pinball {pb:.4f}  medAE {np.median(np.abs(Pb[:, 2] - yte)):.3f}")
    for g, fs in GROUPS.items():
        if g in ("SES", "VOL"): continue
        u2 = base + [f for f in use if f in fs]
        if len(u2) == len(base): continue
        P2 = pred_q(fit_q(matrix(tr, u2), ytr, prm), matrix(te, u2))
        p(f"  base + {g:<4}                  pinball {pinball(P2, yte):.4f} ({pinball(P2, yte) - pb:+.4f})")
    # exhaustion probability
    p(f"-- exhaustion probability P(remaining < {EXH} ATR)")
    clf = HistGradientBoostingClassifier(max_iter=prm["iter"], learning_rate=0.05, max_leaf_nodes=15,
                                         min_samples_leaf=prm["leaf"], l2_regularization=1.0, random_state=7).fit(Xtr, ytr < EXH)
    pe = clf.predict_proba(Xte)[:, 1]; lab = (yte < EXH).astype(float); br = np.mean(ytr < EXH)
    bs = np.mean((pe - lab) ** 2); bs0 = np.mean((br - lab) ** 2)
    p(f"  AUC {roc_auc_score(lab, pe):.3f}   Brier {bs:.4f} vs base rate {bs0:.4f} (skill {1 - bs / bs0:+.1%})")
    edges = np.quantile(pe, [0, .2, .4, .6, .8, 1])
    for k_ in range(5):
        m = (pe >= edges[k_]) & (pe <= edges[k_ + 1]) if k_ == 4 else (pe >= edges[k_]) & (pe < edges[k_ + 1])
        p(f"  quintile {k_ + 1}: predicted {pe[m].mean():.2f}  actual {lab[m].mean():.2f}  n {m.sum()}"
          f"  median remaining {np.median(yte[m]):.2f} ATR")
    for g, fs in GROUPS.items():
        u2 = [f for f in use if f not in fs]
        if len(u2) == len(use): continue
        c2 = HistGradientBoostingClassifier(max_iter=prm["iter"], learning_rate=0.05, max_leaf_nodes=15,
                                            min_samples_leaf=prm["leaf"], l2_regularization=1.0, random_state=7).fit(matrix(tr, u2), ytr < EXH)
        p(f"  AUC without {g:<4} {roc_auc_score(lab, c2.predict_proba(matrix(te, u2))[:, 1]):.3f}")
    # stratified view: the readings the owner asked about
    p("-- FULL model error by reading (eval period)")
    eF = res["FULL"][1]; eB = res["B1"][1]
    def strat(lbl, m):
        if m.sum() >= 20:
            p(f"  {lbl:<34} n {m.sum():5d}  medAE FULL {np.median(eF[m]):.3f} / B1 {np.median(eB[m]):.3f}"
              f"  within0.25 {np.mean(eF[m] <= HIT):.1%}  P(exh) {pe[m].mean():.2f} actual {lab[m].mean():.2f}")
    col = {f: matrix(te, [f])[:, 0] for f in ("td_combo", "td_seq", "htf_combo", "htf_seq", "rsi_div", "rei", "leg_n", "day_used", "hour_uk")}
    strat("all", np.ones(len(te), bool))
    strat("TF Combo or Seq countdown >= 9", (col["td_combo"] >= 9) | (col["td_seq"] >= 9))
    strat("HTF Combo or Seq countdown >= 9", (col["htf_combo"] >= 9) | (col["htf_seq"] >= 9))
    strat("both timeframes >= 9", ((col["td_combo"] >= 9) | (col["td_seq"] >= 9)) & ((col["htf_combo"] >= 9) | (col["htf_seq"] >= 9)))
    strat("RSI divergence", col["rsi_div"] == 1)
    strat("REI beyond 45 (move direction)", col["rei"] > 45)
    strat("wave position leg_n >= 3", col["leg_n"] >= 3)
    strat("day range used >= 1.0 ADR", col["day_used"] >= 1.0)
    strat("UK 07-11", (col["hour_uk"] >= 7) & (col["hour_uk"] < 11))
    strat("UK 12-17", (col["hour_uk"] >= 12) & (col["hour_uk"] < 17))
    strat("UK 20-06", (col["hour_uk"] >= 20) | (col["hour_uk"] < 6))
    return res


if __name__ == "__main__":
    mode, tf = sys.argv[1], sys.argv[2]
    for kind in ("X", "R"):
        run(mode, tf, kind)
    open(os.path.join(HERE, f"output_{mode}_{tf}.txt"), "w").write("\n".join(OUT) + "\n")
