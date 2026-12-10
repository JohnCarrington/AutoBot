"""End-to-end rerun on the remediated framework.

Uses:
  - framework_remediation/scripts/eligibility.py          coverage-based day eligibility
  - framework_remediation/scripts/remediated_summarize.py inclusive, denominator-correct summary
  - v2/simple_profit_capture.py:replay()                  unchanged execution function
  - v2/simple_profit_capture.py:session_signals()         unchanged session rules
  - v2/post_entry.py:train_entry_model() + run_for_test_period logic   unchanged ML model

What changes from the pre-remediation pipeline:
  1. Day universe comes from eligibility CSV, not the 60k/20h tick thresholds.
  2. ML inference runs on ML_tradeable days (194), not the COMPLETE-tag subset (170).
  3. Session signals compute on per-checkpoint eligible days.
  4. Trade CSV retains end_quote_limited rows; they are flagged and reported separately.
  5. One-position mode global (no per-UTC-date reset).

No strategy parameters, filters or thresholds are changed. No optimisation.

Writes to framework_remediation/results/:
  post_entry_paths_remediated.parquet
  trades_remediated.csv
  summary_remediated.csv
"""
from __future__ import annotations
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent         # research/opportunity_bot_tick_oracle_20261210
RESULTS = ROOT / "results"
REM_RESULTS = HERE.parent / "results"
REM_RESULTS.mkdir(exist_ok=True)

sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "v2"))

from eligibility import compute_eligibility, CHECKPOINTS  # noqa: E402
from remediated_summarize import remediated_summary       # noqa: E402

PIP = 1e-4
NS = 1_000_000_000

ML_GRID = [(t, s) for t in (5, 10, 15, 20, 30) for s in (10, 20, None)]
SESSION_GRID = [(t, s) for t in (30, None) for s in (10, 20, None)]


def _generate_ml_signals(ml_dates: list[str]) -> pd.DataFrame:
    """Rerun post_entry.py's inference loop on the given date list, using the same
    deterministic entry model. Returns a DataFrame with the same schema as the
    original post_entry_paths.parquet (minus pattern labels we do not need here)."""
    import post_entry as pe  # from v2/
    from timescale_bus import load_day
    from event_sequence import extract_features_at

    print(f"[ML] training entry model (deterministic, seed=42)…", flush=True)
    t0 = time.time()
    model = pe.train_entry_model(offset_s=30)
    print(f"[ML] trained in {time.time()-t0:.1f}s. Running on {len(ml_dates)} ML-tradeable days.", flush=True)

    fires: list[dict] = []
    eval_window_ns = np.int64(4 * 3600 * 1_000_000_000)
    hour_ns = int(3_600 * 1e9); day_ns = int(24 * 3_600 * 1e9)
    for di, d in enumerate(ml_dates):
        try:
            ts, bid, ask = load_day(d)
        except Exception as e:
            raise RuntimeError(f"ML evaluation failed for eligible date {d}") from e
        sess_start_ns = (int(ts[0]) // day_ns) * day_ns + 7 * hour_ns
        sess_start = int(np.searchsorted(ts, sess_start_ns, side="left"))
        if sess_start >= len(ts): raise RuntimeError(f"Missing ML session on {d}")
        cum_lo = np.minimum.accumulate(bid[sess_start:])
        cum_hi = np.maximum.accumulate(bid[sess_start:])
        last_fire_ns = -10**18
        cooldown_s = 300
        tau = 0.5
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
            if dir_pred == 0:
                dir_pred = +1 if at_lo else -1
            entry_px = ask[i] if dir_pred == +1 else bid[i]
            fires.append({
                "date": d, "entry_idx": i, "entry_ns": int(ts[i]),
                "side": dir_pred, "entry_px": float(entry_px), "score": score,
            })
            last_fire_ns = int(ts[i])
        if (di + 1) % 25 == 0:
            print(f"  [ML] [{di+1}/{len(ml_dates)}] {d} fires_so_far={len(fires)}", flush=True)
    return pd.DataFrame(fires)


def _generate_session_signals(session_dates: dict[str, list[str]]) -> pd.DataFrame:
    """For each eligible checkpoint, record (date, label, entry_idx, entry_ns, side,
    deadline_ns). Driven by session_signals() unchanged."""
    from timescale_bus import load_day
    from simple_profit_capture import session_signals

    all_dates = sorted(set().union(*[set(v) for v in session_dates.values()]))
    rows: list[dict] = []
    for di, d in enumerate(all_dates):
        try:
            ts, bid, ask = load_day(d)
        except Exception as e:
            raise RuntimeError(f"Session evaluation failed for eligible date {d}") from e
        for label, i, side, deadline in session_signals(d, ts, bid, ask):
            if d in session_dates.get(label, []):
                rows.append({"date": d, "label": label, "entry_idx": int(i),
                             "entry_ns": int(ts[i]), "side": int(side),
                             "deadline_ns": int(deadline)})
        if (di + 1) % 50 == 0:
            print(f"  [session] [{di+1}/{len(all_dates)}] {d} signals={len(rows)}", flush=True)
    return pd.DataFrame(rows)


def _book_trades(ml_signals: pd.DataFrame, session_signals_df: pd.DataFrame) -> pd.DataFrame:
    """Replay each signal through v2/simple_profit_capture.py:replay(), unchanged,
    across the full TP/SL grids. Returns a flat DataFrame of trades.
    """
    from timescale_bus import load_day
    from simple_profit_capture import replay

    all_dates = sorted(set(ml_signals.date.astype(str)) | set(session_signals_df.date.astype(str)))
    out: list[dict] = []
    for di, d in enumerate(all_dates):
        ts, bid, ask = load_day(d)
        day_ml = ml_signals[ml_signals.date == d]
        for row in day_ml.itertuples(index=False):
            i = int(row.entry_idx)
            if not (0 <= i < len(ts)) or int(ts[i]) != int(row.entry_ns):
                raise ValueError(f"Signal/cache timestamp mismatch: {d} {i}")
            side = int(row.side)
            deadline = int(ts[i]) + 4 * 3600 * NS
            for target, stop in ML_GRID:
                tr = replay(ts, bid, ask, i, side, deadline, target, stop)
                if tr is None: continue
                out.append({"date": d, "family": "ML", "label": "frozen",
                            "target": str(target) if target is not None else "TIME",
                            "stop":   str(stop)   if stop   is not None else "NONE",
                            **tr})
        day_sess = session_signals_df[session_signals_df.date == d]
        for row in day_sess.itertuples(index=False):
            i = int(row.entry_idx)
            if not (0 <= i < len(ts)) or int(ts[i]) != int(row.entry_ns):
                raise ValueError(f"Signal/cache timestamp mismatch: {d} {i}")
            side = int(row.side); deadline = int(row.deadline_ns)
            for target, stop in SESSION_GRID:
                tr = replay(ts, bid, ask, i, side, deadline, target, stop)
                if tr is None: continue
                out.append({"date": d, "family": "session", "label": row.label,
                            "target": str(target) if target is not None else "TIME",
                            "stop":   str(stop)   if stop   is not None else "NONE",
                            **tr})
        if (di + 1) % 25 == 0:
            print(f"  [book] [{di+1}/{len(all_dates)}] {d} rows_so_far={len(out)}", flush=True)
    return pd.DataFrame(out)


def main():
    t0 = time.time()
    print("[1/4] Computing coverage-based eligibility…", flush=True)
    elig = compute_eligibility("2025-07-01", "2026-03-31")
    elig.to_csv(REM_RESULTS / "eligibility_2025_07_01_2026_03_31.csv", index=False)
    ml_dates = elig.loc[elig.ML_tradeable, "date"].astype(str).tolist()
    session_dates = {k: elig.loc[elig[k], "date"].astype(str).tolist() for k in CHECKPOINTS}
    print(f"  Days scanned: {len(elig)}. ML tradeable: {len(ml_dates)}. "
          f"Session (any): {int(elig.any_session.sum())}.", flush=True)

    print("[2/4] Regenerating ML signals on ML-tradeable universe…", flush=True)
    ml_sig = _generate_ml_signals(ml_dates)
    ml_sig.to_parquet(REM_RESULTS / "post_entry_paths_remediated.parquet")
    print(f"  ML fires: {len(ml_sig)} on {ml_sig.date.nunique()} days", flush=True)

    print("[3/4] Computing session signals on per-checkpoint eligible universe…", flush=True)
    sess_sig = _generate_session_signals(session_dates)
    sess_sig.to_parquet(REM_RESULTS / "session_signals_remediated.parquet")
    print(f"  session signals: {len(sess_sig)} across all labels", flush=True)

    print("[4/4] Booking trades through replay() and writing remediated summary…", flush=True)
    trades = _book_trades(ml_sig, sess_sig)
    # Add session all_four by duplicating session trades.
    combined = trades[trades.family == "session"].copy()
    combined["label"] = "all_four"
    trades = pd.concat([trades, combined], ignore_index=True)
    trades.to_csv(REM_RESULTS / "trades_remediated.csv", index=False)
    print(f"  total trade rows (incl all_four): {len(trades)}", flush=True)

    # Primary configs (same as audit report).
    primary = [("ML", "frozen", "20", "NONE"),
               ("ML", "frozen", "15", "NONE"),
               ("ML", "frozen", "30", "20"),
               ("session", "10_london",   "30", "NONE"),
               ("session", "14_new_york", "30", "NONE"),
               ("session", "06_grind",    "30", "NONE"),
               ("session", "16_reversal", "30", "NONE"),
               ("session", "all_four",    "30", "NONE")]
    # also the full grid for reference parity
    configs = set(primary)
    for t, s in ML_GRID:
        configs.add(("ML", "frozen",
                     str(t) if t is not None else "TIME",
                     str(s) if s is not None else "NONE"))
    for t, s in SESSION_GRID:
        for lbl in ("10_london", "14_new_york", "06_grind", "16_reversal", "all_four"):
            configs.add(("session", lbl,
                         str(t) if t is not None else "TIME",
                         str(s) if s is not None else "NONE"))

    summary = remediated_summary(trades, elig, sorted(configs))
    summary.to_csv(REM_RESULTS / "summary_remediated.csv", index=False)

    # Print headline only (bucket_scheme='all', primary cells)
    pview = summary[(summary.bucket_scheme == "all") &
                    summary.set_index(["family", "label", "target", "stop"]).index.isin(primary)]
    print()
    print("=== REMEDIATED HEADLINE (independent mode) ===")
    ind = pview[pview["mode"] == "independent"]
    print(ind[["family", "label", "target", "stop", "days_in_denom", "trades",
               "trades_complete", "trades_incomplete", "wins", "losses",
               "gross_win", "gross_loss", "net", "incomplete_net",
               "net_per_day", "median_day_pnl", "win_rate", "profit_factor",
               "days_ge_100"]].to_string(index=False))
    print()
    print("=== REMEDIATED HEADLINE (one_position mode) ===")
    op = pview[pview["mode"] == "one_position"]
    print(op[["family", "label", "target", "stop", "days_in_denom", "trades",
              "trades_complete", "trades_incomplete", "net", "net_per_day",
              "win_rate", "profit_factor", "days_ge_100"]].to_string(index=False))

    print(f"\n[done in {time.time()-t0:.1f}s] Wrote:", flush=True)
    for p in sorted(REM_RESULTS.glob("*")):
        print(f"  {p.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
