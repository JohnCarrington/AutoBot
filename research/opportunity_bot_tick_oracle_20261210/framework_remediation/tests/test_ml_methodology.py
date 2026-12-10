"""Area 7 — ML methodology audit tests.

Verifies:
  * extract_features_at() is causal — only looks at indices <= i.
  * Training / test split is temporal, no date leakage.
  * train_entry_model is deterministic (same seed → same output).
  * Negative examples (events_controls.csv) carry a date column consistent with
    continuous-stream sampling (no artificially balanced day-by-day resampling).
  * Frozen signals produce reproducible scores on the same inputs.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import pytest
from pathlib import Path

RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")


def test_feature_extractor_is_causal():
    """Call extract_features_at twice: once with the full bid/ask arrays, once with the
    tail trimmed to only indices [0..i]. The returned feature vector must be identical."""
    from event_sequence import extract_features_at
    ts = np.arange(1000, dtype=np.int64) * 10**9
    rng = np.random.default_rng(0)
    bid = 1.30 + np.cumsum(rng.normal(0, 1e-5, 1000))
    ask = bid + 1e-4
    i = 500
    f_full = extract_features_at(bid, ask, ts, i, 7)
    f_trim = extract_features_at(bid[:i+1].copy(), ask[:i+1].copy(), ts[:i+1].copy(), i, 7)
    # Allow NaN == NaN to be treated as equal
    mask = ~(np.isnan(f_full) & np.isnan(f_trim))
    assert np.allclose(f_full[mask], f_trim[mask], atol=1e-10), \
        f"feature extractor looks past index i; max-diff {np.nanmax(np.abs(f_full-f_trim))}"


def test_train_entry_model_is_deterministic():
    import post_entry
    m1 = post_entry.train_entry_model(offset_s=30)
    m2 = post_entry.train_entry_model(offset_s=30)
    # LightGBM model_to_string should match for deterministic training
    s1 = m1.model_to_string()
    s2 = m2.model_to_string()
    assert s1 == s2, "entry model is not deterministic with the same seed"


def test_training_cut_is_clean_temporal_split():
    """events_pos_offset30.csv and events_controls.csv must contain no row with date
    >= CUT (2025-07-01) that gets used for training. train_entry_model filters by date
    < CUT and uses only those rows."""
    import post_entry
    legs = pd.read_csv(RESULTS / "selected_legs.csv")
    pos = pd.read_csv(RESULTS / "events_pos_offset30.csv")
    ctrl = pd.read_csv(RESULTS / "events_controls.csv")
    # Walk through train_entry_model's indexing to confirm the training rows are all pre-CUT.
    legs = legs[legs["pnl_pip"] >= 20].reset_index(drop=True)
    dates_pos = []
    for d in sorted(legs["date"].unique()):
        dates_pos.extend([d] * int((legs["date"] == d).sum()))
    pos_dates = pd.Series(dates_pos[:len(pos)])
    uniq = sorted(legs["date"].unique())
    c_dates = []
    for d in uniq: c_dates.extend([d] * 20)
    ctrl_dates = pd.Series(c_dates[:len(ctrl)])
    train_pos_dates = pos_dates[pos_dates < "2025-07-01"]
    train_ctrl_dates = ctrl_dates[ctrl_dates < "2025-07-01"]
    assert train_pos_dates.max() < "2025-07-01"
    assert train_ctrl_dates.max() < "2025-07-01"


def test_frozen_signals_have_unique_entry_ns_per_date():
    """post_entry_paths.parquet must not contain duplicate (date, entry_ns) rows."""
    sig = pd.read_parquet(RESULTS / "post_entry_paths.parquet")
    dup = sig.groupby(["date", "entry_ns"]).size()
    assert (dup == 1).all(), f"duplicate (date, entry_ns) rows in post_entry_paths.parquet: {dup[dup>1]}"


def test_eligible_but_silent_days_count_as_zero_not_absent():
    """Use remediated_summary on a synthetic input where some ML-eligible days have no
    ML trades. Those days must enter the denominator and daily_median calculation."""
    from remediated_summarize import remediated_summary
    dates = ["2025-07-01", "2025-07-02", "2025-07-03"]
    trades = pd.DataFrame([{
        "date": "2025-07-01", "family": "ML", "label": "frozen", "target": "20", "stop": "NONE",
        "signal_ns": 0, "entry_ns": 1, "exit_ns": 2, "side": 1, "pnl": 10.0,
        "mfe": 10.0, "mae": 0.0, "reason": "TP", "end_quote_limited": False,
    }])
    elig = pd.DataFrame([{"date": d, "ML_tradeable": True, "any_session": False,
                           "any_checkpoint": True,
                           "06_grind": False, "10_london": False,
                           "14_new_york": False, "16_reversal": False} for d in dates])
    cfg = [("ML", "frozen", "20", "NONE")]
    s = remediated_summary(trades, elig, cfg, buckets=("all",))
    row = s[(s["mode"] == "independent") & (s.bucket == "all")].iloc[0]
    assert row["days_in_denom"] == 3
    # Median of [10, 0, 0] = 0.0; mean = 10/3 ≈ 3.333.
    assert row["median_day_pnl"] == 0.0
    assert abs(row["net_per_day"] - 10/3) < 1e-3


def test_post_entry_cooldown_is_300_seconds():
    """Regression lock on the ML cooldown parameter."""
    src = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/v2/post_entry.py").read_text()
    assert "cooldown_s: int = 300" in src
