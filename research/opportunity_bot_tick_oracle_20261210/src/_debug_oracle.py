"""Isolate one failing seed and dump what the DP is doing vs references."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from oracle import oracle_unlimited_dp, oracle_min_hold_dp, PIP
from validate_oracle import ref_a_unlimited, ref_b_unlimited, random_tick_seq

# Reproduce a specific failing case
# fuzz N=14 mm=0.0p hold=5s seed=0: dp=0.001284371  refA=0.001725002  refB=0.001725002
size = 14
seed = 0
bid, ask = random_tick_seq(size, np.random.default_rng(seed * 101 + size))
ts = np.arange(size, dtype=np.int64) * 1_000_000_000

print("bid:", np.round(bid, 6))
print("ask:", np.round(ask, 6))
print("ts (s):", ts / 1e9)

# No hold filter
dp0 = oracle_unlimited_dp(bid, ask, 0.0)
refa0 = ref_a_unlimited(bid, ask, 0.0, None, 0)
refb0 = ref_b_unlimited(bid, ask, 0.0, None, 0)
print(f"\nhold=0:  dp={dp0}   refA={refa0}   refB={refb0}")

# 5s hold
hold_ns = 5 * 1_000_000_000
dp5 = oracle_min_hold_dp(ts, bid, ask, np.int64(hold_ns), 0.0)
refa5 = ref_a_unlimited(bid, ask, 0.0, ts, hold_ns)
refb5 = ref_b_unlimited(bid, ask, 0.0, ts, hold_ns)
print(f"hold=5s: dp={dp5}   refA={refa5}   refB={refb5}")

# The DP says 0.001284371. Let's see what trades the references found.
# Enumerate the trades refA selected:
def trace_refa(bid, ask, min_move, ts, min_hold_ns):
    n = len(bid)
    trades = []
    for i in range(n):
        for j in range(i + 1, n):
            if ts is not None and (ts[j] - ts[i]) < min_hold_ns:
                continue
            pl = bid[j] - ask[i]
            if pl >= min_move:
                trades.append((i, j, +1, pl))
            ps = bid[i] - ask[j]
            if ps >= min_move:
                trades.append((i, j, -1, ps))
    trades.sort(key=lambda t: t[1])
    nT = len(trades)
    if not nT:
        return []
    best_up_to = [0.0] * nT
    choice = [None] * nT  # subset of trades used
    chosen_at = [[] for _ in range(nT)]
    for k in range(nT):
        s, e, sd, pl = trades[k]
        j = -1
        for jj in range(k - 1, -1, -1):
            if trades[jj][1] < s:
                j = jj; break
        prev = best_up_to[j] if j >= 0 else 0.0
        inc = prev + pl
        skip = best_up_to[k - 1] if k > 0 else 0.0
        if inc > skip:
            best_up_to[k] = inc
            chosen_at[k] = (chosen_at[j] if j >= 0 else []) + [trades[k]]
        else:
            best_up_to[k] = skip
            chosen_at[k] = chosen_at[k - 1] if k > 0 else []
    return chosen_at[-1]

print("\nrefA selected trades (hold=5s):")
for t in trace_refa(bid, ask, 0.0, ts, hold_ns):
    print(f"  i={t[0]}→j={t[1]} side={'L' if t[2]==1 else 'S'} pnl={t[3]:+.6f}  dt={ (ts[t[1]]-ts[t[0]])/1e9}s")
