"""Export the frozen reversal-extent models (termination model cf4cbe3 / recorder b458cfd: model_1h_R.pkl and
model_4h_R.pkl, five HistGradientBoostingRegressor quantile models each) to JSON trees for the pure-Python
evaluator planner/projection/extent.py (STP projection design 082760d, F3 = M1).

Each model: baseline (sklearn _baseline_prediction), and per iteration the tree's nodes from sklearn's own
TreePredictor.nodes: value, feature_idx, num_threshold, missing_go_to_left, left, right, is_leaf.
Floats are written with repr (exact round-trip). Categorical splits must not exist (asserted).

Run (research venv): nice -n 19 ~/venvs/research-numpy/bin/python research/stp_projection/export_trees.py
"""
import hashlib, json, os, pickle, sys

import numpy as np
import sklearn

SRC = "/home/autobot/worktrees/autobot-termination-model/research/termination_model_20261206"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "planner", "projection", "models")


def export(tf):
    path = os.path.join(SRC, f"model_{tf}_R.pkl")
    raw = open(path, "rb").read()
    m = pickle.loads(raw)
    models = []
    for est, q in zip(m["q"], m["Q"]):
        assert est.get_params()["loss"] == "quantile" and est.get_params()["quantile"] == q
        assert est.n_trees_per_iteration_ == 1
        base = est._baseline_prediction
        assert base.shape == (1, 1)
        trees = []
        for it in est._predictors:
            assert len(it) == 1
            nodes = it[0].nodes
            assert not nodes["is_categorical"].any()
            trees.append([[float(n["value"]), int(n["feature_idx"]), float(n["num_threshold"]),
                           int(n["missing_go_to_left"]), int(n["left"]), int(n["right"]), int(n["is_leaf"])]
                          for n in nodes])
        models.append(dict(quantile=q, baseline=float(base[0, 0]), n_iter=int(est.n_iter_), trees=trees))
    doc = dict(source=os.path.basename(path), source_sha256=hashlib.sha256(raw).hexdigest(), sklearn=sklearn.__version__,
               tf=tf, kind="R", feats=list(m["feats"]), Q=list(m["Q"]), n_fit=m.get("n"),
               node_fields=["value", "feature_idx", "num_threshold", "missing_go_to_left", "left", "right", "is_leaf"],
               models=models)
    os.makedirs(OUT, exist_ok=True)
    out = os.path.join(OUT, f"reversal_{tf}.json")
    with open(out, "w") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    print(tf, "->", os.path.normpath(out), [md["n_iter"] for md in models], "iterations")


if __name__ == "__main__":
    for tf in (sys.argv[1:] or ["1h", "4h"]):
        export(tf)
