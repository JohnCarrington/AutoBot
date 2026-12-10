"""
Classify each UTC calendar day in cache/validation.csv:

  FRAGMENT     ticks  <  20_000 (tiny slice; typically Sunday evening or
                                 US-holiday half-day)
  PARTIAL      20_000 <= ticks < 60_000 (holiday / shortened day /
                                         low-volatility weekend edges)
  COMPLETE     ticks >= 60_000 AND the tick stream spans ≥ 20 UTC hours

The first-tick-of-day's weekday tagging handles the classic Sunday-fragment
case where the FX week opens mid-day. UTC hour-span is computed from the
first and last tick times.

Writes:
  results/session_classes.csv  columns: date, year, ticks, hour_span,
                                        weekday_first_tick, session_class
"""
from __future__ import annotations
from pathlib import Path
import pandas as pd
import pyarrow.parquet as pq

CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")


def main() -> int:
    rows = []
    for p in sorted(CACHE_DIR.rglob("*.parquet")):
        t = pq.read_table(p, columns=["ts_utc"])
        ts = pd.to_datetime(t["ts_utc"].to_numpy())
        if len(ts) < 2:
            continue
        hour_span = (ts[-1] - ts[0]).total_seconds() / 3600
        wd_first = ts[0].weekday()
        n = len(ts)
        if n < 20_000:
            cls = "FRAGMENT"
        elif n < 60_000 or hour_span < 20:
            cls = "PARTIAL"
        else:
            cls = "COMPLETE"
        rows.append({
            "date": p.stem,
            "year": p.stem[:4],
            "ticks": int(n),
            "hour_span": round(float(hour_span), 2),
            "weekday_first_tick": int(wd_first),
            "session_class": cls,
        })
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "session_classes.csv", index=False)
    print(df.groupby(["year", "session_class"]).size().unstack(fill_value=0))
    print("\nSunday-fragment days (weekday=6 and FRAGMENT):")
    print(df[(df["weekday_first_tick"] == 6) & (df["session_class"] == "FRAGMENT")].shape[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
