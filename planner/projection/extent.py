"""Reversal-extent model M1 (STP projection design 082760d, F3), evaluated in pure Python.

The frozen recorder models model_1h_R.pkl / model_4h_R.pkl (scikit-learn HistGradientBoostingRegressor, quantile
loss, Q = 0.1, 0.25, 0.5, 0.75, 0.9) were exported once to models/reversal_<tf>.json by
research/stp_projection/export_trees.py. The evaluation is sklearn's own:
  raw = baseline, then + the leaf value of each tree in iteration order;
  at a split: NaN goes left when missing_go_to_left, else right; otherwise x <= num_threshold goes left.
The quantile link is the identity. The five predictions are then sorted and clipped at 0 (model.pred_q), and
priced from the terminated extreme as observe.model_projection does: price = ref + sg x y x atr.
"""
import json
import math
import os
from decimal import ROUND_HALF_EVEN, Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
Q_KEYS = ("q10", "q25", "q50", "q75", "q90")
TENTH = Decimal("0.1")
_MODELS = {}


class Model:
    def __init__(self, doc):
        self.tf = doc["tf"]
        self.feats = list(doc["feats"])
        self.Q = list(doc["Q"])
        self.source_sha256 = doc.get("source_sha256")
        # per quantile: (baseline, [tree]); tree = parallel lists for speed
        self.models = []
        for m in doc["models"]:
            trees = []
            for nodes in m["trees"]:
                trees.append(tuple(list(col) for col in zip(*nodes)))
            self.models.append((m["baseline"], trees))

    def predict_one(self, x):
        """Raw predictions (one per quantile, in Q order) for one feature vector (floats; NaN = missing)."""
        out = []
        for base, trees in self.models:
            raw = 0.0
            raw += base
            for value, fidx, thr, mleft, left, right, leaf in trees:
                k = 0
                while not leaf[k]:
                    v = x[fidx[k]]
                    if v != v:                       # NaN
                        k = left[k] if mleft[k] else right[k]
                    elif v <= thr[k]:
                        k = left[k]
                    else:
                        k = right[k]
                raw += value[k]
            out.append(raw)
        return out

    def quantiles(self, x):
        """model.pred_q: sorted, then clipped at 0."""
        return [max(v, 0.0) for v in sorted(self.predict_one(x))]


def load(tf):
    m = _MODELS.get(tf)
    if m is None:
        with open(os.path.join(HERE, "models", f"reversal_{tf}.json")) as fh:
            m = _MODELS[tf] = Model(json.load(fh))
    return m


def vector(model, feats):
    """The model's feature vector from a feature dict (model.matrix: absent or None means missing = NaN)."""
    out = []
    for f in model.feats:
        v = feats.get(f)
        out.append(math.nan if v is None or v == "" else float(v))
    return out


def price(x):
    """A float price as the store's 0.1-point Decimal, rounded exactly as Python's round(x, 1)."""
    return Decimal(x).quantize(TENTH, rounding=ROUND_HALF_EVEN)


def project(tf, feats, ref, sg, atr):
    """{q10..q90: Decimal}: price = ref + sg x y x atr for each sorted, clipped quantile y; plus the raw y values."""
    model = load(tf)
    q = model.quantiles(vector(model, feats))
    out = {k: price(ref + sg * y * atr) for k, y in zip(Q_KEYS, q)}
    out["y"] = q
    return out
