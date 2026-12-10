"""
StructureMap — dynamic structural reference levels.

Per the architecture: for each tick, publish the nearest-above and
nearest-below SUPPORT / RESISTANCE level in each category:

  swing_5m     — 3-bar confirmed pivot high / low on 5-minute bars
  swing_15m    — 3-bar confirmed pivot high / low on 15-minute bars
  session      — session_lo, session_hi so far today
  d1           — prev day H / L / C
  round50      — nearest round-50-pip level above / below (e.g. 1.2500, 1.2550)

For a LONG leg (bullish): "same side" means SUPPORT — a level BELOW
current price that price can bounce from. For a SHORT leg: RESISTANCE
— a level ABOVE current price.

Confirmation discipline: a swing pivot is only "live" from the moment
its confirmation bar closes, so no lookahead. The 5-min pivot therefore
becomes visible 15 minutes after its actual extreme.

Measurement: for each oracle leg (matched and missed) record whether
there was a nearest same-side level within 10 pips at leg_entry_tick-1.
Target: ≥ 50 % of missed legs (per architecture §2.2).

Live output per tick (column indices below):
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from numba import njit
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
from timescale_bus import load_day, prev_day_hlc

PIP = 1e-4
CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")

# Column indices for the structure matrix
COL_SUP_5M      = 0   # nearest support (5m pivot low) BELOW current price (price — level)  pips
COL_RES_5M      = 1   # nearest resistance (5m pivot high) ABOVE current price (level - price) pips
COL_SUP_15M     = 2
COL_RES_15M     = 3
COL_SUP_SESSION = 4   # distance from current price down to session_lo (pips)
COL_RES_SESSION = 5   # distance up to session_hi
COL_SUP_D1      = 6   # nearest of D1 L, D1 close below price
COL_RES_D1      = 7
COL_SUP_ROUND50 = 8
COL_RES_ROUND50 = 9

N_COLS = 10

CONFIRM_BARS = 3   # a pivot is confirmed when 3 bars on each side have passed


@njit(cache=True)
def aggregate_bars(ts: np.ndarray, bid: np.ndarray, bar_s: int):
    """Aggregate ticks into (first_idx, last_idx, lo, hi, close_bid) per bar.

    bars are indexed by (ts // (bar_s*1e9)); produce one entry per bar
    present in the day's ticks.
    """
    n = ts.shape[0]
    bar_ns = np.int64(bar_s * 1_000_000_000)
    # Preallocate conservatively
    cap = n
    bar_first  = np.zeros(cap, dtype=np.int64)
    bar_last   = np.zeros(cap, dtype=np.int64)
    bar_lo     = np.zeros(cap, dtype=np.float64)
    bar_hi     = np.zeros(cap, dtype=np.float64)
    bar_close  = np.zeros(cap, dtype=np.float64)
    bar_bucket = np.zeros(cap, dtype=np.int64)
    k = -1
    cur_bucket = -1
    for i in range(n):
        b = ts[i] // bar_ns
        if b != cur_bucket:
            k += 1
            cur_bucket = b
            bar_first[k] = i
            bar_lo[k] = bid[i]; bar_hi[k] = bid[i]
            bar_bucket[k] = b
        bar_last[k] = i
        if bid[i] < bar_lo[k]: bar_lo[k] = bid[i]
        if bid[i] > bar_hi[k]: bar_hi[k] = bid[i]
        bar_close[k] = bid[i]
    nbars = k + 1
    return bar_first[:nbars].copy(), bar_last[:nbars].copy(), bar_lo[:nbars].copy(), bar_hi[:nbars].copy(), bar_close[:nbars].copy(), bar_bucket[:nbars].copy()


@njit(cache=True)
def identify_pivots(bar_lo: np.ndarray, bar_hi: np.ndarray, confirm_bars: int):
    """Return boolean arrays (is_pivot_low, is_pivot_high) of length nbars.

    A pivot low at bar i exists if:
      bar_lo[i] <= bar_lo[i-k] for k in 1..confirm_bars AND
      bar_lo[i] <= bar_lo[i+k] for k in 1..confirm_bars
    (Strict < for one side, <= for the other to avoid double-counting on flats.)
    """
    nbars = bar_lo.shape[0]
    pl = np.zeros(nbars, dtype=np.bool_)
    ph = np.zeros(nbars, dtype=np.bool_)
    for i in range(confirm_bars, nbars - confirm_bars):
        is_low = True
        for k in range(1, confirm_bars + 1):
            if bar_lo[i - k] < bar_lo[i]:
                is_low = False; break
            if bar_lo[i + k] <= bar_lo[i]:
                is_low = False; break
        if is_low: pl[i] = True
        is_high = True
        for k in range(1, confirm_bars + 1):
            if bar_hi[i - k] > bar_hi[i]:
                is_high = False; break
            if bar_hi[i + k] >= bar_hi[i]:
                is_high = False; break
        if is_high: ph[i] = True
    return pl, ph


@njit(cache=True)
def pivot_levels_per_tick(ts: np.ndarray, bid: np.ndarray,
                           bar_first: np.ndarray, bar_last: np.ndarray,
                           bar_lo: np.ndarray, bar_hi: np.ndarray,
                           is_pivot_low: np.ndarray, is_pivot_high: np.ndarray,
                           confirm_bars: int):
    """For each tick, publish the (nearest_pivot_low below price, nearest_pivot_high above price).

    Confirmation rule: a pivot at bar i becomes available only after
    bar i+confirm_bars's last tick. Returns arrays of shape (n_ticks,).
    """
    n = ts.shape[0]
    nbars = bar_lo.shape[0]
    sup_d = np.full(n, np.nan, dtype=np.float64)
    res_d = np.full(n, np.nan, dtype=np.float64)
    # Walk bars and ticks in parallel
    # For each bar i+confirm_bars, when we reach its last tick, we can
    # "publish" the pivot at bar i. Track a running list of visible lows / highs.
    # Instead of maintaining a list, we scan at each tick — simpler + O(bars) per tick
    # is fine (bars << ticks).
    tick_bar_idx = 0  # last bar whose last_tick <= current tick
    for t in range(n):
        # Advance tick_bar_idx while bar_last[tick_bar_idx] <= t
        while tick_bar_idx < nbars and bar_last[tick_bar_idx] < t:
            tick_bar_idx += 1
        # Visible pivot bars are those with bar index + confirm_bars <= tick_bar_idx
        price = bid[t]
        best_sup = np.nan  # best (highest) low BELOW price
        best_res = np.nan  # best (lowest) high ABOVE price
        for b in range(tick_bar_idx - confirm_bars + 1):
            if is_pivot_low[b]:
                v = bar_lo[b]
                if v < price:
                    if np.isnan(best_sup) or v > best_sup:
                        best_sup = v
            if is_pivot_high[b]:
                v = bar_hi[b]
                if v > price:
                    if np.isnan(best_res) or v < best_res:
                        best_res = v
        if not np.isnan(best_sup):
            sup_d[t] = (price - best_sup) / PIP
        if not np.isnan(best_res):
            res_d[t] = (best_res - price) / PIP
    return sup_d, res_d


def build_structure(ts: np.ndarray, bid: np.ndarray,
                    session_lo: np.ndarray, session_hi: np.ndarray,
                    d1_hi: float, d1_lo: float, d1_close: float) -> np.ndarray:
    """Top-level builder. Combines pivots + session + D1 + round numbers."""
    n = ts.shape[0]
    out = np.full((n, N_COLS), np.nan, dtype=np.float64)

    # 5-min pivots
    bf5, bl5, blo5, bhi5, _, _ = aggregate_bars(ts, bid, 300)
    pl5, ph5 = identify_pivots(blo5, bhi5, CONFIRM_BARS)
    sup5, res5 = pivot_levels_per_tick(ts, bid, bf5, bl5, blo5, bhi5, pl5, ph5, CONFIRM_BARS)
    out[:, COL_SUP_5M] = sup5
    out[:, COL_RES_5M] = res5

    # 15-min pivots
    bf15, bl15, blo15, bhi15, _, _ = aggregate_bars(ts, bid, 900)
    pl15, ph15 = identify_pivots(blo15, bhi15, CONFIRM_BARS)
    sup15, res15 = pivot_levels_per_tick(ts, bid, bf15, bl15, blo15, bhi15, pl15, ph15, CONFIRM_BARS)
    out[:, COL_SUP_15M] = sup15
    out[:, COL_RES_15M] = res15

    # Session distances
    out[:, COL_SUP_SESSION] = (bid - session_lo) / PIP
    out[:, COL_RES_SESSION] = (session_hi - bid) / PIP

    # D1 distances
    if d1_hi > 0 and d1_lo > 0:
        # For each tick: nearest D1 level BELOW price (max of levels below) and nearest ABOVE
        d1_levels = np.array([d1_hi, d1_lo, d1_close], dtype=np.float64)
        d1_levels.sort()
        sup_d1 = np.full(n, np.nan, dtype=np.float64)
        res_d1 = np.full(n, np.nan, dtype=np.float64)
        for t in range(n):
            p = bid[t]
            best_sup = np.nan; best_res = np.nan
            for lv in d1_levels:
                if lv < p:
                    if np.isnan(best_sup) or lv > best_sup: best_sup = lv
                elif lv > p:
                    if np.isnan(best_res) or lv < best_res: best_res = lv
            if not np.isnan(best_sup): sup_d1[t] = (p - best_sup) / PIP
            if not np.isnan(best_res): res_d1[t] = (best_res - p) / PIP
        out[:, COL_SUP_D1] = sup_d1
        out[:, COL_RES_D1] = res_d1

    # Round-50 (every 0.0050 of price, i.e., 50 pips)
    # nearest round below: (price // 0.0050) * 0.0050
    # nearest round above: that + 0.0050
    step = 0.0050
    round_below = np.floor(bid / step) * step
    round_above = round_below + step
    out[:, COL_SUP_ROUND50] = (bid - round_below) / PIP
    out[:, COL_RES_ROUND50] = (round_above - bid) / PIP

    return out


# ---------------------------------------------------------------------
# Measurement: coverage of missed legs
# ---------------------------------------------------------------------

def _tick_idx_at(ts: np.ndarray, ns: int) -> int:
    return int(np.searchsorted(ts, ns, side="left"))


@njit(cache=True)
def pivot_at(ts: np.ndarray, bid: np.ndarray,
             bar_last: np.ndarray, bar_lo: np.ndarray, bar_hi: np.ndarray,
             is_pivot_low: np.ndarray, is_pivot_high: np.ndarray,
             confirm_bars: int, at_idx: int, side: int) -> float:
    """Return distance (pips) from bid[at_idx] to the nearest SAME-SIDE pivot
       (support below for side=+1, resistance above for side=-1). NaN if none."""
    nbars = bar_lo.shape[0]
    # find last visible bar at at_idx
    visible = -1
    for b in range(nbars):
        if bar_last[b] < at_idx:
            visible = b
    cutoff = visible - confirm_bars  # last confirmed bar
    price = bid[at_idx]
    best = 1e18
    if side == +1:
        for b in range(cutoff + 1):
            if is_pivot_low[b] and bar_lo[b] < price:
                d = (price - bar_lo[b]) / PIP
                if d < best: best = d
    else:
        for b in range(cutoff + 1):
            if is_pivot_high[b] and bar_hi[b] > price:
                d = (bar_hi[b] - price) / PIP
                if d < best: best = d
    if best >= 1e17:
        return -1.0
    return best


def measure_coverage(threshold_pip: float = 10.0) -> dict:
    """For every oracle leg, at leg_entry_tick - 1, compute distance (pips)
       to the nearest same-side level in each category. Report coverage.

       Sparse evaluation: compute ONLY at leg start ticks per day, not full
       per-tick structure arrays.
    """
    legs = pd.read_csv(RESULTS / "selected_legs.csv")
    rows = []
    cur_date = None
    cur_data = None
    # Warmup JIT
    _ = pivot_at(np.array([0, 1_000_000_000], dtype=np.int64),
                 np.array([1.0, 1.0001]),
                 np.array([1, 1], dtype=np.int64),
                 np.array([1.0, 1.0001]),
                 np.array([1.0001, 1.0002]),
                 np.array([True, True]), np.array([True, True]),
                 1, 1, +1)
    for i, leg in legs.iterrows():
        d = leg["date"]
        if d != cur_date:
            try:
                ts, bid, ask = load_day(d)
                hi_d1, lo_d1, cls_d1 = prev_day_hlc(d)
                # 5-min bars + pivots
                _, bl5, blo5, bhi5, _, _ = aggregate_bars(ts, bid, 300)
                pl5, ph5 = identify_pivots(blo5, bhi5, CONFIRM_BARS)
                _, bl15, blo15, bhi15, _, _ = aggregate_bars(ts, bid, 900)
                pl15, ph15 = identify_pivots(blo15, bhi15, CONFIRM_BARS)
                cur_date = d
                cur_data = (ts, bid, bl5, blo5, bhi5, pl5, ph5,
                             bl15, blo15, bhi15, pl15, ph15, hi_d1, lo_d1, cls_d1)
            except Exception as e:
                print(f"  failed on {d}: {e}", flush=True)
                continue
        (ts, bid, bl5, blo5, bhi5, pl5, ph5,
         bl15, blo15, bhi15, pl15, ph15, hi_d1, lo_d1, cls_d1) = cur_data
        bar_start_ns = int(leg["entry_ns"])
        start_idx = _tick_idx_at(ts, bar_start_ns)
        at = max(0, start_idx - 1)
        side = int(leg["side"])
        price = float(bid[at])
        # Pivot distances
        d_5m  = pivot_at(ts, bid, bl5,  blo5,  bhi5,  pl5,  ph5, CONFIRM_BARS, at, side)
        d_15m = pivot_at(ts, bid, bl15, blo15, bhi15, pl15, ph15, CONFIRM_BARS, at, side)
        # Session (cumulative up to at)
        if side == +1:
            s_lv = float(bid[:at+1].min()); d_sess = (price - s_lv) / PIP
        else:
            s_lv = float(bid[:at+1].max()); d_sess = (s_lv - price) / PIP
        # D1 nearest level
        d_d1 = -1.0
        if hi_d1 > 0 and lo_d1 > 0:
            levels = [hi_d1, lo_d1, cls_d1]
            if side == +1:
                below = [lv for lv in levels if lv < price]
                if below: d_d1 = (price - max(below)) / PIP
            else:
                above = [lv for lv in levels if lv > price]
                if above: d_d1 = (min(above) - price) / PIP
        # Round-50
        step = 0.0050
        rb = np.floor(price / step) * step
        ra = rb + step
        if side == +1:
            d_round = (price - rb) / PIP
        else:
            d_round = (ra - price) / PIP
        vals = [v for v in (d_5m, d_15m, d_sess, d_d1, d_round) if v >= 0]
        nearest = min(vals) if vals else np.nan
        rows.append({
            "date": d, "leg_side": side, "leg_pnl": float(leg["pnl_pip"]),
            "d_5m": d_5m, "d_15m": d_15m,
            "d_session": d_sess, "d_d1": d_d1, "d_round50": d_round,
            "nearest": nearest if not np.isnan(nearest) else -1.0,
        })
        if (i + 1) % 200 == 0:
            print(f"  [{i+1}/{len(legs)}] {d}", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "structure_coverage.csv", index=False)
    # Summary (treat -1 as missing)
    mask_any = df["nearest"] >= 0
    within = (df["nearest"] >= 0) & (df["nearest"] <= threshold_pip)
    pct = within.mean()
    print(f"[StructureMap] nearest same-side level within {threshold_pip} pips: "
          f"{within.sum()}/{len(df)} ({pct:.1%})")
    for col in ("d_5m", "d_15m", "d_session", "d_d1", "d_round50"):
        pct_c = ((df[col] >= 0) & (df[col] <= threshold_pip)).mean()
        print(f"   via {col}: {((df[col] >= 0) & (df[col] <= threshold_pip)).sum()}/{len(df)} ({pct_c:.1%})")
    return {"pct_within_10p": float(pct), "n": len(df)}


if __name__ == "__main__":
    import time
    t0 = time.time()
    r = measure_coverage(10.0)
    print(f"\n[measure_coverage] done in {time.time()-t0:.1f}s")
    print(r)
