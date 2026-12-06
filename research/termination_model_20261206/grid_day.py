"""Development grid for the day model (2025-07..12 evaluation only; PROTOCOL.md section 7)."""
import numpy as np
from sklearn.metrics import roc_auc_score
import model_day as D
rows = D.load(); (a0, a1), ev = D.PER["dev"]
tr = [r for r in rows if a0 <= r["day"][:10] < a1]; te = [r for r in rows if ev[0] <= r["day"][:10] < ev[1]]
ytr = np.array([float(r["y"]) for r in tr]); y = np.array([float(r["y"]) for r in te])
act = np.array([r["active"] == "1.0" for r in te]); hrs = np.array([float(r["hours_in"]) for r in te])
early = act & (hrs <= 10)
sets = {"FULL": list(D.GROUPS), "BASE": D.BASE, "SES+GEO": ["SES", "GEO"], "SES+GEO+MOM": ["SES", "GEO", "MOM"],
        "BASE+MOM+HTF": D.BASE + ["MOM", "HTF"], "BASE+MOM+HTF+TD": D.BASE + ["MOM", "HTF", "TD"]}
for leaf in (200, 500, 1000):
    for it in (150, 300):
        prm = dict(leaf=leaf, iter=it)
        for nm, g in sets.items():
            fs = D.feats(g, rows); P = D.fitpred(tr, te, fs, ytr, prm)
            c = D.clf(prm).fit(D.M(tr, fs), ytr < D.IN); pe = c.predict_proba(D.M(te, fs))[:, 1]; lab = y < D.IN
            print(f"leaf {leaf:4d} iter {it:3d} {nm:<16} pinball all {D.pinball(P, y):.4f} active {D.pinball(P[act], y[act]):.4f}"
                  f" early {D.pinball(P[early], y[early]):.4f}  AUC active {roc_auc_score(lab[act], pe[act]):.3f} early {roc_auc_score(lab[early], pe[early]):.3f}", flush=True)
