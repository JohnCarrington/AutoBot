"""Build the directional-label training dataset.

For each sampled (date, tick) in the training universe, extract the existing
37-feature vector (event_sequence.extract_features_at) and compute the FORWARD
directional outcome across horizons {10, 20, 30, 40, 60} pips over the next
60 minutes of ticks. Also record forward max adverse excursion (MAE) in each
direction for leg-magnitude analysis.

Labels per horizon X:
  +1   if forward price reaches entry+X pips BEFORE entry-X pips
  -1   if forward price reaches entry-X pips BEFORE entry+X pips
   0   if neither threshold is reached within the 60-min horizon (consolidation)

This encodes BOTH directional moves AND consolidation (0-label) in a single
multinomial target per horizon. False starts are naturally included: a tick
where the current trend reverses before the X move completes gets labelled
opposite to the ambient direction.

Chronological split (no overlap with the 10 research days):
  TRAIN     2024-01-02 to 2025-02-28   (14 months)
  VAL       2025-03-01 to 2025-06-30   (4 months)
  TEST      the 10 research days (used only for recognition & trading eval)

Weekend and holiday dates with fewer than 20_000 ticks are dropped.
Weekends naturally absent from the cache.

Sampling: every 5 minutes inside the UK session window (07:00–19:00 UTC),
skipping the first 100 ticks after session start (feature warmup).

Writes:
  results/train_dataset.parquet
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

CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
RESULTS = HERE.parent / "results"

TRAIN_START = "2024-01-02"
TRAIN_END   = "2025-02-28"
VAL_START   = "2025-03-01"
VAL_END     = "2025-06-30"

SESSION_START_UTC_H = 7
SESSION_END_UTC_H   = 19

SAMPLE_INTERVAL_S = 5 * 60   # 5 minutes
HORIZONS_PIP      = (10, 20, 30, 40, 60)
HORIZON_MINUTES   = 60       # look forward 60 min for each sample


def load_cache(date: str):
    year = date[:4]
    p = CACHE_DIR / year / f"{date}.parquet"
    if not p.exists(): return None, None, None
    t = pq.read_table(p, columns=["ts_utc", "bid", "ask"])
    if t.num_rows < 20_000: return None, None, None
    ts = t["ts_utc"].to_numpy().astype("datetime64[ns]").astype(np.int64)
    bid = t["bid"].to_numpy().astype(np.float64)
    ask = t["ask"].to_numpy().astype(np.float64)
    return ts, bid, ask


def forward_labels(bid: np.ndarray, ts: np.ndarray, i: int,
                   horizons_pip: tuple[int, ...] = HORIZONS_PIP,
                   horizon_min: int = HORIZON_MINUTES) -> dict:
    """Compute +1/−1/0 labels for each horizon-pip at feature-tick i."""
    end_ns = int(ts[i]) + horizon_min * 60 * NS
    j = int(np.searchsorted(ts, end_ns, side="left"))
    if j <= i + 1: return {}
    sub = bid[i:j]
    start_px = float(bid[i])
    # Running max_up and max_down with first-touch index
    up = (sub - start_px) / PIP
    down = (start_px - sub) / PIP
    out = {}
    out["mfe_pip"] = round(float(up.max()), 2)
    out["mae_pip"] = round(float(down.max()), 2)
    for X in horizons_pip:
        up_idx = np.argmax(up >= X) if (up >= X).any() else -1
        dn_idx = np.argmax(down >= X) if (down >= X).any() else -1
        if up_idx == -1 and dn_idx == -1:
            out[f"y_{X}p"] = 0
            out[f"lead_{X}p_s"] = None
        elif dn_idx == -1 or (up_idx != -1 and up_idx < dn_idx):
            out[f"y_{X}p"] = +1
            out[f"lead_{X}p_s"] = round(float(ts[i + up_idx] - ts[i]) / NS, 1)
        else:
            out[f"y_{X}p"] = -1
            out[f"lead_{X}p_s"] = round(float(ts[i + dn_idx] - ts[i]) / NS, 1)
    return out


def iter_sample_ticks(ts: np.ndarray, date: str,
                       sample_interval_s: int = SAMPLE_INTERVAL_S):
    """Yield tick indices sampled every sample_interval_s inside the UK session window."""
    s_ns = int(pd.Timestamp(f"{date} {SESSION_START_UTC_H:02d}:00", tz="UTC").value)
    e_ns = int(pd.Timestamp(f"{date} {SESSION_END_UTC_H:02d}:00", tz="UTC").value)
    sess_i = int(np.searchsorted(ts, s_ns, side="left"))
    end_i = int(np.searchsorted(ts, e_ns, side="left"))
    if sess_i >= end_i: return
    # Warmup: 100 ticks past session start
    start = sess_i + 100
    # Sample every SAMPLE_INTERVAL_S seconds using time, not ticks.
    step_ns = sample_interval_s * NS
    tick_target_ns = int(ts[start])
    while tick_target_ns <= int(ts[end_i - 1]):
        i = int(np.searchsorted(ts, tick_target_ns, side="left"))
        if i >= end_i: break
        yield i, tick_target_ns
        tick_target_ns += step_ns


def session_label(ts_ns: int) -> str:
    """Assign London or NY session label for later analysis."""
    uk = pd.Timestamp(ts_ns, unit="ns", tz="UTC").tz_convert("Europe/London")
    h = uk.hour
    if 7 <= h < 13: return "London"
    if 13 <= h < 20: return "NewYork"
    return "Other"


def build_set(dates: list[str], split_name: str) -> pd.DataFrame:
    rows = []
    for di, d in enumerate(dates):
        ts, bid, ask = load_cache(d)
        if ts is None: continue
        for i, target_ns in iter_sample_ticks(ts, d):
            try:
                feat = extract_features_at(bid, ask, ts, i, SESSION_START_UTC_H)
            except Exception:
                continue
            if np.isnan(feat).any(): continue
            labels = forward_labels(bid, ts, i)
            if not labels: continue
            row = {"split": split_name, "date": d, "sess": session_label(int(ts[i])),
                   "ts_ns": int(ts[i])}
            for j, v in enumerate(feat):
                row[FEATURE_NAMES[j]] = float(v)
            row.update(labels)
            rows.append(row)
        if (di + 1) % 25 == 0:
            print(f"  [{split_name}] [{di+1}/{len(dates)}] {d}  samples_so_far={len(rows)}",
                  flush=True)
    return pd.DataFrame(rows)


def list_dates(start: str, end: str, exclude: set) -> list[str]:
    out = []
    for year_dir in sorted(CACHE_DIR.iterdir()):
        if not year_dir.is_dir(): continue
        for p in sorted(year_dir.iterdir()):
            if p.suffix != ".parquet": continue
            d = p.stem
            if d < start or d > end: continue
            if d in exclude: continue
            out.append(d)
    return out


def main():
    excluded = set(TEN_DAYS)
    train_dates = list_dates(TRAIN_START, TRAIN_END, excluded)
    val_dates = list_dates(VAL_START, VAL_END, excluded)
    print(f"TRAIN: {len(train_dates)} dates {TRAIN_START}..{TRAIN_END}")
    print(f"VAL:   {len(val_dates)} dates {VAL_START}..{VAL_END}")
    print(f"Excluded: {len(excluded)} research days")

    train_df = build_set(train_dates, "train")
    val_df = build_set(val_dates, "val")
    df = pd.concat([train_df, val_df], ignore_index=True)
    out = RESULTS / "train_dataset.parquet"
    df.to_parquet(out, compression="zstd")
    print(f"\nWrote {out}: {len(df)} rows ({len(train_df)} train, {len(val_df)} val)")

    # Label distribution
    print("\nLabel distribution per horizon (train only):")
    for X in HORIZONS_PIP:
        col = f"y_{X}p"
        print(f"  {col:8s}: " + " / ".join(
            f"{k}={int((train_df[col] == k).sum())}" for k in (-1, 0, +1)))


if __name__ == "__main__":
    main()
