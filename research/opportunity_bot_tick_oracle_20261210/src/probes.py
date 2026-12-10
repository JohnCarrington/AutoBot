"""
Three empirical probes feeding the architecture.

A — Why 826 oracle legs were missed by machinery V1.
B — Why matched legs enter 44 pips late on average.
C — Is the rolling-1000-tick anchor the wrong reference point?

Writes:
  results/probe_A_missed.csv              per-missed-leg detail
  results/probe_B_lag.csv                  per-matched-pair lag + price-move
  results/probe_C_alt_anchors.csv          per-missed-leg: would alt-anchors fire?
  results/probes_summary.txt               headline numbers
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from numba import njit

CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")
PIP = 1e-4

# V1 machinery params
D_PIPS = 8.0
ANCHOR_TICKS = 1000
SESSION_START_H = 7
SESSION_END_H = 20


@njit(cache=True)
def tick_idx_at_or_after(ts: np.ndarray, target_ns: np.int64) -> int:
    n = ts.shape[0]
    lo = 0; hi = n
    while lo < hi:
        mid = (lo + hi) >> 1
        if ts[mid] < target_ns: lo = mid + 1
        else: hi = mid
    return lo


@njit(cache=True)
def leg_entry_tick(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                   bar_start_ns: np.int64, side: int) -> int:
    """Oracle entry = argmin(ask) in the leg's starting 5-min bar for long;
       argmax(bid) for short."""
    i0 = tick_idx_at_or_after(ts, bar_start_ns)
    i1 = tick_idx_at_or_after(ts, bar_start_ns + np.int64(300 * 1_000_000_000))
    if i1 <= i0: return i0
    best = i0
    if side == +1:
        best_px = ask[i0]
        for k in range(i0 + 1, i1):
            if ask[k] < best_px:
                best_px = ask[k]; best = k
    else:
        best_px = bid[i0]
        for k in range(i0 + 1, i1):
            if bid[k] > best_px:
                best_px = bid[k]; best = k
    return best


@njit(cache=True)
def rolling_anchor_minmax(bid: np.ndarray, start_idx: int, anchor_ticks: int):
    lo = 1e18; hi = -1e18
    lo_idx = max(0, start_idx - anchor_ticks)
    for k in range(lo_idx, start_idx):
        if bid[k] < lo: lo = bid[k]
        if bid[k] > hi: hi = bid[k]
    return lo, hi


@njit(cache=True)
def session_so_far_minmax(ts: np.ndarray, bid: np.ndarray, at_idx: int,
                           session_start_h: int) -> tuple[float, float, int]:
    """Running min/max of bid within the same UTC day starting at session_start_h.
       Returns (lo, hi, first_idx_of_session)."""
    day_ns = np.int64(24 * 3_600 * 1_000_000_000)
    hour_ns = np.int64(3_600 * 1_000_000_000)
    day_start_ns = (ts[at_idx] // day_ns) * day_ns
    session_ns = day_start_ns + session_start_h * hour_ns
    i0 = tick_idx_at_or_after(ts, session_ns)
    if i0 > at_idx:
        return bid[at_idx], bid[at_idx], at_idx
    lo = bid[i0]; hi = bid[i0]
    for k in range(i0 + 1, at_idx):
        if bid[k] < lo: lo = bid[k]
        if bid[k] > hi: hi = bid[k]
    return lo, hi, i0


@njit(cache=True)
def recent_window_minmax_s(ts: np.ndarray, bid: np.ndarray, at_idx: int,
                            window_s: int) -> tuple[float, float]:
    cutoff_ns = ts[at_idx] - window_s * 1_000_000_000
    lo = bid[at_idx]; hi = bid[at_idx]
    k = at_idx
    while k >= 0 and ts[k] >= cutoff_ns:
        if bid[k] < lo: lo = bid[k]
        if bid[k] > hi: hi = bid[k]
        k -= 1
    return lo, hi


def process_day(date: str, legs_today: pd.DataFrame, causals_today: pd.DataFrame):
    yr = date[:4]
    path = CACHE_DIR / yr / f"{date}.parquet"
    if not path.exists(): return [], [], []
    t = pq.read_table(path, columns=["ts_utc", "bid", "ask"])
    ts  = t["ts_utc"].to_numpy().astype("datetime64[ns]").astype(np.int64)
    bid = t["bid"].to_numpy().astype(np.float64)
    ask = t["ask"].to_numpy().astype(np.float64)
    hour_ns = np.int64(3_600 * 1_000_000_000)

    # Match legs to causals (same rule as attribution_breakdown): same side, c_ns in leg range.
    legs = legs_today.sort_values("entry_ns").reset_index(drop=True)
    causals = causals_today.sort_values("entry_ns").reset_index(drop=True)
    leg_matched = np.zeros(len(legs), dtype=bool)
    causal_matched = np.zeros(len(causals), dtype=bool)
    matched_pairs = []
    for ci, c in causals.iterrows():
        for li, leg in legs.iterrows():
            if leg_matched[li]: continue
            if int(leg["side"]) != int(c["side"]): continue
            if int(c["entry_ns"]) < int(leg["entry_ns"]): continue
            if int(c["entry_ns"]) > int(leg["exit_ns"]): continue
            leg_matched[li] = True
            causal_matched[ci] = True
            matched_pairs.append((li, ci))
            break

    # --------- Probe A: for each MISSED leg ---------
    probe_a_rows = []
    for li, leg in legs.iterrows():
        if leg_matched[li]: continue
        side = int(leg["side"])
        bar_start = int(leg["entry_ns"])
        e_idx = leg_entry_tick(ts, bid, ask, bar_start, side)
        start_hour = int((ts[e_idx] // hour_ns) % 24)
        in_session = (start_hour >= SESSION_START_H) and (start_hour < SESSION_END_H)
        # Current rolling anchor at the leg start moment
        lo, hi = rolling_anchor_minmax(bid, e_idx, ANCHOR_TICKS)
        thresh_long  = lo + D_PIPS * PIP
        thresh_short = hi - D_PIPS * PIP
        # Position vs thresholds
        px_at_start = float(bid[e_idx])
        dist_to_long_trigger = (thresh_long  - px_at_start) / PIP   # (how far up price must go to trigger long)
        dist_to_short_trigger = (px_at_start - thresh_short) / PIP  # (how far down price must go to trigger short)
        # Alternative references
        sess_lo, sess_hi, sess_i0 = session_so_far_minmax(ts, bid, e_idx, SESSION_START_H)
        w900_lo, w900_hi = recent_window_minmax_s(ts, bid, e_idx, 900)   # 15 min
        w300_lo, w300_hi = recent_window_minmax_s(ts, bid, e_idx, 300)   # 5 min
        probe_a_rows.append({
            "date": date,
            "leg_pnl": float(leg["pnl_pip"]),
            "leg_side": side,
            "leg_duration_s": float(leg["duration_s"]),
            "leg_start_hour_utc": start_hour,
            "in_session": in_session,
            "anchor_lo_pip":  float((px_at_start - lo) / PIP),  # pips below current
            "anchor_hi_pip":  float((hi - px_at_start) / PIP),  # pips above current
            "dist_long_trigger_pip":  dist_to_long_trigger,
            "dist_short_trigger_pip": dist_to_short_trigger,
            "session_lo_pip":  float((px_at_start - sess_lo) / PIP),
            "session_hi_pip":  float((sess_hi - px_at_start) / PIP),
            "w900_lo_pip":  float((px_at_start - w900_lo) / PIP),
            "w900_hi_pip":  float((w900_hi - px_at_start) / PIP),
            "w300_lo_pip":  float((px_at_start - w300_lo) / PIP),
            "w300_hi_pip":  float((w300_hi - px_at_start) / PIP),
        })

    # --------- Probe B: lag + price-move for MATCHED pairs ---------
    probe_b_rows = []
    for li, ci in matched_pairs:
        leg = legs.iloc[li]; c = causals.iloc[ci]
        side = int(leg["side"])
        bar_start = int(leg["entry_ns"])
        e_idx = leg_entry_tick(ts, bid, ask, bar_start, side)
        c_idx = int(c["entry_idx"]) if "entry_idx" in c.index else tick_idx_at_or_after(ts, int(c["entry_ns"]))
        lag_s = (ts[c_idx] - ts[e_idx]) / 1e9 if c_idx > e_idx else 0.0
        px_at_leg = float(bid[e_idx])
        px_at_c   = float(bid[c_idx])
        move_during_lag = (px_at_c - px_at_leg) / PIP * side  # signed in leg direction
        lo, hi = rolling_anchor_minmax(bid, e_idx, ANCHOR_TICKS)
        probe_b_rows.append({
            "date": date,
            "leg_pnl": float(leg["pnl_pip"]),
            "leg_side": side,
            "lag_s": float(lag_s),
            "move_during_lag_pip": float(move_during_lag),
            "anchor_lo_pip": float((px_at_leg - lo) / PIP),
            "anchor_hi_pip": float((hi - px_at_leg) / PIP),
            "leg_duration_s": float(leg["duration_s"]),
        })

    # --------- Probe C: would alt-anchors have fired on missed legs? ---------
    # For each missed leg: at the earliest tick in the SAME day where an alt-anchor
    # trigger would have fired in the leg's direction, record how much of the leg
    # was still ahead. Alt-anchors compared:
    #   rolling-1000 (baseline, same as V1)
    #   session-so-far
    #   recent-900s
    #   recent-300s
    probe_c_rows = []
    for li, leg in legs.iterrows():
        if leg_matched[li]: continue
        side = int(leg["side"])
        bar_start = int(leg["entry_ns"])
        e_idx = leg_entry_tick(ts, bid, ask, bar_start, side)
        # scan backwards from e_idx looking for FIRST tick where an alt anchor
        # trigger fires in leg direction, given the anchor THEN. Simpler and still
        # informative: at each tick in the day up to leg_end, check if D-breakout
        # from the alt anchor fires in leg direction. Record first-fire tick.
        # For brevity do only forward from a point before leg_start.
        start_scan = max(ANCHOR_TICKS, e_idx - 2000)  # last ~2000 ticks before leg
        first_fire_rolling = -1
        first_fire_session = -1
        first_fire_900 = -1
        first_fire_300 = -1
        for i in range(start_scan, e_idx + 1):
            # rolling-1000
            r_lo, r_hi = rolling_anchor_minmax(bid, i, ANCHOR_TICKS)
            if side == +1:
                if bid[i] > r_lo + D_PIPS * PIP and first_fire_rolling < 0:
                    first_fire_rolling = i
            else:
                if bid[i] < r_hi - D_PIPS * PIP and first_fire_rolling < 0:
                    first_fire_rolling = i
            # session-so-far
            s_lo, s_hi, _ = session_so_far_minmax(ts, bid, i, SESSION_START_H)
            if side == +1:
                if bid[i] > s_lo + D_PIPS * PIP and first_fire_session < 0:
                    first_fire_session = i
            else:
                if bid[i] < s_hi - D_PIPS * PIP and first_fire_session < 0:
                    first_fire_session = i
            # 900s
            w_lo, w_hi = recent_window_minmax_s(ts, bid, i, 900)
            if side == +1:
                if bid[i] > w_lo + D_PIPS * PIP and first_fire_900 < 0:
                    first_fire_900 = i
            else:
                if bid[i] < w_hi - D_PIPS * PIP and first_fire_900 < 0:
                    first_fire_900 = i
            # 300s
            w_lo, w_hi = recent_window_minmax_s(ts, bid, i, 300)
            if side == +1:
                if bid[i] > w_lo + D_PIPS * PIP and first_fire_300 < 0:
                    first_fire_300 = i
            else:
                if bid[i] < w_hi - D_PIPS * PIP and first_fire_300 < 0:
                    first_fire_300 = i
            if (first_fire_rolling > 0 and first_fire_session > 0 and
                first_fire_900 > 0 and first_fire_300 > 0):
                break
        def gap(j):
            if j < 0: return None
            # When fire happened, how far from leg start in seconds, and what price
            s = float((ts[j] - ts[e_idx]) / 1e9)
            return {"fired_idx": int(j), "lag_s": s,
                    "px_pip_from_leg_start": float((bid[j] - bid[e_idx]) / PIP * side)}
        row = {"date": date, "leg_pnl": float(leg["pnl_pip"]), "leg_side": side}
        for lab, j in (("rolling", first_fire_rolling), ("session", first_fire_session),
                        ("w900", first_fire_900), ("w300", first_fire_300)):
            g = gap(j)
            row[f"{lab}_fired"] = g is not None
            row[f"{lab}_lag_s"] = g["lag_s"] if g else None
            row[f"{lab}_entry_pip_from_leg"] = g["px_pip_from_leg_start"] if g else None
        probe_c_rows.append(row)
    return probe_a_rows, probe_b_rows, probe_c_rows


def main() -> int:
    legs_src = pd.read_csv(RESULTS / "selected_legs.csv")
    causals = pd.read_csv(RESULTS / "exp_B_entries.csv")
    dates = sorted(legs_src["date"].unique())
    print(f"{len(dates)} days with legs", flush=True)
    all_a, all_b, all_c = [], [], []
    for i, d in enumerate(dates):
        lt = legs_src[legs_src["date"] == d]
        ct = causals[causals["date"] == d]
        a, b, c = process_day(d, lt, ct)
        all_a.extend(a); all_b.extend(b); all_c.extend(c)
        if (i + 1) % 50 == 0 or i == len(dates) - 1:
            print(f"  [{i+1}/{len(dates)}] {d} legs={len(lt)} miss={len(a)} match={len(b)}", flush=True)
    a_df = pd.DataFrame(all_a); a_df.to_csv(RESULTS / "probe_A_missed.csv", index=False)
    b_df = pd.DataFrame(all_b); b_df.to_csv(RESULTS / "probe_B_lag.csv", index=False)
    c_df = pd.DataFrame(all_c); c_df.to_csv(RESULTS / "probe_C_alt_anchors.csv", index=False)

    lines = []
    def p(s): lines.append(s); print(s, flush=True)
    p("=" * 70)
    p(f"PROBE A — MISSED LEGS ({len(a_df)} legs)")
    p("=" * 70)
    p(f"\n--- distribution of leg sizes ---")
    p(a_df["leg_pnl"].describe().round(1).to_string())
    p(f"\n--- in-session vs out-of-session ---")
    p(a_df["in_session"].value_counts().to_string())
    p(f"  out-of-session fraction: {(1 - a_df['in_session']).mean():.1%}")
    p(f"\n--- rolling anchor position at leg start ---")
    p(a_df[["anchor_lo_pip", "anchor_hi_pip",
             "dist_long_trigger_pip", "dist_short_trigger_pip"]].describe().round(1).to_string())
    p("\n  Interpretation: anchor_lo_pip = pips current price is ABOVE the anchor low.")
    p("  For a long signal to fire, bid must rise so anchor_lo_pip > D (=8).")
    p("  If anchor_lo_pip is ALREADY >= 8 at leg start, trigger has already fired or missed.")
    p(f"  Legs where rolling anchor already >= D pips wide (both sides) at leg start: "
      f"{((a_df['anchor_lo_pip'] >= D_PIPS) & (a_df['anchor_hi_pip'] >= D_PIPS)).mean():.1%}")

    p("\n" + "=" * 70)
    p(f"PROBE B — MATCHED PAIRS ({len(b_df)} pairs)")
    p("=" * 70)
    p(f"\n--- lag + move during lag ---")
    p(b_df[["lag_s", "move_during_lag_pip", "leg_pnl"]].describe().round(1).to_string())
    p(f"\nMedian lag: {b_df['lag_s'].median():.0f} s")
    p(f"Mean move during lag (pips in leg direction): {b_df['move_during_lag_pip'].mean():.1f}")
    p(f"Fraction of matches where lag > 60 s: {(b_df['lag_s'] > 60).mean():.1%}")
    p(f"Fraction of matches where lag > 300 s: {(b_df['lag_s'] > 300).mean():.1%}")

    p("\n" + "=" * 70)
    p(f"PROBE C — ALT ANCHORS ON MISSED LEGS ({len(c_df)} legs)")
    p("=" * 70)
    for lab in ("rolling", "session", "w900", "w300"):
        fired_frac = c_df[f"{lab}_fired"].mean()
        # how early relative to leg start
        early = c_df[c_df[f"{lab}_fired"]][f"{lab}_lag_s"]
        entry_px = c_df[c_df[f"{lab}_fired"]][f"{lab}_entry_pip_from_leg"]
        p(f"  {lab:>8}: fired on {fired_frac:.1%} of missed legs. "
          f"median lag: {early.median():.1f} s (negative = before leg start).  "
          f"median entry pip vs leg: {entry_px.median():.1f}")
    (RESULTS / "probes_summary.txt").write_text("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
