"""
Stream the 3 yearly GBPUSD tick CSVs, apply the documented TZ corrections
(tz.py rule), exclude the corrupted 2026-04 tail, and cache as per-day
parquet keyed by TRUE-UTC calendar date.

Memory budget: <2 GB resident. Reads 2M-row chunks, flushes a day's buffer
to parquet once the stream has advanced past that day.

Writes:
  /mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc/YYYY/YYYY-MM-DD.parquet
  /mnt/volume_lon1_1778405456698/opportunity_bot/cache/validation.csv

TZ rule (verified in reports-public/2026-09-28_bb_pierce_rsi/tz.py):
  2024 all year:            +5h (EST, no DST)
  2025 all year:            +5h (EST, no DST)
  2026-01-01 .. 2026-03-07: 0h (labels already UTC)
  2026-03-08 .. end:        +5h
  Rows whose TRUE-UTC >= 2026-04-01 are corrupted (2-dp) and dropped.
"""
from __future__ import annotations
import datetime as dt
import gc
import os
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

SRC_DIR = Path("/mnt/volume_lon1_1778405456698/ticks")
OUT_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
VAL_PATH = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/validation.csv")
GARBAGE_UTC = pd.Timestamp("2026-04-01 00:00:00")  # drop >= this (true-UTC)

CHUNK = 2_000_000


def shift_hours(df: pd.DataFrame, year: int) -> pd.DataFrame:
    """Add a 'ts_utc' column (pandas Timestamp, tz-naive but semantically UTC)."""
    naive = df["timestamp"]
    if year in (2024, 2025):
        df["ts_utc"] = naive + pd.Timedelta(hours=5)
    elif year == 2026:
        mask_pre = naive < pd.Timestamp("2026-03-08")
        shifted = naive.copy()
        shifted.loc[~mask_pre] = naive.loc[~mask_pre] + pd.Timedelta(hours=5)
        df["ts_utc"] = shifted
    else:
        raise ValueError(year)
    return df


def flush_day(date: dt.date, frames: List[pd.DataFrame]) -> dict:
    """Concatenate buffered frames for a date, write parquet, return validation row."""
    full = pd.concat(frames, ignore_index=True, copy=False)
    full.sort_values("ts_utc", kind="mergesort", inplace=True, ignore_index=True)
    year_dir = OUT_DIR / str(date.year)
    year_dir.mkdir(parents=True, exist_ok=True)
    out_path = year_dir / f"{date.isoformat()}.parquet"
    # Schema: ts_utc (datetime64[ms]), bid, ask, mid float32 (4-dp pip precision is ample)
    full["ts_utc"] = pd.to_datetime(full["ts_utc"]).astype("datetime64[ms]")
    for c in ("bid", "ask", "mid"):
        full[c] = full[c].astype("float32")
    table = pa.Table.from_pandas(full, preserve_index=False)
    pq.write_table(table, out_path, compression="zstd", compression_level=3)
    row = {
        "date": date.isoformat(),
        "year": date.year,
        "rows": len(full),
        "first_ts": full["ts_utc"].iloc[0],
        "last_ts":  full["ts_utc"].iloc[-1],
        "bid_min": float(full["bid"].min()),
        "bid_max": float(full["bid"].max()),
        "ask_min": float(full["ask"].min()),
        "ask_max": float(full["ask"].max()),
        "spread_pip_mean": float((full["ask"] - full["bid"]).mean() * 10000),
        "spread_pip_min":  float((full["ask"] - full["bid"]).min()  * 10000),
        "spread_pip_max":  float((full["ask"] - full["bid"]).max()  * 10000),
        "bid_gt_ask_rows": int(((full["bid"] > full["ask"])).sum()),
    }
    return row


def process_year(year: int, validations: list) -> None:
    src = SRC_DIR / f"GBPUSD_ticks_{year}.csv"
    print(f"[{year}] scanning {src} ({src.stat().st_size:,} bytes)", flush=True)
    buffers: Dict[dt.date, List[pd.DataFrame]] = {}
    last_flush_date: dt.date | None = None
    rows_total = 0
    rows_dropped = 0
    rows_inverted = 0
    iterator = pd.read_csv(
        src,
        usecols=["timestamp", "bid", "ask", "mid"],
        parse_dates=["timestamp"],
        chunksize=CHUNK,
        engine="c",
    )
    for ci, chunk in enumerate(iterator):
        chunk = shift_hours(chunk, year)
        # Drop corrupted 2026-04-01+
        pre = len(chunk)
        chunk = chunk.loc[chunk["ts_utc"] < GARBAGE_UTC]
        rows_dropped += pre - len(chunk)
        if chunk.empty:
            continue
        # Count inverted ticks (should be ~0; IG bid<=ask always)
        rows_inverted += int((chunk["bid"] > chunk["ask"]).sum())
        rows_total += len(chunk)
        # Group by true-UTC date
        chunk["utc_date"] = chunk["ts_utc"].dt.date
        for d, sub in chunk.groupby("utc_date", sort=True):
            buffers.setdefault(d, []).append(sub[["ts_utc", "bid", "ask", "mid"]])
        # Flush any date whose highest observed is far behind current chunk max
        cur_max = chunk["ts_utc"].max().date()
        for d in sorted(buffers):
            if d < cur_max:  # date fully observed
                row = flush_day(d, buffers.pop(d))
                validations.append(row)
                last_flush_date = d
        if (ci + 1) % 5 == 0:
            print(f"[{year}] chunks={ci+1} rows={rows_total:,} days_in_buffer={len(buffers)}", flush=True)
        gc.collect()
    # Flush remainders (the last day of the year won't be flushed until here)
    for d in sorted(buffers):
        row = flush_day(d, buffers.pop(d))
        validations.append(row)
    print(f"[{year}] done rows={rows_total:,} dropped_corrupt={rows_dropped:,} bid_gt_ask_rows={rows_inverted}", flush=True)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    VAL_PATH.parent.mkdir(parents=True, exist_ok=True)
    validations: list = []
    for yr in (2024, 2025, 2026):
        process_year(yr, validations)
    pd.DataFrame(validations).to_csv(VAL_PATH, index=False)
    print(f"wrote {VAL_PATH} with {len(validations)} rows")


if __name__ == "__main__":
    main()
