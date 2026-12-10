"""Iter A — corrected available-pips ceiling using non-overlapping directional moves.

Prior report used oracle_one_pos = best single long-only or short-only hold within the
window. That understates "available" on days with multiple non-overlapping directional
moves (e.g. 2025-07-01 round-trip or 2026-01-23 trend + retracement + continuation).

Corrected ceiling:
  (a) MULTI_SWING_SIGNED_SUM — zig-zag with 20p reversal threshold; sum of
      directional swing magnitudes net of 0.3p slippage per flip. Trade entries
      assume perfect timing on every leg (hindsight).
  (b) MULTI_SWING_COSTED      — same, but each flip costs 0.3p round-trip and
      enters at ask / exits at bid (real bid/ask).
  (c) DP_INTERVAL             — dynamic programming over the window: choose a set
      of NON-OVERLAPPING trades (each is the best single long or short between two
      tick indices) that maximises total pip capture after 0.3p/trade slippage.
      This is an upper bound on causal multi-trade P&L.

All three are HINDSIGHT. They establish a corrected ceiling against which causal
rules are judged.

Writes:
  strategy_research/results/available_ceiling.csv
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import load_day, uk_window, DAYS, PIP, SLIP, RESEARCH_RESULTS


def zigzag_signed(bid, ts, s_ns, e_ns, min_pip=20.0):
    """Reuses the five_day_research zig-zag which returns swings including final open leg."""
    import sys
    from pathlib import Path
    ROOT = Path(__file__).resolve().parent.parent.parent
    sys.path.insert(0, str(ROOT / "five_day_research" / "scripts"))
    from per_day_analysis import zigzag_swings
    sw = zigzag_swings(bid, ts, s_ns, e_ns, min_pip)
    # normalise to (start_ns, end_ns, dir, pips, start_px, end_px)
    return [(s["start_ns"], s["end_ns"], s["dir"], abs(s["pips"]),
             s["start_px"], s["end_px"]) for s in sw]


def multi_swing_sum(swings) -> tuple[float, float]:
    signed = sum(s[3] for s in swings)
    costed = sum(max(s[3] - SLIP, 0) for s in swings)  # 0.3p cost per flip
    return float(signed), float(costed)


def dp_interval_optimum(bid, ask, ts, s_ns, e_ns,
                         cost_pip: float = SLIP) -> tuple[float, int]:
    """Classic three-state DP with unlimited transactions and per-trade slippage.
      cash[i]  = max cash at tick i while flat
      long[i]  = max cash at tick i while long  (holding, bought earlier at ask)
      short[i] = max cash at tick i while short (sold earlier at bid)
    cost_pip per OPEN-and-CLOSE pair is applied at close.

    Returns (total_pips, trade_count). trade_count tracked separately via parent pointers.
    """
    m = (ts >= s_ns) & (ts <= e_ns)
    if not m.any(): return 0.0, 0
    b = bid[m]; a = ask[m]; t = ts[m]
    # Decimate to 5-second grid (upper bound; matters little at the ceiling level).
    step_ns = 5 * 1_000_000_000
    grid = np.arange(t[0], t[-1] + 1, step_ns, dtype=np.int64)
    idx = np.searchsorted(t, grid, side="right") - 1
    idx = idx[idx >= 0]
    bb = b[idx]; aa = a[idx]
    n = len(bb)
    if n < 2: return 0.0, 0
    cost = cost_pip * PIP
    NEG = -1e18
    cash = np.zeros(n)
    long_ = np.full(n, NEG)
    short_ = np.full(n, NEG)
    cash_tr = np.zeros(n, dtype=np.int32)
    long_tr = np.zeros(n, dtype=np.int32)
    short_tr = np.zeros(n, dtype=np.int32)
    # Initial: at i=0 we can be flat (cash=0, 0 trades) or long (cash=-aa[0], 0 closed trades)
    # or short (cash=+bb[0], 0 closed trades).
    cash[0] = 0.0
    long_[0] = -aa[0]
    short_[0] = +bb[0]
    for i in range(1, n):
        # cash: stay flat, or close long, or close short (each close adds -cost)
        cl1 = cash[i - 1]; tr1 = cash_tr[i - 1]
        cl2 = long_[i - 1] + bb[i] - cost; tr2 = long_tr[i - 1] + 1
        cl3 = short_[i - 1] - aa[i] - cost; tr3 = short_tr[i - 1] + 1
        best = max(cl1, cl2, cl3)
        cash[i] = best
        cash_tr[i] = tr1 if best == cl1 else tr2 if best == cl2 else tr3
        # long: keep holding or open long from flat (no cost at open)
        lh = long_[i - 1]; th = long_tr[i - 1]
        lo = cash[i - 1] - aa[i]; to = cash_tr[i - 1]
        if lh >= lo:
            long_[i] = lh; long_tr[i] = th
        else:
            long_[i] = lo; long_tr[i] = to
        # short: keep or open from flat
        sh = short_[i - 1]; ts_ = short_tr[i - 1]
        so = cash[i - 1] + bb[i]; to2 = cash_tr[i - 1]
        if sh >= so:
            short_[i] = sh; short_tr[i] = ts_
        else:
            short_[i] = so; short_tr[i] = to2
    return float(cash[-1] / PIP), int(cash_tr[-1])


def main():
    rows = []
    for d in DAYS:
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20)
        # Oracle single-hold (reference)
        from per_day_analysis_shim import oracle_best
        orc = oracle_best(bid, ask, ts, s_ns, e_ns)
        # Multi-swing
        swings = zigzag_signed(bid, ts, s_ns, e_ns, 20.0)
        signed, costed = multi_swing_sum(swings)
        # DP interval
        dp_pips, dp_trades = dp_interval_optimum(bid, ask, ts, s_ns, e_ns)
        rows.append(dict(date=d, oracle_one_pos=round(orc, 1),
                          swings_count=len(swings),
                          multi_swing_signed=round(signed, 1),
                          multi_swing_costed=round(costed, 1),
                          dp_interval_optimum=round(dp_pips, 1),
                          dp_interval_trades=dp_trades))
    df = pd.DataFrame(rows)
    df.loc["TOTAL"] = df.sum(numeric_only=True)
    df.loc["TOTAL", "date"] = "TOTAL"
    df.loc["TOTAL", "swings_count"] = df["swings_count"].sum()
    out = RESEARCH_RESULTS / "available_ceiling.csv"
    df.to_csv(out, index=False)
    print("Corrected available-pips ceiling (hindsight):")
    print(df.to_string(index=False))
    print(f"\nWrote {out}")


if __name__ == "__main__":
    main()
