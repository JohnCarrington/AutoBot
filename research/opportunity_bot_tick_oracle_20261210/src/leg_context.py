"""
For each leg in results/selected_legs.csv:

  1. Load the day's ticks.
  2. Identify the exact tick indices for the leg's start and end (using the
     oracle's convention: for a long, leg_start_tick = min-ask-tick within
     entry_bar; leg_end_tick = max-bid-tick within exit_bar. Symmetric for
     short).
  3. Extract tick-level context in four windows:
       pre     — [start-60s .. start]
       entry   — [start .. start+30s]
       final   — [end-30s .. end]
       post    — [end .. end+60s]
     Per window record: bid range, mean spread, tick count, net move.
  4. Recognition-delay curve: for each D in {0, 1, 2, 3, 5, 8, 10, 15, 20}
     pips, find the first tick after leg_start_tick where price has moved
     D pips in the leg direction. Record the tick's timestamp, spread, and
     the REMAINING pips captureable to leg_end at that moment.
  5. Also measure "late-detection stopout risk": from the detection tick to
     leg_end, what is the MAXIMUM ADVERSE EXCURSION in pips (worst retrace)?
     This tells us how big an SL must be to survive.

Writes:
  results/leg_context.parquet
  results/recognition_curve.csv  (aggregate over all legs)
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

PIP = 1e-4
CACHE_DIR = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/cache/by_utc")
RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")

D_LEVELS = (0, 1, 2, 3, 5, 8, 10, 15, 20)  # recognition thresholds in pips
LONG_WINDOWS = {
    "pre":   (-60, 0),
    "entry": (0, 30),
    "final": (-30, 0),  # relative to leg_end
    "post":  (0, 60),
}


def tick_idx_at(ts: np.ndarray, target_ns: int, side: str = "left") -> int:
    return int(np.searchsorted(ts, target_ns, side=side))


def analyse_window(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                   start_ns: int, end_ns: int) -> dict:
    i0 = tick_idx_at(ts, start_ns, side="left")
    i1 = tick_idx_at(ts, end_ns, side="right")
    if i1 <= i0 + 1:
        return {"ticks": int(i1 - i0), "bid_range_pip": 0.0, "spread_pip_mean": 0.0,
                "net_move_pip": 0.0}
    b_slice = bid[i0:i1]; a_slice = ask[i0:i1]
    return {
        "ticks": int(i1 - i0),
        "bid_range_pip": float((b_slice.max() - b_slice.min()) / PIP),
        "spread_pip_mean": float((a_slice - b_slice).mean() / PIP),
        "net_move_pip": float((b_slice[-1] - b_slice[0]) / PIP),
    }


def find_detection_tick(ts: np.ndarray, bid: np.ndarray, ask: np.ndarray,
                        leg_start_idx: int, leg_end_idx: int,
                        leg_dir: int, D_pips: float,
                        leg_start_bid: float) -> int:
    """
    Return first tick index t in (leg_start_idx, leg_end_idx] where price
    has moved D pips from leg_start in leg direction, or -1 if never.
    Reference: leg_start_bid (bid at leg start). For a long leg, detection
    requires bid[t] - leg_start_bid >= D * PIP. For short, leg_start_bid - bid[t] >= D * PIP.
    (We use bid as the public indicator; a trader observes bid.)
    """
    thresh = D_pips * PIP
    n = min(leg_end_idx + 1, bid.shape[0])
    for t in range(leg_start_idx + 1, n):
        if leg_dir == +1:
            if bid[t] - leg_start_bid >= thresh:
                return t
        else:
            if leg_start_bid - bid[t] >= thresh:
                return t
    return -1


def max_adverse_excursion(bid: np.ndarray, ask: np.ndarray,
                          detect_idx: int, leg_end_idx: int,
                          detect_fill_px: float, leg_dir: int) -> float:
    """From detect_idx+1..leg_end_idx, worst adverse pip excursion vs detect_fill_px.
    For long: worst = detect_fill_px - min(bid in window). Positive == drawdown.
    For short: worst = max(ask in window) - detect_fill_px. Positive == drawdown.
    """
    i0 = detect_idx + 1
    i1 = leg_end_idx + 1
    if i0 >= i1:
        return 0.0
    if leg_dir == +1:
        worst = (detect_fill_px - bid[i0:i1].min()) / PIP
    else:
        worst = (ask[i0:i1].max() - detect_fill_px) / PIP
    return float(max(0.0, worst))


def process_leg(row, ts: np.ndarray, bid: np.ndarray, ask: np.ndarray) -> dict:
    side = int(row["side"])
    entry_ns = int(row["entry_ns"])
    exit_ns  = int(row["exit_ns"])
    # Find tick ranges for entry and exit bars
    e0 = tick_idx_at(ts, entry_ns, side="left")
    # entry bar's extent is [entry_ns .. entry_ns+300s)
    e1 = tick_idx_at(ts, entry_ns + 300 * 1_000_000_000, side="left")
    x0 = tick_idx_at(ts, exit_ns - 299 * 1_000_000_000, side="left")  # start of exit bar
    x1 = tick_idx_at(ts, exit_ns + 1_000_000_000, side="right")  # end of exit bar
    # Guard
    if e1 <= e0: e1 = e0 + 1
    if x1 <= x0: x1 = x0 + 1
    if e1 > bid.shape[0]: e1 = bid.shape[0]
    if x1 > bid.shape[0]: x1 = bid.shape[0]
    # Oracle convention: leg_start_tick = argmin(ask) in entry bar (long) or argmax(bid) (short)
    if side == +1:
        leg_start_idx = e0 + int(np.argmin(ask[e0:e1]))
        leg_end_idx   = x0 + int(np.argmax(bid[x0:x1]))
        leg_start_bid = float(bid[leg_start_idx])
        leg_start_ask = float(ask[leg_start_idx])
        leg_end_bid   = float(bid[leg_end_idx])
    else:
        leg_start_idx = e0 + int(np.argmax(bid[e0:e1]))
        leg_end_idx   = x0 + int(np.argmin(ask[x0:x1]))
        leg_start_bid = float(bid[leg_start_idx])
        leg_start_ask = float(ask[leg_start_idx])
        leg_end_bid   = float(bid[leg_end_idx])  # kept for symmetry
        leg_end_ask   = float(ask[leg_end_idx])
    leg_start_ns = int(ts[leg_start_idx])
    leg_end_ns   = int(ts[leg_end_idx])
    # Context windows
    pre = analyse_window(ts, bid, ask, leg_start_ns - 60 * 1_000_000_000, leg_start_ns)
    ent = analyse_window(ts, bid, ask, leg_start_ns, leg_start_ns + 30 * 1_000_000_000)
    fin = analyse_window(ts, bid, ask, leg_end_ns - 30 * 1_000_000_000, leg_end_ns)
    post= analyse_window(ts, bid, ask, leg_end_ns, leg_end_ns + 60 * 1_000_000_000)
    # Recognition curve
    rec = {}
    for D in D_LEVELS:
        det_idx = find_detection_tick(ts, bid, ask, leg_start_idx, leg_end_idx, side, D, leg_start_bid)
        if det_idx < 0:
            rec[f"D{D}_detected"] = False
            rec[f"D{D}_remain_pip"] = 0.0
            rec[f"D{D}_mae_pip"] = 0.0
            rec[f"D{D}_det_delay_s"] = -1.0
            continue
        # Fill price on detection: for long entry, we buy at ask[det_idx]
        if side == +1:
            fill_px = float(ask[det_idx])
            remain = (leg_end_bid - fill_px) / PIP
        else:
            fill_px = float(bid[det_idx])
            remain = (fill_px - float(ask[leg_end_idx])) / PIP
        mae = max_adverse_excursion(bid, ask, det_idx, leg_end_idx, fill_px, side)
        det_delay_s = (ts[det_idx] - leg_start_ns) / 1e9
        rec[f"D{D}_detected"] = True
        rec[f"D{D}_remain_pip"] = remain
        rec[f"D{D}_mae_pip"] = mae
        rec[f"D{D}_det_delay_s"] = det_delay_s
    result = {
        "date": row["date"],
        "entry_bar": int(row["entry_bar"]),
        "exit_bar":  int(row["exit_bar"]),
        "side": side,
        "leg_pnl_pip": float(row["pnl_pip"]),
        "leg_duration_s": float(row["duration_s"]),
        "leg_start_bid": leg_start_bid,
        "leg_start_ns": leg_start_ns,
        "leg_end_ns":   leg_end_ns,
        "pre_bid_range_pip":   pre["bid_range_pip"],
        "pre_net_move_pip":    pre["net_move_pip"],
        "pre_spread_pip":      pre["spread_pip_mean"],
        "pre_ticks":           pre["ticks"],
        "entry_bid_range_pip": ent["bid_range_pip"],
        "entry_net_move_pip":  ent["net_move_pip"],
        "entry_spread_pip":    ent["spread_pip_mean"],
        "entry_ticks":         ent["ticks"],
        "final_bid_range_pip": fin["bid_range_pip"],
        "final_net_move_pip":  fin["net_move_pip"],
        "final_spread_pip":    fin["spread_pip_mean"],
        "final_ticks":         fin["ticks"],
        "post_bid_range_pip":  post["bid_range_pip"],
        "post_net_move_pip":   post["net_move_pip"],
        "post_spread_pip":     post["spread_pip_mean"],
        "post_ticks":          post["ticks"],
    }
    result.update(rec)
    # Hour of day (UTC) for leg start — session signal
    hour = int((leg_start_ns // 3_600_000_000_000) % 24)
    result["leg_start_hour_utc"] = hour
    return result


def main() -> int:
    legs = pd.read_csv(RESULTS / "selected_legs.csv")
    print(f"{len(legs)} legs across {legs['date'].nunique()} days", flush=True)
    rows = []
    cur_date = None
    cur_ts = cur_bid = cur_ask = None
    for i, row in legs.iterrows():
        d = row["date"]
        if d != cur_date:
            yr = d[:4]
            p = CACHE_DIR / yr / f"{d}.parquet"
            t = pq.read_table(p, columns=["ts_utc", "bid", "ask"])
            cur_ts  = t["ts_utc"].to_numpy().astype("datetime64[ns]").astype(np.int64)
            cur_bid = t["bid"].to_numpy().astype(np.float64)
            cur_ask = t["ask"].to_numpy().astype(np.float64)
            cur_date = d
        rows.append(process_leg(row, cur_ts, cur_bid, cur_ask))
        if (i + 1) % 500 == 0:
            print(f"  {i+1}/{len(legs)}", flush=True)
    df = pd.DataFrame(rows)
    # Save as parquet for compactness
    import pyarrow as pa
    tbl = pa.Table.from_pandas(df, preserve_index=False)
    pq.write_table(tbl, RESULTS / "leg_context.parquet", compression="zstd")
    print(f"wrote leg_context.parquet ({len(df)} rows)")
    # Aggregate recognition curve
    agg_rows = []
    for D in D_LEVELS:
        det_col = f"D{D}_detected"
        rem_col = f"D{D}_remain_pip"
        mae_col = f"D{D}_mae_pip"
        delay_col = f"D{D}_det_delay_s"
        sub = df[df[det_col]]
        n_total = len(df)
        n_det = len(sub)
        agg_rows.append({
            "D_pips": D,
            "detected_frac": n_det / max(1, n_total),
            "remain_mean":   float(sub[rem_col].mean()) if n_det else 0.0,
            "remain_median": float(sub[rem_col].median()) if n_det else 0.0,
            "remain_p25":    float(sub[rem_col].quantile(0.25)) if n_det else 0.0,
            "remain_p75":    float(sub[rem_col].quantile(0.75)) if n_det else 0.0,
            "mae_mean":      float(sub[mae_col].mean()) if n_det else 0.0,
            "mae_p75":       float(sub[mae_col].quantile(0.75)) if n_det else 0.0,
            "mae_p95":       float(sub[mae_col].quantile(0.95)) if n_det else 0.0,
            "delay_s_mean":  float(sub[delay_col].mean()) if n_det else 0.0,
            "delay_s_median":float(sub[delay_col].median()) if n_det else 0.0,
        })
    agg_df = pd.DataFrame(agg_rows)
    agg_df.to_csv(RESULTS / "recognition_curve.csv", index=False)
    print("\n=== recognition curve ===")
    print(agg_df.round(2).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
