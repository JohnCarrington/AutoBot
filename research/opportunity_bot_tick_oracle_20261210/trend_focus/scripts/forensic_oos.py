"""Forensic analysis: why did the frozen 5-strategy portfolio underperform
on the 20 OOS days vs the 10 development days?

Produces four analyses:
  1. Market-opportunity comparison (≥20p legs, daily range, volatility)
  2. Per-strategy MFE/MAE classification (wrong direction, premature exit,
     giveback, etc.)
  3. SG-specific pivot-progression quality (genuine trend vs range noise)
  4. Drawdown reconciliation
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "experiments_v2" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "v2"))

from common_10d import TEN_DAYS
from common import load_day, uk_window, PIP, NS
from exp_F_original_ml import zigzag_legs
from structural_trend import structural_trend_signals

RESULTS = HERE.parent / "results"


def load_oos_dates():
    return (RESULTS / "validation_dates.txt").read_text().strip().split("\n")


def market_stats(d):
    ts, bid, ask = load_day(d)
    s_ns, e_ns = uk_window(d, 6, 20)
    m = (ts >= s_ns) & (ts <= e_ns)
    sub = bid[m]
    daily_range_pip = (sub.max() - sub.min()) / PIP if len(sub) else 0.0
    legs = zigzag_legs(bid, ts, s_ns, e_ns, min_pip=20)
    legs_total_pip = sum(abs(p) for (_s, _e, _d, p) in legs)
    # Rolling 60-min std of bid
    minute_grid = np.arange(s_ns, e_ns, 60 * NS)
    sampled = []
    for t in minute_grid[::15]:
        idx = int(np.searchsorted(ts, t))
        if idx < len(bid): sampled.append(float(bid[idx]))
    return dict(daily_range_pip=round(daily_range_pip, 1),
                 n_legs_20p=len(legs),
                 legs_total_pip=round(legs_total_pip, 1))


def trade_mfe_mae(d, trade_row):
    """Return MFE, MAE, duration_min for a trade row from the trades CSV."""
    ts, bid, ask = load_day(d)
    entry_ns = int(trade_row["entry_ns"])
    exit_ns = int(trade_row["exit_ns"])
    entry_idx = int(np.searchsorted(ts, entry_ns, side="left"))
    exit_idx = int(np.searchsorted(ts, exit_ns, side="left"))
    exit_idx = min(exit_idx, len(bid) - 1)
    if exit_idx <= entry_idx:
        return 0.0, 0.0, 0.0
    sub = bid[entry_idx:exit_idx + 1]
    entry_px = float(trade_row["entry_px"]) if "entry_px" in trade_row else float(bid[entry_idx])
    side_long = (trade_row["side"] == "LONG")
    if side_long:
        mfe = (sub.max() - entry_px) / PIP
        mae = max(0.0, (entry_px - sub.min()) / PIP)
    else:
        mfe = max(0.0, (entry_px - sub.min()) / PIP)
        mae = max(0.0, (sub.max() - entry_px) / PIP)
    duration_min = (exit_ns - entry_ns) / (60 * NS)
    return round(float(mfe), 1), round(float(mae), 1), round(duration_min, 1)


def classify_trade(mfe, mae, pips):
    """Rough classification of a trade's failure/success mode."""
    if pips > 10 and mfe > 20:          return "runner"
    if pips > 5 and mfe > 15:           return "small_winner"
    if pips > 0 and mfe > 10 and (mfe - pips) >= 8:  return "giveback"
    if pips > 0:                        return "scratch_win"
    if pips < -10 and mfe < 5:          return "wrong_direction"
    if pips < -10 and mfe >= 10:        return "late_entry"
    if pips < -5:                       return "small_loss"
    return "flat"


def phase1_market_structure(oos_dates):
    print("=" * 72)
    print("PHASE 1 — Market opportunity comparison")
    print("=" * 72)
    rows = []
    for d in TEN_DAYS:
        s = market_stats(d); s["date"] = d; s["sample"] = "dev-10"
        rows.append(s)
    for d in oos_dates:
        s = market_stats(d); s["date"] = d; s["sample"] = "OOS-20"
        rows.append(s)
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "forensic_market_stats.csv", index=False)
    print(df.to_string(index=False))
    print()
    for samp in ("dev-10", "OOS-20"):
        sub = df[df["sample"] == samp]
        print(f"  {samp}: daily_range mean={sub.daily_range_pip.mean():.1f}  "
              f"median={sub.daily_range_pip.median():.1f}  "
              f"n_legs mean={sub.n_legs_20p.mean():.1f}  "
              f"legs_total_pip mean={sub.legs_total_pip.mean():.1f}")


def phase2_trade_diagnostics():
    print("\n" + "=" * 72)
    print("PHASE 2 — Per-strategy MFE/MAE classification")
    print("=" * 72)
    for label, trades_csv in (("dev-10", "validation_baseline_trades.csv"),
                                ("OOS-20",  "validation_oos_trades.csv")):
        tdf = pd.read_csv(RESULTS / trades_csv)
        if "entry_px" not in tdf.columns:
            # Older CSVs may not have entry_px; re-pull from daily CSV if needed
            pass
        # Compute MFE/MAE per trade
        tdf["mfe"] = 0.0; tdf["mae"] = 0.0; tdf["duration_min"] = 0.0
        for i, row in tdf.iterrows():
            mfe, mae, dur = trade_mfe_mae(row["date"], row)
            tdf.at[i, "mfe"] = mfe; tdf.at[i, "mae"] = mae
            tdf.at[i, "duration_min"] = dur
        tdf["class"] = tdf.apply(
            lambda r: classify_trade(r["mfe"], r["mae"], r["pips"]), axis=1)
        tdf.to_csv(RESULTS / f"forensic_trades_{label}.csv", index=False)

        print(f"\n### {label} — per-strategy class × pips summary")
        for src in ["M", "SEF", "CB", "LSR", "SG"]:
            sub = tdf[tdf.source == src]
            if len(sub) == 0: continue
            print(f"\n{src} ({len(sub)} trades, net {sub.pips.sum():+.1f}):")
            cl = sub.groupby("class").agg(
                n=("pips", "count"),
                pips_sum=("pips", "sum"),
                mfe_mean=("mfe", "mean"),
                mae_mean=("mae", "mean"),
            ).round(1)
            print(cl.to_string())
        # Overall per-sample stats
        print(f"\n{label} overall:")
        overall = tdf.groupby("class").agg(
            n=("pips", "count"), pips_sum=("pips", "sum"),
            mfe_mean=("mfe", "mean"), mae_mean=("mae", "mean")).round(1)
        print(overall.to_string())


def phase3_sg_pivot_quality(oos_dates):
    print("\n" + "=" * 72)
    print("PHASE 3 — SG pivot-progression quality")
    print("=" * 72)
    # For each date, run structural_trend_signals in DIAGNOSTIC mode:
    # replay it but also track the pivot amplitudes that led to each fire.
    # The detector in strategies doesn't expose this directly; replicate here.
    from structural_trend import structural_trend_signals

    def analyse_day(d):
        ts, bid, ask = load_day(d)
        s_ns, e_ns = uk_window(d, 6, 20)
        # Re-implement with amplitude tracking
        n = len(ts)
        confirm_px = 5 * PIP
        rmax = bid[0]; rmax_idx = 0
        rmin = bid[0]; rmin_idx = 0
        seeking = "high"
        pivot_highs = []  # (idx, price)
        pivot_lows = []
        last_fired_direction = 0
        fires = []
        for i in range(1, n):
            if ts[i] < s_ns or ts[i] > e_ns: continue
            b = bid[i]
            if seeking == "high":
                if b > rmax:
                    rmax = b; rmax_idx = i
                elif rmax - b >= confirm_px:
                    pivot_highs.append((rmax_idx, rmax))
                    rmin = b; rmin_idx = i
                    seeking = "low"
                    if len(pivot_highs) >= 2 and len(pivot_lows) >= 2:
                        hh_amp = (pivot_highs[-1][1] - pivot_highs[-2][1]) / PIP
                        ll_amp = (pivot_lows[-1][1] - pivot_lows[-2][1]) / PIP  # negative for LL
                        if (pivot_highs[-1][1] < pivot_highs[-2][1] and
                            pivot_lows[-1][1] < pivot_lows[-2][1] and
                            last_fired_direction != -1):
                            fires.append(dict(side=-1, idx=i, hh_amp=round(hh_amp, 1),
                                                 ll_amp=round(ll_amp, 1)))
                            last_fired_direction = -1
            else:
                if b < rmin:
                    rmin = b; rmin_idx = i
                elif b - rmin >= confirm_px:
                    pivot_lows.append((rmin_idx, rmin))
                    rmax = b; rmax_idx = i
                    seeking = "high"
                    if len(pivot_highs) >= 2 and len(pivot_lows) >= 2:
                        hh_amp = (pivot_highs[-1][1] - pivot_highs[-2][1]) / PIP
                        hl_amp = (pivot_lows[-1][1] - pivot_lows[-2][1]) / PIP
                        if (pivot_lows[-1][1] > pivot_lows[-2][1] and
                            pivot_highs[-1][1] > pivot_highs[-2][1] and
                            last_fired_direction != +1):
                            fires.append(dict(side=+1, idx=i, hh_amp=round(hh_amp, 1),
                                                 hl_amp=round(hl_amp, 1)))
                            last_fired_direction = +1
        return fires

    rows = []
    for d in TEN_DAYS:
        fires = analyse_day(d)
        for f in fires: rows.append({**f, "date": d, "sample": "dev-10"})
    for d in oos_dates:
        fires = analyse_day(d)
        for f in fires: rows.append({**f, "date": d, "sample": "OOS-20"})

    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "forensic_sg_pivots.csv", index=False)

    # Amplitude distributions
    for samp in ("dev-10", "OOS-20"):
        sub = df[df["sample"] == samp]
        if len(sub) == 0: continue
        print(f"\n{samp} — SG fires: {len(sub)}")
        # For LONG fires, hh_amp and hl_amp
        longs = sub[sub.side == 1]
        shorts = sub[sub.side == -1]
        if len(longs):
            print(f"  LONG fires: n={len(longs)}")
            if "hh_amp" in longs.columns:
                print(f"    HH amplitude (pivot_highs[-1] - pivot_highs[-2]): "
                      f"median={longs.hh_amp.median():.1f}  p25={longs.hh_amp.quantile(0.25):.1f}  "
                      f"p75={longs.hh_amp.quantile(0.75):.1f}")
            if "hl_amp" in longs.columns:
                print(f"    HL amplitude (pivot_lows[-1] - pivot_lows[-2]): "
                      f"median={longs.hl_amp.median():.1f}  p25={longs.hl_amp.quantile(0.25):.1f}  "
                      f"p75={longs.hl_amp.quantile(0.75):.1f}")
        if len(shorts):
            print(f"  SHORT fires: n={len(shorts)}")
            if "hh_amp" in shorts.columns:
                print(f"    LH amplitude (pivot_highs[-1] - pivot_highs[-2]): "
                      f"median={shorts.hh_amp.median():.1f}")
            if "ll_amp" in shorts.columns:
                print(f"    LL amplitude (pivot_lows[-1] - pivot_lows[-2]): "
                      f"median={shorts.ll_amp.median():.1f}")


def phase4_drawdown():
    print("\n" + "=" * 72)
    print("PHASE 4 — Drawdown reconciliation")
    print("=" * 72)
    # Load daily CSVs
    bl = pd.read_csv(RESULTS / "validation_baseline_daily.csv")
    oos = pd.read_csv(RESULTS / "validation_oos_daily.csv")
    for label, df in (("dev-10", bl), ("OOS-20", oos)):
        df = df.sort_values("date").reset_index(drop=True)
        max_intraday = df["max_mtm_dd_pips"].max()
        day_with_max_intra = df.loc[df["max_mtm_dd_pips"].idxmax(), "date"]
        cum = df["combined_net"].cumsum()
        peak = cum.cummax()
        dd = peak - cum
        max_cum = dd.max()
        max_cum_date = df.loc[dd.idxmax(), "date"]
        print(f"\n{label}:")
        print(f"  Max intraday MTM dd: {max_intraday:.2f} on {day_with_max_intra}")
        print(f"    (max per-day peak-to-trough of total equity during that day)")
        print(f"  Max cumulative MTM dd (day-close basis): {max_cum:.2f} at {max_cum_date}")
        print(f"    (max peak-to-trough of day-close cumulative equity)")
        print(f"    Equity curve at that point: cum={cum.iloc[dd.idxmax()]:.2f}  peak={peak.iloc[dd.idxmax()]:.2f}")
        print(f"  These two metrics measure DIFFERENT things.  Intraday is one-day"
              f" swing; cumulative is accumulated losing streak across days.")


def main():
    oos_dates = load_oos_dates()
    phase1_market_structure(oos_dates)
    phase2_trade_diagnostics()
    phase3_sg_pivot_quality(oos_dates)
    phase4_drawdown()


if __name__ == "__main__":
    main()
