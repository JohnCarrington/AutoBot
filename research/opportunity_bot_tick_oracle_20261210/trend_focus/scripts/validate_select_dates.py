"""Select 20 validation dates deterministically BEFORE running any
evaluation.

Rules:
  - All candidate dates come from the tick cache (2024-01-01 .. 2026-03-31)
  - Day must have >= 20k ticks (same floor as dataset builder)
  - Exclude the 10 dates used for development (TEN_DAYS)
  - Exclude dates adjacent to those 10 (±1 day) to avoid any spillover
  - Random sample 20 dates with a FIXED SEED that cannot be post-hoc
    altered — the seed is derived from the frozen portfolio commit hash
    (0e4192f -> int 0x0e4192f = 14,815,023).  Documented here and in the
    report; this is pre-registration.

Writes: results/validation_dates.txt  (one date per line, sorted)
"""
from __future__ import annotations
import sys
from pathlib import Path
import random
from datetime import datetime, timedelta

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "experiments_v2" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "v2"))

from common_10d import TEN_DAYS
import pyarrow.parquet as pq

CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
MIN_TICKS = 20_000

# Seed from the frozen commit hash 0e4192f
SEED = int("0e4192f", 16)   # 14,815,023
N_DATES = 20


def main():
    # Collect all candidate dates
    cand = []
    for year_dir in sorted(CACHE_DIR.iterdir()):
        if not year_dir.is_dir(): continue
        for p in sorted(year_dir.iterdir()):
            if p.suffix != ".parquet": continue
            d = p.stem   # YYYY-MM-DD
            # Quick tick-count check
            try:
                md = pq.read_metadata(p)
                if md.num_rows < MIN_TICKS: continue
            except Exception:
                continue
            cand.append(d)

    # Exclude the 10 development dates AND ±1 day each
    exclude = set(TEN_DAYS)
    for d in TEN_DAYS:
        dt = datetime.strptime(d, "%Y-%m-%d")
        exclude.add((dt - timedelta(days=1)).strftime("%Y-%m-%d"))
        exclude.add((dt + timedelta(days=1)).strftime("%Y-%m-%d"))

    pool = sorted([d for d in cand if d not in exclude])
    print(f"Candidate dates with >= {MIN_TICKS} ticks: {len(cand)}")
    print(f"Excluded (10 dev dates + ±1 day each): {sum(1 for d in cand if d in exclude)}")
    print(f"Validation pool: {len(pool)}")

    # Seeded random sample
    rng = random.Random(SEED)
    selected = sorted(rng.sample(pool, N_DATES))

    print(f"\nSeed: 0x0e4192f ({SEED})  — derived from frozen portfolio commit 0e4192f")
    print(f"Selected {N_DATES} validation dates:")
    for d in selected:
        print(f"  {d}")

    # Write
    out = HERE.parent / "results" / "validation_dates.txt"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(selected) + "\n")
    print(f"\nWrote {out}")


if __name__ == "__main__":
    main()
