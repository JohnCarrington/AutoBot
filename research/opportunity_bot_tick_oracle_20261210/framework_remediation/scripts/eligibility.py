"""Coverage-based trading-day eligibility (area 4).

Replaces the arbitrary 20k / 60k-tick thresholds in src/session_classify.py with
per-checkpoint window coverage. Every valid historical session is included.

For each UTC date `d` and each checkpoint, "covered" means the cache contains a tick
within `TICK_PROXIMITY_SEC` (default 60 s) of every 5-minute grid point in the
checkpoint's analysis window AND within the checkpoint's deadline window. Analysis
windows come from session_signals() in v2/simple_profit_capture.py.

Checkpoint definitions (UK local time; pandas handles DST via Europe/London):
  06_grind     analyse 04-06;        hold 06->10;  requires grid at 04:00..06:00 inclusive
  10_london    analyse 08-10;        hold 10->14;  grid 08:00..10:00
  14_new_york  analyse 13-14;        hold 14->16;  grid 13:00..14:00
  16_reversal  analyse 14-16;        hold 16->20;  grid 14:00..16:00
  ML           N/A (ML fires live across the UK session); eligible if cache spans
               07:00 UTC session start to ~18:00 UTC (last cooldown-cleared fire time)
               — captured below as "ML_tradeable".

A day may be eligible for some checkpoints but not others. For aggregation we report
a per-checkpoint count of eligible days plus a combined "any checkpoint" count.

Public API:
  compute_eligibility(window_start, window_end) -> pd.DataFrame
     columns: date, ML_tradeable, 06_grind, 10_london, 14_new_york, 16_reversal,
              any_session, any_checkpoint, excluded_reasons

No arbitrary tick-count thresholds. The only exclusions are:
  - UTC dates with fewer than 3 ticks in the cache (empty file).
  - Days where none of the checkpoints has a fully covered analysis window.
"""
from __future__ import annotations
from pathlib import Path
from typing import Iterable
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")
NS = 1_000_000_000
TICK_PROXIMITY_NS = 60 * NS

# Checkpoint grids in UK local time (hour, minute) — matches session_signals().
# "analyse_start, analyse_end" in UK local hours; "exit_end" is the deadline for the trade.
CHECKPOINTS = {
    "06_grind":    {"analyse": (4,  0,  6,  0), "exit": (10, 0)},
    "10_london":   {"analyse": (8,  0,  10, 0), "exit": (14, 0)},
    "14_new_york": {"analyse": (13, 0,  14, 0), "exit": (16, 0)},
    "16_reversal": {"analyse": (14, 0,  16, 0), "exit": (20, 0)},
}

# ML tradeable window: session start (07:00 UTC) through 18:00 UTC. After 18 UTC, the
# 4-hour horizon routinely crosses the UTC day boundary which the cache cannot span.
ML_START_UTC_H = 7
ML_LAST_FIRE_UTC_H = 18


def _stamp_uk(date: str, h: int, m: int = 0) -> int:
    return int(pd.Timestamp(f"{date} {h:02d}:{m:02d}", tz="Europe/London").value)


def _stamp_utc(date: str, h: int, m: int = 0) -> int:
    return int(pd.Timestamp(f"{date} {h:02d}:{m:02d}", tz="UTC").value)


def _grid_covered(ts: np.ndarray, start_ns: int, end_ns: int, step_ns: int = 300 * NS) -> bool:
    """True iff every 5-min grid point in [start_ns, end_ns] has a tick within TICK_PROXIMITY_NS."""
    if len(ts) == 0 or ts[0] > end_ns or ts[-1] < start_ns:
        return False
    grid = np.arange(start_ns, end_ns + 1, step_ns, dtype=np.int64)
    ix = np.searchsorted(ts, grid, side="right") - 1
    if np.any(ix < 0):
        return False
    gaps = grid - ts[ix]
    return bool(np.all(gaps <= TICK_PROXIMITY_NS))


def _single_tick_covered(ts: np.ndarray, target_ns: int) -> bool:
    """True iff a tick lies within TICK_PROXIMITY_NS of target_ns (either side)."""
    if len(ts) == 0:
        return False
    i = int(np.searchsorted(ts, target_ns, side="left"))
    best = NS * 10**9
    if i < len(ts):
        best = min(best, int(ts[i] - target_ns))
    if i > 0:
        best = min(best, int(target_ns - ts[i-1]))
    return best <= TICK_PROXIMITY_NS


def _load_ts(date: str) -> np.ndarray | None:
    year = date[:4]
    p = CACHE_DIR / year / f"{date}.parquet"
    if not p.exists():
        return None
    t = pq.read_table(p, columns=["ts_utc"])
    arr = t["ts_utc"].to_numpy().astype("datetime64[ns]").astype(np.int64)
    return arr if len(arr) >= 3 else None


def eligibility_for_date(date: str, ts: np.ndarray) -> dict:
    out: dict = {"date": date, "ticks": int(len(ts))}
    reasons: list[str] = []

    # Session-checkpoint eligibility: analysis window covered + entry-time tick + deadline tick.
    for name, spec in CHECKPOINTS.items():
        aH, aM, bH, bM = spec["analyse"]
        eH, eM = spec["exit"]
        start_ns = _stamp_uk(date, aH, aM)
        end_ns = _stamp_uk(date, bH, bM)
        exit_ns = _stamp_uk(date, eH, eM)
        covered = _grid_covered(ts, start_ns, exit_ns)
        entry_tick = _single_tick_covered(ts, end_ns)
        has_exit_ticks = _single_tick_covered(ts, exit_ns)
        out[name] = bool(covered and entry_tick and has_exit_ticks)
        if not covered:
            reasons.append(f"{name}: analysis or holding window not covered")
        elif not entry_tick:
            reasons.append(f"{name}: no entry tick within 60s of {bH:02d}:{bM:02d} UK")
        elif not has_exit_ticks:
            reasons.append(f"{name}: no exit tick within 60s of {eH:02d}:{eM:02d} UK")

    # ML tradeable: session-start tick + late-fire deadline tick.
    ml_start_ns = _stamp_utc(date, ML_START_UTC_H)
    ml_last_ns = _stamp_utc(date, ML_LAST_FIRE_UTC_H)
    has_session_start = _single_tick_covered(ts, ml_start_ns)
    has_late_fire = _single_tick_covered(ts, ml_last_ns)
    ml_eligible = has_session_start and has_late_fire and _grid_covered(ts, ml_start_ns, ml_last_ns)
    out["ML_tradeable"] = bool(ml_eligible)
    if not ml_eligible:
        if not _grid_covered(ts, ml_start_ns, ml_last_ns): reasons.append("ML: internal coverage gap")
        if not has_session_start: reasons.append("ML: no session-start tick at 07:00 UTC")
        if not has_late_fire: reasons.append("ML: no late-fire tick at 18:00 UTC")

    out["any_session"] = any(out[k] for k in CHECKPOINTS)
    out["any_checkpoint"] = out["any_session"] or out["ML_tradeable"]
    out["excluded_reasons"] = "; ".join(reasons) if reasons else ""
    return out


def compute_eligibility(window_start: str, window_end: str) -> pd.DataFrame:
    rows: list[dict] = []
    for p in sorted(CACHE_DIR.rglob("*.parquet")):
        date = p.stem
        if date < window_start or date > window_end:
            continue
        ts = _load_ts(date)
        if ts is None:
            rows.append({"date": date, "ticks": 0, "ML_tradeable": False, "any_session": False,
                         "any_checkpoint": False,
                         **{k: False for k in CHECKPOINTS},
                         "excluded_reasons": "fewer than 3 ticks"})
            continue
        rows.append(eligibility_for_date(date, ts))
    return pd.DataFrame(rows)


def main():
    df = compute_eligibility("2025-07-01", "2026-03-31")
    out_path = RESULTS / "eligibility_2025_07_01_2026_03_31.csv"
    df.to_csv(out_path, index=False)
    print(f"Days scanned: {len(df)}")
    print(f"Any checkpoint eligible: {int(df.any_checkpoint.sum())}")
    print(f"Any session eligible:    {int(df.any_session.sum())}")
    print(f"ML tradeable:            {int(df.ML_tradeable.sum())}")
    for k in CHECKPOINTS:
        print(f"  {k:12s}: {int(df[k].sum())} days")
    print(f"Days with any exclusion reason: {int((df.excluded_reasons != '').sum())}")
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
