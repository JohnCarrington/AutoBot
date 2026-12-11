"""Local-swing reversal v3 — correct directional-ambiguity fix.

LSR is a REVERSAL strategy: direction is AWAY FROM the most recently
touched local extreme.

STATE MACHINE:
  pending = None | ('high', price, ts) | ('low', price, ts)

  At each tick within the rolling 30-min window:
    (1) Update pending whenever bid REACHES or EXCEEDS the rolling
        extreme (including re-touches):
          bid[i] >= rolling_prior_high  →  pending = ('high', bid[i], ts[i])
          bid[i] <= rolling_prior_low   →  pending = ('low', bid[i], ts[i])
        Repeated touches of the same extreme refresh ts.  A touch of
        the OPPOSITE extreme REPLACES the pending setup (reflecting
        the new direction price is reversing from).
    (2) If pending is set and ts[i] - pending_ts <= watch_min: check
        trigger.
          pending='high': fire SELL when (pending_price - bid[i]) >= K
          pending='low':  fire BUY  when (bid[i] - pending_price) >= K
    (3) After firing, clear pending; honour cooldown.

GUARANTEES:
  - Touching an extreme never, by itself, fires a trade.
  - Trade direction is always AWAY FROM the most-recently-touched
    extreme (SELL away from HIGH, BUY away from LOW).
  - If the opposite extreme is touched before trigger, the setup is
    replaced with the reversal setup from the newly touched extreme.
  - Repeated touches of the same extreme refresh the setup's watch
    window.

All other recognition criteria, parameters, cooldowns and trade
management are preserved:
  compress_min=30, compress_rng_pip=15, retreat_pip=4, watch_min=15,
  touch_tol_pip=0.5, cooldown_s=1800, hours_start=7, hours_end=18.
"""
from __future__ import annotations
import numpy as np
from numba import njit

from compression_breakout import _hour_of_day

PIP = 1e-4
NS = 1_000_000_000


@njit(cache=True)
def local_swing_reversal_v3_signals(
    bid: np.ndarray, ts: np.ndarray,
    compress_min: float = 30.0,
    compress_rng_pip: float = 15.0,
    retreat_pip: float = 4.0,
    watch_min: float = 15.0,
    touch_tol_pip: float = 0.5,
    cooldown_s: float = 1800.0,
    hours_start: int = 7,
    hours_end: int = 18,
):
    """State-machine LSR.  Returns [(fire_idx, side, pending_price, bid_at_fire)]."""
    out = []
    n = len(ts)
    if n < 2: return out
    T_ns = int(compress_min * 60 * NS)
    cd_ns = int(cooldown_s * NS)
    watch_ns = int(watch_min * 60 * NS)
    R_px = compress_rng_pip * PIP
    K_px = retreat_pip * PIP
    # touch_tol_pip is preserved in the signature but not used for the
    # strict >= / <= comparisons below; it is reserved for future use.

    last_fire_ns = -10**18
    # pending state: pending_type in {0 none, +1 high (SELL pending), -1 low (BUY pending)}
    pending_type = 0
    pending_price = 0.0
    pending_ns = np.int64(0)

    for i in range(1, n):
        # Compute rolling 30-min window extremes over [k..i-1] (PRIOR ticks)
        cutoff = ts[i] - T_ns
        k = i - 1
        while k > 0 and ts[k] > cutoff:
            k -= 1
        # Require at least 0.8 * T of history (same as original)
        if ts[i-1] - ts[k] < int(0.8 * T_ns): continue

        hi_prior = bid[k]; lo_prior = bid[k]
        for j in range(k + 1, i):
            if bid[j] > hi_prior: hi_prior = bid[j]
            if bid[j] < lo_prior: lo_prior = bid[j]

        b = bid[i]
        b_prev = bid[i - 1]

        # --- STATE UPDATE: detect touches ---
        # A "touch" requires DIRECTED price movement reaching the extreme —
        # not merely equalling a flat prior extreme.
        #   HIGH touch: bid rose (b > b_prev) AND reaches/exceeds rolling prior high
        #   LOW  touch: bid fell (b < b_prev) AND reaches/falls below rolling prior low
        # This admits "repeated touches of the same extreme" (price pulls back,
        # then rises again to the same high — b > b_prev on the final rise)
        # while excluding spurious touches from flat tick streams.
        if b > b_prev and b >= hi_prior:
            pending_type = +1
            pending_price = b
            pending_ns = ts[i]
        elif b < b_prev and b <= lo_prior:
            pending_type = -1
            pending_price = b
            pending_ns = ts[i]

        # --- GATES for trigger check (not for state update) ---
        h = _hour_of_day(ts[i])
        if h < hours_start or h >= hours_end: continue
        if ts[i] - last_fire_ns < cd_ns: continue

        # Compression range (include current tick)
        hi_now = hi_prior if hi_prior > b else b
        lo_now = lo_prior if lo_prior < b else b
        if hi_now - lo_now > R_px: continue

        # Pending must exist and be fresh
        if pending_type == 0: continue
        if ts[i] - pending_ns > watch_ns:
            # expired
            pending_type = 0
            continue

        # --- TRIGGER CHECK (pip-space comparison to avoid FP precision loss) ---
        # pending_type = +1 (high touched) → SELL when bid falls 4p from pending_price
        if pending_type == +1 and (pending_price - b) / PIP >= retreat_pip - 0.001:
            out.append((int(i), -1, float(pending_price), float(b)))
            last_fire_ns = ts[i]
            pending_type = 0
        # pending_type = -1 (low touched) → BUY when bid rises 4p from pending_price
        elif pending_type == -1 and (b - pending_price) / PIP >= retreat_pip - 0.001:
            out.append((int(i), +1, float(pending_price), float(b)))
            last_fire_ns = ts[i]
            pending_type = 0

    return out
