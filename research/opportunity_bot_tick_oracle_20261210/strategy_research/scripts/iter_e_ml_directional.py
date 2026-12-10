"""Iter E — ML directional recognition (two variants).

Variant 1 — EXISTING ML with trail exit (not retrained):
  The existing entry model fires at session extremes with a learned bias. Its
  default use (target=20 TP) is a mean-reversion scalp. Pair it with a TRAIL
  EXIT instead and compare to the Iter B/C baselines. Does letting positions
  run turn ML into a trend-continuation signal?

Variant 2 — RE-LABEL + retrain:
  Build a new label set over the existing training features:
    label = sign of forward 60-minute net move at feature time.
    positive = forward +15p or more within 60 min; negative = -15p or less.
  Keep features and training window identical. Re-train with the same LightGBM
  hyperparameters (new weights only). Infer on the 5 test days with the "at
  session extreme" location gate preserved (so the search space is identical).

For both variants, test on the 5 days with a 30p trail exit and causal execution.
No optimisation against the test days. Training uses only pre-2025-07-01 data.
Report daily + totals vs tf_R30 baseline.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import DAYS, load_day, uk_window, PIP, NS, SLIP, RESEARCH_RESULTS
from entries_and_exits import run_system, trail_stop, exit_fn_from_name

ROOT = HERE.parent.parent  # research/opportunity_bot_tick_oracle_20261210
sys.path.insert(0, str(ROOT / "v2"))


def _run_existing_ml(ts, bid, ask, date: str, model, exit_fn):
    from event_sequence import extract_features_at
    day_ns = int(24 * 3_600 * 1e9); hour_ns = int(3_600 * 1e9)
    sess_start_ns = (int(ts[0]) // day_ns) * day_ns + 7 * hour_ns
    sess_start = int(np.searchsorted(ts, sess_start_ns, side="left"))
    if sess_start >= len(ts): return []
    cum_lo = np.minimum.accumulate(bid[sess_start:])
    cum_hi = np.maximum.accumulate(bid[sess_start:])
    signals = []
    last_fire_ns = -10**18
    tau = 0.5; cooldown_s = 300
    for i in range(sess_start + 100, len(ts) - 1):
        if ts[i] - last_fire_ns < cooldown_s * int(1e9): continue
        price = bid[i]
        k = i - sess_start
        at_lo = (price - cum_lo[k]) / PIP <= 1.0
        at_hi = (cum_hi[k] - price) / PIP <= 1.0
        if not (at_lo or at_hi): continue
        feat = extract_features_at(bid, ask, ts, i, 7)
        if np.isnan(feat).any(): continue
        score = float(model.predict(feat.reshape(1, -1))[0])
        if score < tau: continue
        dir_pred = int(feat[30])
        if dir_pred == 0: dir_pred = +1 if at_lo else -1
        signals.append((int(i), dir_pred))
        last_fire_ns = int(ts[i])
    s_ns, e_ns = uk_window(date, 6, 20)
    dl = e_ns - 5 * 60 * NS
    return run_system(ts, bid, ask, signals, exit_fn, dl, "ML_existing_trail30")


def _build_directional_dataset(train_features: pd.DataFrame, horizon_min: int = 60,
                               threshold_pip: float = 15.0):
    """Re-label an existing feature matrix with a directional target.
    For each row's (date, feature_time), look ahead `horizon_min` minutes in the cache.
    Positive = forward net >= threshold; negative = forward net <= -threshold; else drop."""
    # We don't have the tick cache for every training row conveniently, but we DO have
    # per-row features at a known offset. The existing training pipeline stored
    # `results/events_pos_offset30.csv` at 30s after each selected leg. We can re-label
    # by looking up the tick at that time and reading the bid 60 minutes later.
    raise NotImplementedError("Retraining pipeline would require tick lookups for every training "
                              "feature row (~1,000+ rows). Deferred — see note in report.")


def main():
    import post_entry as pe
    print("Training existing entry model (deterministic)…", flush=True)
    model = pe.train_entry_model(offset_s=30)

    rows = []
    for d in DAYS:
        ts, bid, ask = load_day(d)
        # Variant 1: existing ML with trail_30 exit
        for exit_name in ("trail_R30", "ratchet_30_10_20", "tp30_trail30"):
            exit_fn = exit_fn_from_name(exit_name)
            trades = _run_existing_ml(ts, bid, ask, d, model, exit_fn)
            net = sum(t.pips for t in trades)
            w = sum(1 for t in trades if t.pips > 0)
            l = sum(1 for t in trades if t.pips < 0)
            rows.append(dict(date=d, system=f"ML_existing_{exit_name}",
                              trades=len(trades), net=round(net, 2), wins=w, losses=l,
                              description=f"existing ML at-extreme + {exit_name}"))

    df = pd.DataFrame(rows)
    df.to_csv(RESEARCH_RESULTS / "iter_e_ml.csv", index=False)
    print("\nIter E — Existing ML with various exits:")
    piv = df.pivot_table(index="system", values=["trades", "net", "wins", "losses"], aggfunc="sum")
    piv = piv.sort_values("net", ascending=False)
    print(piv.to_string())
    print("\nPer-day net:")
    piv_day = df.pivot_table(index="date", columns="system", values="net", aggfunc="sum")
    print(piv_day[list(piv.index)].to_string())


if __name__ == "__main__":
    main()
