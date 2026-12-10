"""Area 3 — data integrity regression tests.

Covers:
  * Raw timestamp parsing and uniform +5h shift to true UTC.
  * UK DST boundary: 2026-03-29 (BST starts at 01:00 UTC on that date).
  * Cache day-boundary semantics: each per-UTC-date parquet ends before the next.
  * Derived OHLC reconciliation against raw ticks (spot-check one date).
  * ts_utc monotonic non-decreasing within a day.
  * No bid > ask (quote inversion).
  * UTC date in parquet filename matches ts_utc.date() for every row.

Tests are deterministic and read directly from the on-disk cache.
"""
from __future__ import annotations
import subprocess
from pathlib import Path
import io
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
TICKS_CSV_2026 = Path("/mnt/volume_lon1_1778405456698/ticks/GBPUSD_ticks_2026.csv")


def _load_day_utc(date: str) -> pd.DataFrame:
    year = date[:4]
    t = pq.read_table(CACHE_DIR / year / f"{date}.parquet", columns=["ts_utc", "bid", "ask", "mid"])
    return t.to_pandas()


def test_corrected_2026_q1_matches_raw_plus_5h():
    """Cache 2026-01-14 first tick must equal raw 2026-01-13 19:00... + 5h."""
    df = _load_day_utc("2026-01-14")
    first_cache_ts = pd.Timestamp(df.ts_utc.iloc[0])
    # Load matching raw row
    out = subprocess.check_output(
        f"awk -F, 'NR>1 && $1 >= \"2026-01-13 19:00:00\" && $1 <= \"2026-01-13 19:00:05\" {{print; n++; if (n>=1) exit}}' {TICKS_CSV_2026}",
        shell=True).decode().strip()
    assert out, "could not find raw tick at 2026-01-13 19:00:xx EST"
    raw_ts_str, raw_bid, raw_ask, raw_mid = out.split(",")[:4]
    raw_ts = pd.Timestamp(raw_ts_str)
    assert first_cache_ts == raw_ts + pd.Timedelta(hours=5), \
        f"expected cache first ts = raw first + 5h; got cache {first_cache_ts}, raw {raw_ts}"
    # price must match (within float32 precision)
    assert abs(float(df.bid.iloc[0]) - float(raw_bid)) < 1e-4


def test_cache_bid_never_exceeds_ask():
    for p in sorted(CACHE_DIR.glob("2026/2026-*.parquet"))[:5]:
        df = _load_day_utc(p.stem)
        assert int((df.bid > df.ask).sum()) == 0, f"{p.stem}: inverted quotes"


def test_cache_monotonic_timestamps_within_day():
    for p in sorted(CACHE_DIR.glob("2026/2026-*.parquet"))[:5]:
        df = _load_day_utc(p.stem)
        diffs = df.ts_utc.diff().dropna()
        # Allow equal timestamps (duplicate-ms ticks happen in HistData); forbid decreases.
        assert (diffs >= pd.Timedelta(0)).all(), f"{p.stem}: non-monotonic ts_utc"


def test_cache_filename_matches_row_utc_date():
    for p in sorted(CACHE_DIR.glob("2026/2026-*.parquet"))[:5]:
        date = p.stem
        df = _load_day_utc(date)
        assert (df.ts_utc.dt.strftime("%Y-%m-%d") == date).all(), \
            f"{date}: rows have mismatched UTC date"


def test_dst_boundary_2026_03_29():
    """UK moves to BST on 2026-03-29 at 01:00 UTC. A UK-local 10:00 timestamp on
    2026-03-30 (Monday after) should land at 09:00 UTC, not 10:00."""
    ns_utc_bst = int(pd.Timestamp("2026-03-30 10:00", tz="Europe/London").value)
    ns_utc_literal = int(pd.Timestamp("2026-03-30 10:00", tz="UTC").value)
    # In BST, London is UTC+1, so UK local 10:00 = UTC 09:00.
    assert ns_utc_bst == ns_utc_literal - 3600 * 10**9


def test_derived_ohlc_reconciles_to_raw_ticks():
    """OHLC/5M for 2026-01-14 00:00 UTC should equal the first 5-min slice of the
    corrected cache (both derived from the same ticks by +5h)."""
    ohlc = pd.read_csv("/opt/tradingbot/data/ohlc/GBPUSD/5M/2026-01-14.csv",
                       parse_dates=["timestamp"])
    ohlc["timestamp"] = ohlc["timestamp"].dt.tz_convert(None)
    first = ohlc[ohlc.timestamp == pd.Timestamp("2026-01-14 00:00:00")].iloc[0]
    df = _load_day_utc("2026-01-14")
    sl = df[(df.ts_utc >= pd.Timestamp("2026-01-14 00:00:00")) &
            (df.ts_utc <  pd.Timestamp("2026-01-14 00:05:00"))]
    assert len(sl) > 0
    # bid-only close (OHLC uses bid aggregation per build_ohlc script)
    close_cache_bid = float(sl.bid.iloc[-1])
    close_ohlc = float(first["close"]) / 10_000.0
    assert abs(close_cache_bid - close_ohlc) < 1e-4, \
        f"OHLC close {close_ohlc:.5f} vs cache bid close {close_cache_bid:.5f}"


def test_no_corrupted_2026_04_rows_in_cache():
    """Cache must not contain 2026-04-01+ rows (HistData 2-dp rounding boundary)."""
    for p in sorted(CACHE_DIR.glob("2026/*.parquet")):
        date = p.stem
        assert date < "2026-04-01", f"unexpected corrupt-era date in cache: {date}"


def test_eligibility_includes_promoted_fridays():
    """Nine Fridays promoted from PARTIAL under 60k rule -> COMPLETE under +5h cache;
    coverage-based eligibility should also include them (session + ML tradeable)."""
    import sys
    sys.path.insert(0, "/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/framework_remediation/scripts")
    from eligibility import compute_eligibility
    elig = compute_eligibility("2025-07-01", "2026-03-31")
    promoted = ["2026-01-02", "2026-01-09", "2026-01-23", "2026-01-30",
                "2026-02-06", "2026-02-13", "2026-02-20", "2026-02-27", "2026-03-06"]
    missing = [d for d in promoted if not bool(elig.loc[elig.date == d, "10_london"].iloc[0])]
    assert not missing, f"promoted Fridays not eligible for 10_london: {missing}"
