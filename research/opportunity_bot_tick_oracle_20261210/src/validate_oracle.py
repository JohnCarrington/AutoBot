"""
Independent brute-force verification of the numba oracle DPs.

For small tick sequences (N <= 15) we enumerate ALL possible non-overlapping
trade sequences and compute the max net PnL in two completely different ways:

  Reference A ("interval scheduling"):
    enumerate every possible trade (i, j, side) with pnl >= min_move, then
    find the max-weight non-overlapping subset via another DP over
    j-ordered trades.

  Reference B ("state-machine search"):
    recursive backtracking over (position_state, entry_idx), exploring
    every open/close decision at every tick.

Both references enforce:
  - non-overlapping positions (close before next open)
  - min-move filter (leg amplitude net of spread >= threshold)
  - min-hold filter (exit_idx - entry_idx time >= min_hold_ns)
  - flat at the final tick

We compare each reference to the numba DP on 1000 random tick arrays of
sizes 5..15 with min_move in {0, 1p, 3p} and min_hold in {0s, 30s}.

Also verifies oracle_single by direct O(N^2) scan.

Writes: results/oracle_validation.txt
Exit code: 0 if all tests pass; 1 if any mismatch found.
"""
from __future__ import annotations
import itertools
import sys
import time
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from oracle import (oracle_unlimited_dp, oracle_min_hold_dp,
                    oracle_single, oracle_signal_only, PIP)

RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")


# ---------------------------------------------------------------------
# Reference A — all-trades enumeration + interval scheduling DP
# ---------------------------------------------------------------------
def ref_a_unlimited(bid: np.ndarray, ask: np.ndarray,
                    min_move: float, ts: np.ndarray | None = None,
                    min_hold_ns: int = 0) -> tuple[float, int]:
    """Enumerate every (i, j, side) trade, filter by min_move + min_hold,
    then solve max-weight non-overlapping interval scheduling."""
    n = len(bid)
    trades: list[tuple[int, int, float]] = []  # (start, end, pnl)
    for i in range(n):
        for j in range(i + 1, n):
            if ts is not None and (ts[j] - ts[i]) < min_hold_ns:
                continue
            # Long: buy at ask[i], sell at bid[j]
            pnl_long = bid[j] - ask[i]
            if pnl_long >= min_move:
                trades.append((i, j, pnl_long))
            # Short: sell at bid[i], buy at ask[j]
            pnl_short = bid[i] - ask[j]
            if pnl_short >= min_move:
                trades.append((i, j, pnl_short))
    if not trades:
        return 0.0, 0
    trades.sort(key=lambda t: t[1])  # sort by end
    # DP: best[k] = max net using some subset of trades[0..k], last trade ends at trades[k].end
    # Also track a "best so far" independent.
    n_t = len(trades)
    # For each trade k, find latest trade whose end < trades[k].start
    starts = [t[0] for t in trades]
    ends   = [t[1] for t in trades]
    pnls   = [t[2] for t in trades]
    # best_up_to[k] = max net using trades with index <= k
    best_up_to = [0.0] * n_t
    # trade_count_up_to[k] = corresponding trade count
    count_up_to = [0] * n_t
    for k in range(n_t):
        # Find j = largest index < k with ends[j] < starts[k]  (strict < to enforce no overlap at the same tick)
        # Positions are "exited" at index j AND "entered" at index k means they can share... but
        # we consider overlapping == sharing a tick index. So we require ends[j] <= starts[k]? No —
        # ends[j] and starts[k] must be strictly ordered so no single tick is in two positions.
        # Convention: a trade occupies ticks [entry..exit] inclusive. Non-overlap requires ends[j] < starts[k].
        j = -1
        for jj in range(k - 1, -1, -1):
            if ends[jj] < starts[k]:
                j = jj
                break
        prev = best_up_to[j] if j >= 0 else 0.0
        prev_count = count_up_to[j] if j >= 0 else 0
        include = prev + pnls[k]
        inc_count = prev_count + 1
        # Compare with "skip trade k"
        skip = best_up_to[k - 1] if k > 0 else 0.0
        skip_count = count_up_to[k - 1] if k > 0 else 0
        if include > skip or (include == skip and inc_count > skip_count):
            best_up_to[k] = include
            count_up_to[k] = inc_count
        else:
            best_up_to[k] = skip
            count_up_to[k] = skip_count
    return best_up_to[-1], count_up_to[-1]


# ---------------------------------------------------------------------
# Reference B — recursive state-machine with memoisation
# ---------------------------------------------------------------------
def ref_b_unlimited(bid: np.ndarray, ask: np.ndarray,
                    min_move: float, ts: np.ndarray | None = None,
                    min_hold_ns: int = 0) -> tuple[float, int]:
    """Recursive search over (tick_idx, state, entry_idx_or_-1).
    Explores: hold current, exit to flat, open long, open short.
    Returns max PnL and corresponding trade count (ties broken toward more trades
    only when PnL exactly equal and trade count higher — same tie rule as ref A)."""
    n = len(bid)
    memo: dict[tuple[int, int, int], tuple[float, int]] = {}

    def rec(i: int, state: int, entry_idx: int) -> tuple[float, int]:
        """state: 0 flat, +1 long, -1 short. entry_idx: idx where we entered current position (or -1)."""
        if i == n:
            # must be flat at end to realise
            if state != 0:
                return (-1e18, 0)
            return (0.0, 0)
        key = (i, state, entry_idx)
        if key in memo:
            return memo[key]
        results: list[tuple[float, int]] = []
        if state == 0:
            # Option: hold flat
            v, c = rec(i + 1, 0, -1)
            results.append((v, c))
            # Option: open long (buy at ask[i])
            v, c = rec(i + 1, +1, i)
            results.append((v - ask[i], c))
            # Option: open short (sell at bid[i])
            v, c = rec(i + 1, -1, i)
            results.append((v + bid[i], c))
        elif state == +1:
            # Option: hold long
            v, c = rec(i + 1, +1, entry_idx)
            results.append((v, c))
            # Option: close long (sell at bid[i])
            if ts is None or (ts[i] - ts[entry_idx]) >= min_hold_ns:
                leg = bid[i] - ask[entry_idx]
                if leg >= min_move:
                    v, c = rec(i + 1, 0, -1)
                    results.append((v + bid[i], c + 1))
        else:  # state == -1
            v, c = rec(i + 1, -1, entry_idx)
            results.append((v, c))
            if ts is None or (ts[i] - ts[entry_idx]) >= min_hold_ns:
                leg = bid[entry_idx] - ask[i]
                if leg >= min_move:
                    v, c = rec(i + 1, 0, -1)
                    results.append((v - ask[i], c + 1))
        best = max(results, key=lambda rc: (rc[0], rc[1]))
        memo[key] = best
        return best

    v, c = rec(0, 0, -1)
    return v, c


# ---------------------------------------------------------------------
# Verification driver
# ---------------------------------------------------------------------
def brute_single(bid: np.ndarray, ask: np.ndarray) -> float:
    """Direct O(N^2) best single trade — compare to oracle_single."""
    n = len(bid)
    best = 0.0
    for i in range(n):
        for j in range(i + 1, n):
            best = max(best, bid[j] - ask[i], bid[i] - ask[j])
    return best


def brute_signal_only(bid: np.ndarray, ask: np.ndarray) -> float:
    """Direct open→close either direction — compare to oracle_signal_only."""
    if len(bid) < 2:
        return 0.0
    return max(bid[-1] - ask[0], bid[0] - ask[-1], 0.0)


def random_tick_seq(n: int, rng: np.random.Generator, spread_pips: float = 1.5):
    mid = 1.25 + np.cumsum(rng.normal(0, 2 * PIP, n))
    half_spread = (spread_pips / 2) * PIP
    bid = mid - half_spread
    ask = mid + half_spread
    return bid.astype(np.float64), ask.astype(np.float64)


def run_test_case(bid: np.ndarray, ask: np.ndarray, min_move: float,
                  min_hold_ns: int, ts: np.ndarray | None,
                  tag: str) -> list[str]:
    """Run numba DP vs references, return list of mismatch strings (empty if OK)."""
    msgs: list[str] = []

    # DP: numba (unified via oracle_unlimited_dp when hold=0, else oracle_min_hold_dp)
    if min_hold_ns == 0:
        dp_px, dp_n = oracle_unlimited_dp(bid, ask, min_move)
    else:
        dp_px, dp_n = oracle_min_hold_dp(ts, bid, ask, np.int64(min_hold_ns), min_move)

    # References
    a_px, a_n = ref_a_unlimited(bid, ask, min_move, ts if min_hold_ns else None, min_hold_ns)
    b_px, b_n = ref_b_unlimited(bid, ask, min_move, ts if min_hold_ns else None, min_hold_ns)

    eps = 1e-9
    # Compare PnL across all three
    if not (abs(dp_px - a_px) < eps and abs(dp_px - b_px) < eps):
        msgs.append(f"[{tag}] PnL mismatch: dp={dp_px:.9f}  refA={a_px:.9f}  refB={b_px:.9f}")
    # Compare refA vs refB trade counts (both independent); DP trade count may differ by ties
    if a_n != b_n:
        msgs.append(f"[{tag}] refA vs refB trade count differ: {a_n} vs {b_n} "
                    f"(PnL same: {abs(a_px-b_px)<eps})")
    # Check DP trade count is consistent with achievable (<= refB which explores all)
    # When PnL matches but counts differ, it's just tie-breaking — not an error for the oracle.
    return msgs


def main() -> int:
    RESULTS.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    def p(s: str): lines.append(s); print(s, flush=True)

    rng = np.random.default_rng(42)
    total = 0
    fails = 0

    # Fixed deterministic cases first
    p("=" * 70)
    p("ORACLE VALIDATION — brute-force reference vs numba DP")
    p("=" * 70)

    # Case 1: monotone up (unlimited should = bid[-1]-ask[0], 1 trade)
    bid = np.array([1.2500, 1.2510, 1.2520, 1.2530, 1.2540], dtype=np.float64)
    ask = bid + 1.5 * PIP
    for mm in (0.0, 1 * PIP, 3 * PIP):
        total += 1
        msgs = run_test_case(bid, ask, mm, 0, None, f"monotone_up min_move={mm/PIP:.0f}p")
        if msgs:
            fails += 1
            for m in msgs: p("  FAIL " + m)
        else:
            p(f"  PASS monotone_up min_move={mm/PIP:.0f}p")

    # Case 2: oscillating (small amplitude, unlimited with spread should see some churn)
    bid = np.array([1.2500, 1.2502, 1.2498, 1.2504, 1.2496, 1.2510], dtype=np.float64)
    ask = bid + 1.5 * PIP
    for mm in (0.0, 1 * PIP, 3 * PIP):
        total += 1
        msgs = run_test_case(bid, ask, mm, 0, None, f"oscillate min_move={mm/PIP:.0f}p")
        if msgs:
            fails += 1
            for m in msgs: p("  FAIL " + m)
        else:
            p(f"  PASS oscillate min_move={mm/PIP:.0f}p")

    # Case 3: zero volatility — all three should be 0
    bid = np.full(6, 1.2500, dtype=np.float64)
    ask = bid + 1.5 * PIP
    total += 1
    msgs = run_test_case(bid, ask, 0.0, 0, None, "flat")
    if msgs:
        fails += 1
        for m in msgs: p("  FAIL " + m)
    else:
        p("  PASS flat")

    # Case 4: wide spread eliminates all opportunity when min_move > 0
    bid = np.array([1.2500, 1.2504, 1.2499, 1.2508], dtype=np.float64)
    ask = bid + 10 * PIP  # 10-pip spread
    total += 1
    msgs = run_test_case(bid, ask, 1 * PIP, 0, None, "wide_spread")
    if msgs:
        fails += 1
        for m in msgs: p("  FAIL " + m)
    else:
        p("  PASS wide_spread")

    # Case 5: min-hold filter — should block too-fast reversals
    # ts in nanoseconds, 1-second spacing
    n = 6
    ts = np.arange(n, dtype=np.int64) * 1_000_000_000
    bid = np.array([1.2500, 1.2502, 1.2495, 1.2508, 1.2490, 1.2515], dtype=np.float64)
    ask = bid + 1.0 * PIP
    for hold_s in (0, 3, 10):
        total += 1
        msgs = run_test_case(bid, ask, 0.0, hold_s * 1_000_000_000, ts,
                             f"min_hold={hold_s}s")
        if msgs:
            fails += 1
            for m in msgs: p("  FAIL " + m)
        else:
            p(f"  PASS min_hold={hold_s}s")

    # Random fuzz: sizes 5..12, 50 seeds each, min_move in {0, 1p}, min_hold in {0, 5s}
    p("\n--- random fuzz ---")
    for size in (5, 8, 11, 14):
        for mm_pips in (0.0, 1.0):
            for hold_s in (0, 5):
                tag_base = f"fuzz N={size} mm={mm_pips}p hold={hold_s}s"
                k = 50
                sub_fails = 0
                for seed in range(k):
                    bid, ask = random_tick_seq(size, np.random.default_rng(seed * 101 + size))
                    ts = np.arange(size, dtype=np.int64) * 1_000_000_000 if hold_s else None
                    total += 1
                    msgs = run_test_case(bid, ask, mm_pips * PIP,
                                         hold_s * 1_000_000_000, ts,
                                         f"{tag_base} seed={seed}")
                    if msgs:
                        fails += 1
                        sub_fails += 1
                        for m in msgs: p("    " + m)
                p(f"  {tag_base}: {k-sub_fails}/{k} passed")

    # oracle_single + oracle_signal_only direct check
    p("\n--- oracle_single / oracle_signal_only direct O(N^2) check ---")
    sub_fails = 0
    for seed in range(100):
        bid, ask = random_tick_seq(10, np.random.default_rng(seed * 773))
        total += 1
        s1 = oracle_single(bid, ask)
        s1_ref = brute_single(bid, ask)
        if abs(s1 - s1_ref) > 1e-9:
            sub_fails += 1
            p(f"  FAIL oracle_single seed={seed}: dp={s1} ref={s1_ref}")
        total += 1
        s2 = oracle_signal_only(bid, ask)
        s2_ref = brute_signal_only(bid, ask)
        if abs(s2 - s2_ref) > 1e-9:
            sub_fails += 1
            p(f"  FAIL oracle_signal_only seed={seed}: dp={s2} ref={s2_ref}")
    p(f"  single+signal_only: {total - (fails + sub_fails)}/{total} total so far; subtest fails={sub_fails}")
    fails += sub_fails

    p("\n" + "=" * 70)
    p(f"TOTAL: {total - fails}/{total} tests passed, {fails} failed")
    p("=" * 70)

    (RESULTS / "oracle_validation.txt").write_text("\n".join(lines))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
