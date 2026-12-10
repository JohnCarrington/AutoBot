"""Validate the correct-interval-scheduling bar-level oracle against the
Python reference-A on tick-level random fuzz (using each tick as its own
"bar" so the implementation is comparable).
"""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from oracle_correct import bar_oracle_pnl, PIP
from validate_oracle import ref_a_unlimited, random_tick_seq

RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")


def dp_from_ticks(bid, ask, min_hold_ns, min_move, ts=None):
    """Treat each tick as its own 1-tick-wide 'bar' so bar_oracle_pnl can be
    tested directly against the tick-level reference-A."""
    n = len(bid)
    if ts is None:
        bar_start = np.arange(n, dtype=np.int64) * 1_000_000_000
    else:
        bar_start = ts.astype(np.int64)
    bar_end = bar_start.copy()
    # Each 'bar' has lo==hi==open==close == the single tick's bid/ask
    px_u, n_u = bar_oracle_pnl(bar_start, bar_end,
                               bid.astype(np.float64), bid.astype(np.float64),
                               ask.astype(np.float64), ask.astype(np.float64),
                               bid.astype(np.float64), bid.astype(np.float64),
                               ask.astype(np.float64), ask.astype(np.float64),
                               np.int64(min_hold_ns), float(min_move), True)
    return px_u, n_u


def main() -> int:
    total = fails = 0
    msgs = []
    # Deterministic
    bid = np.array([1.2500, 1.2502, 1.2498, 1.2504, 1.2496, 1.2510], dtype=np.float64)
    ask = bid + 1.5 * PIP
    for mm_pips in (0.0, 1.0, 3.0):
        for hold_s in (0, 3, 10):
            n = len(bid)
            ts = np.arange(n, dtype=np.int64) * 1_000_000_000
            dp_px, dp_n = dp_from_ticks(bid, ask, hold_s * 1_000_000_000, mm_pips * PIP, ts)
            r_px, r_n = ref_a_unlimited(bid, ask, mm_pips * PIP, ts if hold_s else None, hold_s * 1_000_000_000)
            total += 1
            if abs(dp_px - r_px) > 1e-9:
                fails += 1
                msgs.append(f"  deterministic mm={mm_pips} hold={hold_s}s: dp={dp_px} ref={r_px}")
    # Random fuzz
    for size in (5, 8, 11, 14):
        for mm_pips in (0.0, 1.0):
            for hold_s in (0, 5):
                for seed in range(50):
                    bid, ask = random_tick_seq(size, np.random.default_rng(seed * 101 + size))
                    ts = np.arange(size, dtype=np.int64) * 1_000_000_000
                    dp_px, dp_n = dp_from_ticks(bid, ask, hold_s * 1_000_000_000, mm_pips * PIP, ts)
                    r_px, r_n = ref_a_unlimited(bid, ask, mm_pips * PIP,
                                                ts if hold_s else None,
                                                hold_s * 1_000_000_000)
                    total += 1
                    if abs(dp_px - r_px) > 1e-9:
                        fails += 1
                        msgs.append(f"  fuzz N={size} mm={mm_pips} hold={hold_s}s seed={seed}: dp={dp_px:.9f} ref={r_px:.9f}")
    print(f"TOTAL: {total - fails}/{total} tests passed, {fails} failed")
    for m in msgs[:20]:
        print(m)
    (RESULTS / "oracle_correct_validation.txt").write_text(
        f"{total - fails}/{total} tests passed, {fails} failed\n" +
        "\n".join(msgs[:200]))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
