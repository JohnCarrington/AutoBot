"""Deeper filter sweep for SG:
  1. Slow-pivot direction agreement (pivots at confirm=10p must also trend
     in the same direction as fast pivots at confirm=5p)
  2. Position-in-120m-range (require upper third for LONG, lower third for SHORT)
  3. Combinations of these with break_beyond_120 and pullback thresholds

For each filter, compute what the SG P&L would have been across dev+OOS.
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

RESULTS = HERE.parent / "results"


def enumerate_sg_fires_rich(d, pivot_confirm_pip=5):
    """Replay SG with full context AND concurrent slow-pivot tracking."""
    ts, bid, ask = load_day(d)
    s_ns, e_ns = uk_window(d, 6, 20)
    n = len(ts)
    confirm_fast = pivot_confirm_pip * PIP
    confirm_slow = 10.0 * PIP   # slow pivots

    rmax_f = bid[0]; rmax_f_idx = 0
    rmin_f = bid[0]; rmin_f_idx = 0
    seek_f = "high"
    piv_h_fast = []
    piv_l_fast = []

    rmax_s = bid[0]; rmax_s_idx = 0
    rmin_s = bid[0]; rmin_s_idx = 0
    seek_s = "high"
    piv_h_slow = []
    piv_l_slow = []

    last_fired_dir = 0
    fires = []

    def window_range(end_i, minutes_back):
        cutoff = int(ts[end_i]) - int(minutes_back * 60 * NS)
        j = int(np.searchsorted(ts, cutoff, side="left"))
        if j >= end_i: return 0.0, 0.0, 0.0
        sub = bid[j:end_i+1]
        return float(sub.max()), float(sub.min()), float(sub.max() - sub.min()) / PIP

    for i in range(1, n):
        if ts[i] < s_ns or ts[i] > e_ns: continue
        b = bid[i]

        # Slow pivot tracking (in parallel)
        if seek_s == "high":
            if b > rmax_s: rmax_s = b; rmax_s_idx = i
            elif rmax_s - b >= confirm_slow:
                piv_h_slow.append((rmax_s_idx, rmax_s))
                rmin_s = b; rmin_s_idx = i; seek_s = "low"
        else:
            if b < rmin_s: rmin_s = b; rmin_s_idx = i
            elif b - rmin_s >= confirm_slow:
                piv_l_slow.append((rmin_s_idx, rmin_s))
                rmax_s = b; rmax_s_idx = i; seek_s = "high"

        # Fast pivot tracking (SG proper)
        fire = None
        if seek_f == "high":
            if b > rmax_f: rmax_f = b; rmax_f_idx = i
            elif rmax_f - b >= confirm_fast:
                piv_h_fast.append((rmax_f_idx, rmax_f))
                rmin_f = b; rmin_f_idx = i; seek_f = "low"
                if (len(piv_h_fast) >= 2 and len(piv_l_fast) >= 2 and
                    piv_h_fast[-1][1] < piv_h_fast[-2][1] and
                    piv_l_fast[-1][1] < piv_l_fast[-2][1] and
                    last_fired_dir != -1):
                    fire = {"side": -1}
                    last_fired_dir = -1
        else:
            if b < rmin_f: rmin_f = b; rmin_f_idx = i
            elif b - rmin_f >= confirm_fast:
                piv_l_fast.append((rmin_f_idx, rmin_f))
                rmax_f = b; rmax_f_idx = i; seek_f = "high"
                if (len(piv_h_fast) >= 2 and len(piv_l_fast) >= 2 and
                    piv_l_fast[-1][1] > piv_l_fast[-2][1] and
                    piv_h_fast[-1][1] > piv_h_fast[-2][1] and
                    last_fired_dir != +1):
                    fire = {"side": +1}
                    last_fired_dir = +1

        if fire is not None:
            H1 = piv_h_fast[-2][1]; H2 = piv_h_fast[-1][1]
            L1 = piv_l_fast[-2][1]; L2 = piv_l_fast[-1][1]
            hi60, lo60, rng60 = window_range(i, 60)
            hi120, lo120, rng120 = window_range(i, 120)
            hi240, lo240, rng240 = window_range(i, 240)

            if fire["side"] == +1:
                prior_leg = (H2 - L1) / PIP
                pullback = (H2 - L2) / PIP
                breakout = (H2 - H1) / PIP
                break_120 = (H2 - hi120) / PIP
                # Position in 120-min range: (fire price - lo120) / (hi120 - lo120)
                pos_120 = (b - lo120) / max(hi120 - lo120, 1e-9)
                pos_240 = (b - lo240) / max(hi240 - lo240, 1e-9)
                # Slow pivot agreement: last 2 slow pivots trending up
                slow_agrees = (
                    len(piv_h_slow) >= 2 and len(piv_l_slow) >= 2 and
                    piv_h_slow[-1][1] > piv_h_slow[-2][1] and
                    piv_l_slow[-1][1] > piv_l_slow[-2][1])
            else:
                prior_leg = (H1 - L2) / PIP
                pullback = (H2 - L2) / PIP
                breakout = (H1 - H2) / PIP
                break_120 = (lo120 - L2) / PIP
                pos_120 = (b - lo120) / max(hi120 - lo120, 1e-9)
                pos_240 = (b - lo240) / max(hi240 - lo240, 1e-9)
                slow_agrees = (
                    len(piv_h_slow) >= 2 and len(piv_l_slow) >= 2 and
                    piv_h_slow[-1][1] < piv_h_slow[-2][1] and
                    piv_l_slow[-1][1] < piv_l_slow[-2][1])

            pullback_ratio = pullback / prior_leg if prior_leg > 0 else 0

            fires.append(dict(
                date=d,
                fire_time=pd.Timestamp(int(ts[i]), unit="ns", tz="UTC").strftime("%H:%M:%S"),
                side="LONG" if fire["side"] == +1 else "SHORT",
                entry_px=float(b),
                prior_leg_pip=round(prior_leg, 1),
                pullback_pip=round(pullback, 1),
                pullback_ratio=round(pullback_ratio, 3),
                breakout_pip=round(breakout, 1),
                range_120m_pip=round(rng120, 1),
                break_beyond_120_pip=round(break_120, 1),
                pos_in_120m_range=round(float(pos_120), 3),
                pos_in_240m_range=round(float(pos_240), 3),
                slow_pivot_agrees=int(slow_agrees),
            ))
    return fires


def load_oos_dates():
    return (RESULTS / "validation_dates.txt").read_text().strip().split("\n")


def main():
    oos_dates = load_oos_dates()
    all_dates = list(TEN_DAYS) + oos_dates
    sample_map = {d: "dev-10" for d in TEN_DAYS}
    sample_map.update({d: "OOS-20" for d in oos_dates})

    rows = []
    for d in all_dates:
        for f in enumerate_sg_fires_rich(d):
            f["sample"] = sample_map[d]
            rows.append(f)
    df_fires = pd.DataFrame(rows)

    # Join with trade outcomes (single-unit admissions only)
    dev_tr = pd.read_csv(RESULTS / "forensic_trades_dev-10.csv")
    oos_tr = pd.read_csv(RESULTS / "forensic_trades_OOS-20.csv")
    sg_tr = pd.concat([dev_tr[dev_tr.source == "SG"], oos_tr[oos_tr.source == "SG"]],
                        ignore_index=True)
    sg_tr["entry_time"] = sg_tr.entry_ns.apply(
        lambda ns: pd.Timestamp(int(ns), unit="ns", tz="UTC").strftime("%H:%M:%S"))
    joined = df_fires.merge(
        sg_tr[["date", "entry_time", "pips", "class"]],
        left_on=["date", "fire_time"], right_on=["date", "entry_time"], how="left")
    joined["admitted"] = joined.pips.notna()
    adm = joined[joined.admitted].copy()
    adm["winner"] = adm.pips > 0
    adm["wrong_dir"] = adm["class"] == "wrong_direction"

    print(f"Total SG fires: {len(df_fires)}; admitted: {len(adm)}")
    print(f"Winners: {adm.winner.sum()}  Losers: {(~adm.winner).sum()}  "
          f"Wrong-dir: {adm.wrong_dir.sum()}")
    print(f"Original admitted P&L: {adm.pips.sum():+.1f} pips  "
          f"(dev: {adm[adm['sample']=='dev-10'].pips.sum():+.1f}, "
          f"OOS: {adm[adm['sample']=='OOS-20'].pips.sum():+.1f})")

    # === FEATURE DISTRIBUTIONS ===
    print("\n### New features — winner vs loser ###")
    for feat in ["pos_in_120m_range", "pos_in_240m_range",
                 "break_beyond_120_pip", "slow_pivot_agrees"]:
        print(f"\n{feat}:")
        g = adm.groupby("winner")[feat].describe(percentiles=[0.25, 0.5, 0.75])
        print(g[["count", "mean", "25%", "50%", "75%"]].round(3).to_string())

    # === FILTER SWEEP ===
    def apply_filter(adm_df, pred):
        kept = adm_df[pred(adm_df)].copy()
        return kept

    # Filter 1: pos_in_120m. For LONG require pos >= X. For SHORT require pos <= 1-X.
    def pred_pos120(X):
        def f(df):
            long = (df.side == "LONG") & (df.pos_in_120m_range >= X)
            short = (df.side == "SHORT") & (df.pos_in_120m_range <= (1 - X))
            return long | short
        return f

    def pred_pos240(X):
        def f(df):
            long = (df.side == "LONG") & (df.pos_in_240m_range >= X)
            short = (df.side == "SHORT") & (df.pos_in_240m_range <= (1 - X))
            return long | short
        return f

    def pred_break120(X):
        return lambda df: df.break_beyond_120_pip >= X

    def pred_slow_agree(df):
        return df.slow_pivot_agrees == 1

    def pred_combo_slow_pos(X):
        p1 = pred_slow_agree
        p2 = pred_pos120(X)
        return lambda df: p1(df) & p2(df)

    print("\n### Filter sweeps — kept trades + P&L ###")
    print("\nF1: pos_in_120m_range (require LONG at upper X; SHORT at lower X)")
    for X in [0.0, 0.25, 0.33, 0.5, 0.60, 0.67, 0.75]:
        kept = apply_filter(adm, pred_pos120(X))
        dev_kept = kept[kept["sample"] == "dev-10"].pips.sum()
        oos_kept = kept[kept["sample"] == "OOS-20"].pips.sum()
        print(f"  X={X:.2f}  n={len(kept):3d}  "
              f"dev={dev_kept:+7.1f}  OOS={oos_kept:+7.1f}  tot={kept.pips.sum():+7.1f}")

    print("\nF2: pos_in_240m_range")
    for X in [0.0, 0.33, 0.5, 0.60, 0.67, 0.75]:
        kept = apply_filter(adm, pred_pos240(X))
        print(f"  X={X:.2f}  n={len(kept):3d}  "
              f"dev={kept[kept['sample']=='dev-10'].pips.sum():+7.1f}  "
              f"OOS={kept[kept['sample']=='OOS-20'].pips.sum():+7.1f}  "
              f"tot={kept.pips.sum():+7.1f}")

    print("\nF3: break_beyond_120_pip >= X (price must be at/beyond 120m boundary)")
    for X in [-20, -10, -5, 0, 5, 10]:
        kept = apply_filter(adm, pred_break120(X))
        print(f"  X={X:3d}  n={len(kept):3d}  "
              f"dev={kept[kept['sample']=='dev-10'].pips.sum():+7.1f}  "
              f"OOS={kept[kept['sample']=='OOS-20'].pips.sum():+7.1f}  "
              f"tot={kept.pips.sum():+7.1f}")

    print("\nF4: slow_pivot_agrees == 1 (10p slow pivots confirm direction)")
    kept = apply_filter(adm, pred_slow_agree)
    print(f"  n={len(kept):3d}  "
          f"dev={kept[kept['sample']=='dev-10'].pips.sum():+7.1f}  "
          f"OOS={kept[kept['sample']=='OOS-20'].pips.sum():+7.1f}  "
          f"tot={kept.pips.sum():+7.1f}")

    print("\nF5: slow_pivot_agrees == 1 AND pos_in_120m X (combo)")
    for X in [0.5, 0.6, 0.67, 0.75]:
        kept = apply_filter(adm, pred_combo_slow_pos(X))
        print(f"  slow AND pos X={X:.2f}  n={len(kept):3d}  "
              f"dev={kept[kept['sample']=='dev-10'].pips.sum():+7.1f}  "
              f"OOS={kept[kept['sample']=='OOS-20'].pips.sum():+7.1f}  "
              f"tot={kept.pips.sum():+7.1f}")

    joined.to_csv(RESULTS / "sg_fires_rich.csv", index=False)


if __name__ == "__main__":
    main()
