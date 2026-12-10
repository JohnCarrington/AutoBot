"""Build the directional-label training dataset with the EXTENDED feature set.

This is the sibling of build_directional_dataset.py but uses the 37 existing
features PLUS the 19 trend-state / higher-timeframe features defined in
features_v2.V2_FEATURE_NAMES. Total: 56 features.

Labels and sampling are identical to the v1 script so results are directly
comparable.

Writes:
  results/train_dataset_v2.parquet
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "experiments_v2" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "v2"))

from common_10d import TEN_DAYS
from common import load_day, PIP, NS
from event_sequence import extract_features_at, FEATURE_NAMES
from features_v2 import extract_v2_features_at, V2_FEATURE_NAMES
from build_directional_dataset import (
    load_cache, forward_labels, iter_sample_ticks, session_label,
    list_dates, TRAIN_START, TRAIN_END, VAL_START, VAL_END,
    SESSION_START_UTC_H, HORIZONS_PIP,
)

CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
RESULTS = HERE.parent / "results"

ALL_FEATURE_NAMES = list(FEATURE_NAMES) + list(V2_FEATURE_NAMES)


def build_set(dates: list[str], split_name: str) -> pd.DataFrame:
    rows = []
    for di, d in enumerate(dates):
        ts, bid, ask = load_cache(d)
        if ts is None: continue
        for i, target_ns in iter_sample_ticks(ts, d):
            try:
                feat_a = extract_features_at(bid, ask, ts, i, SESSION_START_UTC_H)
                feat_b = extract_v2_features_at(bid, ts, i, SESSION_START_UTC_H)
            except Exception:
                continue
            if np.isnan(feat_a).any() or np.isnan(feat_b).any(): continue
            labels = forward_labels(bid, ts, i)
            if not labels: continue
            row = {"split": split_name, "date": d,
                   "sess": session_label(int(ts[i])),
                   "ts_ns": int(ts[i])}
            for j, v in enumerate(feat_a):
                row[FEATURE_NAMES[j]] = float(v)
            for j, v in enumerate(feat_b):
                row[V2_FEATURE_NAMES[j]] = float(v)
            row.update(labels)
            rows.append(row)
        if (di + 1) % 25 == 0:
            print(f"  [{split_name}] [{di+1}/{len(dates)}] {d}  samples_so_far={len(rows)}",
                  flush=True)
    return pd.DataFrame(rows)


def main():
    excluded = set(TEN_DAYS)
    train_dates = list_dates(TRAIN_START, TRAIN_END, excluded)
    val_dates = list_dates(VAL_START, VAL_END, excluded)
    print(f"TRAIN: {len(train_dates)} dates {TRAIN_START}..{TRAIN_END}")
    print(f"VAL:   {len(val_dates)} dates {VAL_START}..{VAL_END}")
    print(f"Excluded: {len(excluded)} research days")
    # Hard assertion
    for d in TEN_DAYS:
        assert d not in train_dates
        assert d not in val_dates

    train_df = build_set(train_dates, "train")
    val_df = build_set(val_dates, "val")
    df = pd.concat([train_df, val_df], ignore_index=True)
    out = RESULTS / "train_dataset_v2.parquet"
    df.to_parquet(out, compression="zstd")
    print(f"\nWrote {out}: {len(df)} rows ({len(train_df)} train, {len(val_df)} val)")

    # Label distribution
    print("\nLabel distribution per horizon (train only):")
    for X in HORIZONS_PIP:
        col = f"y_{X}p"
        print(f"  {col:8s}: " + " / ".join(
            f"{k}={int((train_df[col] == k).sum())}" for k in (-1, 0, +1)))

    # Spot-check that v2 cols are populated
    print("\nV2 feature summary (train):")
    for c in V2_FEATURE_NAMES[:5]:
        s = train_df[c].describe()
        print(f"  {c:30s}  mean={s['mean']:+.3f}  std={s['std']:.3f}  "
              f"min={s['min']:+.2f}  max={s['max']:+.2f}")


if __name__ == "__main__":
    main()
