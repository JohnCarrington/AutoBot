"""Termination model, day scale: evaluation (PROTOCOL.md section 7). Accuracy only.
  python model_day.py dev | test | final
"""
import sys, os, json, gzip, csv, pickle
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor, HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from model import Q, pinball, boot_diff, weeks  # noqa: E402

IN = 0.05            # "extreme already in (or within 0.05 ADR, about 4 pips)"
HIT = 0.10           # point hit: within 0.10 ADR (about 8 pips)
GROUPS = {
    "SES": ["hours_in", "hour_uk", "dow"],
    "VOL": ["used", "adr5_20", "atr1h_adr", "prev_range"],
    "GEO": ["pull", "from_open", "active", "prev_cloc", "prev_dir"],
    "LVL": ["lvl_P1", "lvl_P2", "lvl_P3", "lvl_PD", "lvl_PW", "lvl_RP", "lvl_R50"],
    "MM": ["lvl_ADR", "lvl_EQ"],
    "TD": ["h1_setup", "h1_seq", "h1_combo", "h4_setup", "h4_seq", "h4_combo", "d1_setup", "d1_seq", "d1_combo"],
    "MOM": ["h1_rsi", "h1_rei", "h4_rsi", "h4_rei", "d1_rsi", "d1_rei", "h1_div"],
    "HTF": ["ema20_align", "h4_dir_align"],
}
BASE = ["SES", "VOL", "GEO"]          # what is known from the clock, volatility and the price path alone
PER = {"dev": (("2024-03-01", "2025-07-01"), ("2025-07-01", "2026-01-01")),
       "test": (("2024-03-01", "2026-01-01"), ("2026-01-01", "2026-12-04")),
       "final": (("2024-03-01", "2026-12-04"), None)}
CFGF = os.path.join(HERE, "frozen_config.json")
OUT = []


def p(*a):
    s = " ".join(str(x) for x in a); OUT.append(s); print(s, flush=True)


ALIAS = {"S1": "P1", "R1": "P1", "S2": "P2", "R2": "P2", "S3": "P3", "R3": "P3", "PDL": "PD", "PDH": "PD",
         "PWL": "PW", "PWH": "PW"}


def load():
    rows = list(csv.DictReader(gzip.open(os.path.join(HERE, "rows_day.csv.gz"), "rt")))
    for r in rows:
        for k, v in ALIAS.items():
            if r.get("lvl_" + k, "") != "": r["lvl_" + v] = r["lvl_" + k]
        r["is_low"] = 1.0 if r["side"] == "low" else 0.0
    return rows


def M(rows, fs):
    out = np.full((len(rows), len(fs)), np.nan)
    for i, r in enumerate(rows):
        for j, f in enumerate(fs):
            v = r.get(f, "")
            if v not in ("", None): out[i, j] = float(v)
    return out


def reg(prm, q):
    return HistGradientBoostingRegressor(loss="quantile", quantile=q, max_iter=prm["iter"], learning_rate=0.05,
                                         max_leaf_nodes=15, min_samples_leaf=prm["leaf"], l2_regularization=1.0, random_state=7)


def clf(prm):
    return HistGradientBoostingClassifier(max_iter=prm["iter"], learning_rate=0.05, max_leaf_nodes=15,
                                          min_samples_leaf=prm["leaf"], l2_regularization=1.0, random_state=7)


def fitpred(tr, te, fs, ytr, prm):
    Xtr, Xte = M(tr, fs), M(te, fs)
    P = np.column_stack([reg(prm, q).fit(Xtr, ytr).predict(Xte) for q in Q]); P.sort(axis=1)
    return np.maximum(P, 0)


def feats(groups, rows):
    return [f for g in groups for f in GROUPS[g] if f in rows[0] or any(f in r for r in rows[:50])] + ["is_low"]


def show(name, P, y, adr, mask=None):
    m = np.ones(len(y), bool) if mask is None else mask
    e = np.abs(P[m, 2] - y[m])
    p(f"  {name:<34} n {m.sum():6d}  medAE {np.median(e):.3f} ADR ({np.median(e * adr[m]):5.1f} pips)  meanAE {e.mean():.3f}"
      f"  within0.10 {np.mean(e <= HIT):5.1%}  pinball {pinball(P[m], y[m]):.4f}"
      f"  cover80 {np.mean((y[m] >= P[m, 0]) & (y[m] <= P[m, 4])):5.1%}")
    return np.abs(P[:, 2] - y)


def boot_auc(l, a, b, wk, n=500, seed=20261206):
    rng = np.random.default_rng(seed); u = np.unique(wk); idx = {w: np.nonzero(wk == w)[0] for w in u}; out = []
    for _ in range(n):
        s = np.concatenate([idx[w] for w in rng.choice(u, len(u))])
        if 0 < l[s].sum() < len(s): out.append(roc_auc_score(l[s], a[s]) - roc_auc_score(l[s], b[s]))
    return np.percentile(out, 2.5), np.percentile(out, 97.5)


def run(mode):
    rows = load()
    (a0, a1), ev = PER[mode]
    tr = [r for r in rows if a0 <= r["day"][:10] < a1]
    cfg = json.load(open(CFGF))["day"] if mode != "dev" and os.path.exists(CFGF) else dict(iter=300, leaf=200)
    allf = feats(list(GROUPS), rows); base = feats(BASE, rows)
    full = feats(cfg["q_groups"], rows) if "q_groups" in cfg else allf          # frozen projection inputs
    cfull = feats(cfg["c_groups"], rows) if "c_groups" in cfg else allf        # frozen exhaustion inputs
    ytr = np.array([float(r["y"]) for r in tr])
    if mode == "final":
        models = dict(q=[reg(cfg, q).fit(M(tr, full), ytr) for q in Q], clf=clf(cfg).fit(M(tr, cfull), ytr < IN),
                      feats=full, cfeats=cfull, Q=Q, n=len(tr), IN=IN)
        pickle.dump(models, open(os.path.join(HERE, "model_day.pkl"), "wb")); p("saved model_day.pkl", len(tr)); return
    te = [r for r in rows if ev[0] <= r["day"][:10] < ev[1]]
    y = np.array([float(r["y"]) for r in te]); adr = np.array([float(r["adr"]) for r in te]); wk = weeks(te)
    p(f"=== day scale, {mode}: train {a0}..{a1} {len(tr)} rows ({len(set(r['day'] for r in tr))} days);"
      f" evaluate {ev[0]}..{ev[1]} {len(te)} rows ({len(set(r['day'] for r in te))} days); params {cfg}")
    p(f"outcome: median further extension {np.median(y):.3f} ADR; extreme already in (< {IN}) {np.mean(y < IN):.1%}")
    hrs = np.array([float(r["hours_in"]) for r in te]); act = np.array([r["active"] == "1.0" for r in te])
    Pf = fitpred(tr, te, full, ytr, cfg); Pb = fitpred(tr, te, base, ytr, cfg)
    Pall = fitpred(tr, te, allf, ytr, cfg) if full != allf else None
    Pmom = fitpred(tr, te, feats(cfg["q_groups"] + ["MOM"], rows), ytr, cfg) if "q_groups" in cfg else None
    # clock baseline: unconditional quantiles per hour of the FX day
    htr = np.array([float(r["hours_in"]) for r in tr]); Ph = np.zeros((len(te), 5))
    for h in np.unique(hrs):
        Ph[hrs == h] = np.quantile(ytr[htr == h], Q) if (htr == h).sum() > 30 else np.quantile(ytr, Q)
    fixed = {}
    for lv in ("lvl_RP", "lvl_P1", "lvl_P2", "lvl_ADR", "lvl_EQ"):
        v = M(te, [lv])[:, 0]; fixed[lv] = np.column_stack([np.where(np.isnan(v), 0, np.maximum(v, 0))] * 5)
    for lbl, mask in (("ALL decisions", None), ("active side only", act), ("first hour of the FX day (evening before)", hrs <= 1),
                      ("hours 1-10 (Asia to London open), active", act & (hrs <= 10)), ("hours 10-16 (London/NY), active", act & (hrs > 10) & (hrs <= 16))):
        p(f"-- {lbl}")
        e0 = show("B1 extreme already in", np.zeros((len(te), 5)), y, adr, mask)
        show("clock baseline (hour quantiles)", Ph, y, adr, mask)
        eb = show("BASE clock+volatility+path", Pb, y, adr, mask)
        for lv, P in fixed.items(): show("fixed level " + lv[4:], P, y, adr, mask)
        if Pmom is not None: show("variant: frozen + MOM", Pmom, y, adr, mask)
        if Pall is not None: show("variant: all families", Pall, y, adr, mask)
        ef = show("FROZEN projection model" if Pall is not None else "FULL combined", Pf, y, adr, mask)
        mm = np.ones(len(y), bool) if mask is None else mask
        eh = np.abs(Ph[:, 2] - y)
        for nm, e2 in (("BASE", eb), ("B1", e0), ("clock", eh)):
            d, lo, hi = boot_diff(ef[mm], e2[mm], wk[mm])
            p(f"     FULL - {nm}: mean abs error {d:+.4f} ADR (95% CI {lo:+.4f} .. {hi:+.4f})")
    p("-- contribution of each analytical family (pinball, all decisions)")
    Pa = Pall if Pall is not None else Pf
    pf = pinball(Pa, y); pb = pinball(Pb, y); p(f"  FULL (all families) {pf:.4f}   BASE {pb:.4f}   frozen {pinball(Pf, y):.4f}")
    for g in GROUPS:
        if g in BASE: continue
        P2 = fitpred(tr, te, base + [f for f in GROUPS[g] if f in allf], ytr, cfg)
        P3 = fitpred(tr, te, [f for f in allf if f not in GROUPS[g]], ytr, cfg)
        p(f"  BASE + {g:<4} {pinball(P2, y):.4f} ({pinball(P2, y) - pb:+.4f})    FULL without {g:<4} {pinball(P3, y):.4f} ({pinball(P3, y) - pf:+.4f})")
    for g in BASE:
        P3 = fitpred(tr, te, [f for f in allf if f not in GROUPS[g]], ytr, cfg)
        p(f"  FULL without {g:<4} {pinball(P3, y):.4f} ({pinball(P3, y) - pf:+.4f})")
    p(f"-- exhaustion: P(the day's extreme is already in, within {IN} ADR)")
    lab = (y < IN).astype(float)
    cf = clf(cfg).fit(M(tr, cfull), ytr < IN); pe = cf.predict_proba(M(te, cfull))[:, 1]
    ca = clf(cfg).fit(M(tr, allf), ytr < IN); pa = ca.predict_proba(M(te, allf))[:, 1]
    cb = clf(cfg).fit(M(tr, base), ytr < IN); pbx = cb.predict_proba(M(te, base))[:, 1]
    br = np.mean(ytr < IN)
    for lbl, mask in (("all", np.ones(len(y), bool)), ("active side", act), ("active, hours <= 10", act & (hrs <= 10)),
                      ("active, hours 10-16", act & (hrs > 10) & (hrs <= 16))):
        l, a_, b_ = lab[mask], pe[mask], pbx[mask]
        dd = [boot_auc(l, a_, b_, wk[mask])]
        p(f"  {lbl:<22} n {mask.sum():6d} rate {l.mean():.2f}  AUC FROZEN {roc_auc_score(l, a_):.3f}  BASE {roc_auc_score(l, b_):.3f}"
          f"  all-families {roc_auc_score(l, pa[mask]):.3f}  (FROZEN-BASE 95% CI {dd[0][0]:+.3f} .. {dd[0][1]:+.3f})"
          f"  Brier FULL {np.mean((a_ - l) ** 2):.4f} BASE {np.mean((b_ - l) ** 2):.4f} rate-only {np.mean((br - l) ** 2):.4f}")
    edges = np.quantile(pe[act], [0, .2, .4, .6, .8, 1])
    for k in range(5):
        m = act & (pe >= edges[k]) & ((pe <= edges[k + 1]) if k == 4 else (pe < edges[k + 1]))
        p(f"  active quintile {k + 1}: predicted {pe[m].mean():.2f}  actual {lab[m].mean():.2f}  n {m.sum()}  median further {np.median(y[m]):.3f} ADR")
    for g in GROUPS:
        if g in BASE: continue
        fs2 = base + [f for f in GROUPS[g] if f in allf]; c2 = clf(cfg).fit(M(tr, fs2), ytr < IN)
        p2 = c2.predict_proba(M(te, fs2))[:, 1]; em = act & (hrs <= 10)
        p(f"  AUC BASE + {g:<4} all {roc_auc_score(lab, p2):.3f}  active {roc_auc_score(lab[act], p2[act]):.3f}  active early {roc_auc_score(lab[em], p2[em]):.3f}")
    p("-- FULL vs BASE by reading (active side)")
    col = {f: M(te, [f])[:, 0] for f in ("h4_combo", "h4_seq", "d1_combo", "d1_seq", "h1_combo", "h1_seq", "h1_div", "h4_rei", "lvl_RP", "used")}
    def strat(lbl, m):
        m = m & act
        if m.sum() >= 30:
            p(f"  {lbl:<38} n {m.sum():5d}  medAE FULL {np.median(ef[m]):.3f} BASE {np.median(eb[m]):.3f} B1 {np.median(e0[m]):.3f}"
              f"  P(in) FULL {pe[m].mean():.2f} BASE {pbx[m].mean():.2f} actual {lab[m].mean():.2f}")
    strat("all active", np.ones(len(y), bool))
    strat("4h countdown (Seq or Combo) >= 9", (col["h4_combo"] >= 9) | (col["h4_seq"] >= 9))
    strat("daily countdown >= 9", (col["d1_combo"] >= 9) | (col["d1_seq"] >= 9))
    strat("daily AND 4h countdown >= 9", ((col["d1_combo"] >= 9) | (col["d1_seq"] >= 9)) & ((col["h4_combo"] >= 9) | (col["h4_seq"] >= 9)))
    strat("1h divergence at a new day extreme", col["h1_div"] == 1)
    strat("4h REI beyond 45 (move direction)", col["h4_rei"] > 45)
    strat("Range Projection reached or passed", col["lvl_RP"] <= 0)
    strat("Range Projection within 0.15 ADR ahead", (col["lvl_RP"] > 0) & (col["lvl_RP"] <= 0.15))
    strat("range used >= 1 ADR", col["used"] >= 1)
    return dict(Pf=Pf, te=te)


if __name__ == "__main__":
    run(sys.argv[1])
    open(os.path.join(HERE, f"output_day_{sys.argv[1]}.txt"), "w").write("\n".join(OUT) + "\n")
