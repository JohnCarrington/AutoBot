"""Areas 1, 5, 7, 8 — remediated summariser regression tests.

Covers the behavioural fixes:
  * end_quote_limited trades are NOT silently excluded; they go into totals and
    get a separate incomplete_trades/incomplete_net count.
  * one_position mode does not reset occupancy at each UTC date.
  * Denominators reflect the family's eligible-day set, not evaluated-days-only.
  * Gross+loss identity reconciles with net exactly.
  * Known-answer aggregate: a handcrafted trade DataFrame produces predictable totals.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import pytest

from remediated_summarize import remediated_summary


def _make_elig(dates: list[str], ml=True, sess=True) -> pd.DataFrame:
    rows = [{"date": d, "ML_tradeable": ml, "06_grind": sess, "10_london": sess,
             "14_new_york": sess, "16_reversal": sess, "any_session": sess,
             "any_checkpoint": ml or sess} for d in dates]
    return pd.DataFrame(rows)


def _trade(date, family, label, target, stop, entry_ns, exit_ns, pnl, side=1,
           end_quote_limited=False):
    return {
        "date": date, "family": family, "label": label,
        "target": str(target) if target is not None else "TIME",
        "stop":   str(stop)   if stop   is not None else "NONE",
        "signal_ns": entry_ns, "entry_ns": entry_ns, "exit_ns": exit_ns, "side": side,
        "pnl": pnl, "mfe": max(pnl, 0), "mae": min(pnl, 0),
        "reason": "TP" if pnl > 0 else "SL" if pnl < -1 else "TIME",
        "end_quote_limited": end_quote_limited,
    }


def test_denominator_is_eligible_days_not_fired_days():
    # 3 ML-tradeable days; only 1 produces an ML trade.
    dates = ["2025-07-01", "2025-07-02", "2025-07-03"]
    trades = pd.DataFrame([_trade("2025-07-01", "ML", "frozen", 20, None,
                                   100, 200, 10.0)])
    elig = _make_elig(dates, ml=True, sess=False)
    cfg = [("ML", "frozen", "20", "NONE")]
    s = remediated_summary(trades, elig, cfg, buckets=("all",))
    row = s[(s["mode"] == "independent") & (s.bucket == "all")].iloc[0]
    assert row["days_in_denom"] == 3
    assert row["trades"] == 1
    # +10 pips total over 3 days = +3.333 per day
    assert abs(row["net_per_day"] - (10.0 / 3)) < 1e-3


def test_incomplete_trades_are_included_and_flagged():
    dates = ["2025-07-01"]
    trades = pd.DataFrame([
        _trade("2025-07-01", "ML", "frozen", 20, None, 1, 2, +5.0, end_quote_limited=False),
        _trade("2025-07-01", "ML", "frozen", 20, None, 10, 20, -3.0, end_quote_limited=True),
    ])
    elig = _make_elig(dates, ml=True, sess=False)
    cfg = [("ML", "frozen", "20", "NONE")]
    s = remediated_summary(trades, elig, cfg, buckets=("all",))
    row = s[(s["mode"] == "independent") & (s.bucket == "all")].iloc[0]
    assert row["trades"] == 2
    assert row["trades_complete"] == 1
    assert row["trades_incomplete"] == 1
    assert abs(row["net"] - (+5.0 - 3.0)) < 1e-6
    assert abs(row["incomplete_net"] - (-3.0)) < 1e-6


def test_gross_win_plus_gross_loss_equals_net():
    dates = ["2025-07-01"]
    trades = pd.DataFrame([
        _trade("2025-07-01", "ML", "frozen", 20, None, 1, 2, +12.0),
        _trade("2025-07-01", "ML", "frozen", 20, None, 3, 4, -7.0),
        _trade("2025-07-01", "ML", "frozen", 20, None, 5, 6, +4.0),
    ])
    elig = _make_elig(dates, ml=True, sess=False)
    cfg = [("ML", "frozen", "20", "NONE")]
    row = remediated_summary(trades, elig, cfg, buckets=("all",))
    row = row[(row["mode"] == "independent") & (row.bucket == "all")].iloc[0]
    assert abs(row["gross_win"] + row["gross_loss"] - row["net"]) < 0.015


def test_one_position_global_no_per_date_reset():
    # Trade A spans 2025-07-01 23:00 -> 2025-07-02 01:00 UTC.
    # Trade B signals at 2025-07-02 00:30 UTC — should be blocked by global one-pos.
    dates = ["2025-07-01", "2025-07-02"]
    ns_a_entry = int(pd.Timestamp("2025-07-01 23:00").value)
    ns_a_exit  = int(pd.Timestamp("2025-07-02 01:00").value)
    ns_b_entry = int(pd.Timestamp("2025-07-02 00:30").value)
    ns_b_exit  = int(pd.Timestamp("2025-07-02 02:00").value)
    trades = pd.DataFrame([
        _trade("2025-07-01", "ML", "frozen", 20, None, ns_a_entry, ns_a_exit, +5.0),
        _trade("2025-07-02", "ML", "frozen", 20, None, ns_b_entry, ns_b_exit, +3.0),
    ])
    elig = _make_elig(dates, ml=True, sess=False)
    cfg = [("ML", "frozen", "20", "NONE")]
    s = remediated_summary(trades, elig, cfg, buckets=("all",))
    op = s[(s["mode"] == "one_position") & (s.bucket == "all")].iloc[0]
    # Trade B's entry is before A's exit → excluded under global one_pos.
    assert op["trades"] == 1
    assert abs(op["net"] - 5.0) < 1e-6


def test_monthly_bucket_includes_eligible_zero_days():
    # Two ML-tradeable days in Jul, but only one ML trade. monthly 2025-07 net_per_day should
    # divide by 2 eligible days, not 1 traded day.
    dates = ["2025-07-01", "2025-07-02"]
    trades = pd.DataFrame([_trade("2025-07-01", "ML", "frozen", 20, None, 1, 2, +10.0)])
    elig = _make_elig(dates, ml=True, sess=False)
    cfg = [("ML", "frozen", "20", "NONE")]
    s = remediated_summary(trades, elig, cfg, buckets=("monthly",))
    row = s[(s["mode"] == "independent") & (s.bucket == "2025-07")].iloc[0]
    assert row["days_in_denom"] == 2
    assert abs(row["net_per_day"] - 5.0) < 1e-3


def test_eligibility_excludes_non_eligible_dates():
    # ML trade on date NOT in ML_tradeable eligibility -> excluded from totals.
    dates = ["2025-07-01"]
    trades = pd.DataFrame([
        _trade("2025-07-01", "ML", "frozen", 20, None, 1, 2, +5.0),
        _trade("2025-07-02", "ML", "frozen", 20, None, 3, 4, +99.0),  # 07-02 not in elig
    ])
    elig = _make_elig(dates, ml=True, sess=False)   # only 07-01 eligible
    cfg = [("ML", "frozen", "20", "NONE")]
    s = remediated_summary(trades, elig, cfg, buckets=("all",))
    row = s[(s["mode"] == "independent") & (s.bucket == "all")].iloc[0]
    assert row["trades"] == 1
    assert abs(row["net"] - 5.0) < 1e-6


def test_days_ge_100_counts_eligible_daily_sums_only():
    dates = ["2025-07-01", "2025-07-02", "2025-07-03"]
    trades = pd.DataFrame([
        _trade("2025-07-01", "ML", "frozen", 20, None, 1, 2, +120.0),  # big day
        _trade("2025-07-02", "ML", "frozen", 20, None, 3, 4, +3.0),
    ])
    elig = _make_elig(dates, ml=True, sess=False)
    cfg = [("ML", "frozen", "20", "NONE")]
    s = remediated_summary(trades, elig, cfg, buckets=("all",))
    row = s[(s["mode"] == "independent") & (s.bucket == "all")].iloc[0]
    assert row["days_ge_100"] == 1


def test_signal_before_previous_exit_blocks_even_if_fill_after():
    a = _trade("2025-07-01", "ML", "frozen", 20, None, 10, 20, 5)
    b = _trade("2025-07-01", "ML", "frozen", 20, None, 21, 30, 99)
    b["signal_ns"] = 19
    s = remediated_summary(pd.DataFrame([a,b]), _make_elig(["2025-07-01"]), [("ML","frozen","20","NONE")], buckets=("all",))
    assert s.loc[s["mode"]=="one_position","net"].iloc[0] == 5
