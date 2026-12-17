"""Equivalence 3a: pure-Python trees (planner/projection/extent.py) vs scikit-learn predict on every row of the
recorder's model rows rows_1h_R.csv.gz / rows_4h_R.csv.gz (all rows, censored included), all five quantiles.
Condition: |diff| <= 1e-9. Run: nice -n 19 ~/venvs/research-numpy/bin/python research/stp_projection/equiv_trees.py
"""
import os, pickle, sys
import numpy as np
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SRC = "/home/autobot/worktrees/autobot-termination-model/research/termination_model_20261206"
sys.path.insert(0, ROOT); sys.path.insert(0, SRC)
import model as MS  # noqa: E402  (the recorder's own matrix / pred_q)
from planner.projection import extent  # noqa: E402

res = {}
for tf in ("1h", "4h"):
    m = pickle.load(open(os.path.join(SRC, f"model_{tf}_R.pkl"), "rb"))
    rows = MS.load(tf, "R")
    for r in rows: r["dirup"] = 1.0 if r["dir"] == "up" else 0.0
    X = MS.matrix(rows, m["feats"])
    ref_raw = np.column_stack([e.predict(X) for e in m["q"]])
    ref_q = MS.pred_q(m["q"], X)
    em = extent.load(tf)
    assert em.feats == list(m["feats"])
    mine_raw = np.array([em.predict_one(list(x)) for x in X])
    mine_q = np.array([em.quantiles(list(x)) for x in X])
    d_raw = np.abs(mine_raw - ref_raw); d_q = np.abs(mine_q - ref_q)
    nan_cells = int(np.isnan(X).sum())
    res[tf] = (len(rows), X.shape[1], nan_cells, d_raw.max(), int((d_raw > 0).sum()), d_q.max(), int((d_raw > 1e-9).sum()))
    print(f"{tf}: rows {len(rows)} feats {X.shape[1]} NaN cells {nan_cells}; raw max|diff| {d_raw.max():.3e} "
          f"(cells != 0: {(d_raw > 0).sum()}), sorted/clipped max|diff| {d_q.max():.3e}, cells > 1e-9: {(d_raw > 1e-9).sum()}")
