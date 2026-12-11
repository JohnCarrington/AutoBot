"""Diagnostic — for every SG fire across the 30 research days (10 dev +
20 OOS), compute multiple candidate range-vs-trend features and the
subsequent trade outcome.  Correlate features with outcome to identify
which filter best separates genuine trends from range-noise fires.

Features captured per fire:
  pullback_depth_ratio: for LONG, (pivot_high[-1] - pivot_low[-1]) /
                        (pivot_high[-1] - pivot_low[-2]).  Range 0..1.
                        Close to 0 = shallow pullback (strong trend).
                        Close to 1 = pullback nearly to prior low (range).
  breakout_beyond_prior_high_pip: (pivot_high[-1] - pivot_high[-2]) in pips
                        for LONG — the amplitude of the structural
                        breakout; trivial values suggest range-noise HH.
  prior_leg_pip:        pivot_high[-1] - pivot_lows[-2] in pips
  new_leg_pip:          pivot_high[-1] - pivot_low[-1] in pips
  range_60m_pip:        (60-min bid range at fire time) in pips
  range_120m_pip:       (120-min bid range)
  break_pct_of_120m:    How far beyond the 120-min range is the fire
                        price?  If +, price has broken past the 120-min
                        boundary (genuine progression).  If 0 or
                        negative, still within the 120-min range.
  pivot_coherence:      1 if both new H and new L are in the trend
                        direction with magnitudes similar to prior leg;
                        0 if one is trivial.

Trade outcome from forensic trades CSVs (pips, class).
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


def enumerate_sg_fires_with_context(d, pivot_confirm_pip=5):
    """Replay the SG detector on day d and emit per-fire context."""
    ts, bid, ask = load_day(d)
    s_ns, e_ns = uk_window(d, 6, 20)
    n = len(ts)
    confirm_px = pivot_confirm_pip * PIP
    rmax = bid[0]; rmax_idx = 0
    rmin = bid[0]; rmin_idx = 0
    seeking = "high"
    pivot_highs = []
    pivot_lows = []
    last_fired_direction = 0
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
        fire = None
        if seeking == "high":
            if b > rmax:
                rmax = b; rmax_idx = i
            elif rmax - b >= confirm_px:
                pivot_highs.append((rmax_idx, rmax))
                rmin = b; rmin_idx = i
                seeking = "low"
                if (len(pivot_highs) >= 2 and len(pivot_lows) >= 2 and
                    pivot_highs[-1][1] < pivot_highs[-2][1] and
                    pivot_lows[-1][1] < pivot_lows[-2][1] and
                    last_fired_direction != -1):
                    # SHORT fire
                    fire = {"side": -1, "idx": i}
                    last_fired_direction = -1
        else:
            if b < rmin:
                rmin = b; rmin_idx = i
            elif b - rmin >= confirm_px:
                pivot_lows.append((rmin_idx, rmin))
                rmax = b; rmax_idx = i
                seeking = "high"
                if (len(pivot_highs) >= 2 and len(pivot_lows) >= 2 and
                    pivot_lows[-1][1] > pivot_lows[-2][1] and
                    pivot_highs[-1][1] > pivot_highs[-2][1] and
                    last_fired_direction != +1):
                    fire = {"side": +1, "idx": i}
                    last_fired_direction = +1
        if fire is not None:
            H1 = pivot_highs[-2][1]
            H2 = pivot_highs[-1][1]
            L1 = pivot_lows[-2][1]
            L2 = pivot_lows[-1][1]
            # For LONG: prior leg = H2 - L1 (up-move); pullback = H2 - L2; new_leg = H2 - L2 symmetric
            # Breakout magnitude = H2 - H1
            # For SHORT: mirror
            if fire["side"] == +1:
                # LONG — pulling back to L2 (HL), then expecting continuation
                prior_leg_pip = (H2 - L1) / PIP
                pullback_pip = (H2 - L2) / PIP
                breakout_pip = (H2 - H1) / PIP
                new_leg_pip = pullback_pip  # pullback = distance from H2 to L2
                # NB: new breakout that triggered this fire is still ahead;
                # measure how much beyond H1 the pivot H2 reached.
                entry_px = float(bid[i])
            else:
                # SHORT — down-move. H2 is above H1 only if... wait no, SHORT fires
                # when pivot_highs[-1] < pivot_highs[-2] and pivot_lows[-1] < pivot_lows[-2]
                # So H1 > H2 and L1 > L2. Down-move.
                prior_leg_pip = (H1 - L2) / PIP
                pullback_pip = (H2 - L2) / PIP
                breakout_pip = (H1 - H2) / PIP   # magnitude of LH (how much lower H2 is)
                new_leg_pip = pullback_pip
                entry_px = float(bid[i])

            pullback_depth_ratio = pullback_pip / prior_leg_pip if prior_leg_pip > 0 else 0

            # Broader-range comparison: how much beyond 120-min range at fire
            hi60, lo60, rng60 = window_range(i, 60)
            hi120, lo120, rng120 = window_range(i, 120)
            if fire["side"] == +1:
                # Is H2 above the 120-min window hi (prior to fire)?
                break_beyond_120 = (H2 - hi120) / PIP
            else:
                break_beyond_120 = (lo120 - H2) / PIP   # reflect: H2 is current pivot high, for SHORT we measure new pivot HIGH vs 120-min lo (nope — SHORT fires at new LL, what matters is break below 120-min lo)
                # Let me redo for SHORT:
                # We want: has the new pivot_low broken BELOW the 120-min lo?
                # pivot_lows[-1] is L2. We measure L2 vs 120-min lo.
                break_beyond_120 = (lo120 - L2) / PIP   # positive if L2 is below 120-min lo

            fires.append(dict(
                date=d,
                fire_time=pd.Timestamp(int(ts[i]), unit="ns", tz="UTC").strftime("%H:%M:%S"),
                side="LONG" if fire["side"] == +1 else "SHORT",
                entry_px=entry_px,
                pivot_H1=round(H1, 5), pivot_H2=round(H2, 5),
                pivot_L1=round(L1, 5), pivot_L2=round(L2, 5),
                prior_leg_pip=round(prior_leg_pip, 1),
                pullback_pip=round(pullback_pip, 1),
                pullback_depth_ratio=round(pullback_depth_ratio, 3),
                breakout_pip=round(breakout_pip, 1),
                range_60m_pip=round(rng60, 1),
                range_120m_pip=round(rng120, 1),
                break_beyond_120_pip=round(break_beyond_120, 1),
            ))
    return fires


def load_oos_dates():
    return (RESULTS / "validation_dates.txt").read_text().strip().split("\n")


def main():
    oos_dates = load_oos_dates()
    all_dates = list(TEN_DAYS) + oos_dates
    sample_map = {d: "dev-10" for d in TEN_DAYS}
    sample_map.update({d: "OOS-20" for d in oos_dates})

    # Enumerate all SG fires with context
    rows = []
    for d in all_dates:
        fires = enumerate_sg_fires_with_context(d, pivot_confirm_pip=5)
        for f in fires:
            f["sample"] = sample_map[d]
            rows.append(f)
    df = pd.DataFrame(rows)
    print(f"Total SG raw fires: {len(df)}  (dev-10: {(df['sample'] == 'dev-10').sum()}, "
          f"OOS-20: {(df['sample'] == 'OOS-20').sum()})")

    # Now join with trade outcomes.  Per-strategy single-unit means not every
    # fire becomes a trade.  Load admitted SG trades from forensic_trades CSVs.
    dev_tr = pd.read_csv(RESULTS / "forensic_trades_dev-10.csv")
    oos_tr = pd.read_csv(RESULTS / "forensic_trades_OOS-20.csv")
    sg_dev = dev_tr[dev_tr.source == "SG"].copy()
    sg_oos = oos_tr[oos_tr.source == "SG"].copy()

    # Match fires to trades by date + fire-time-close-to-entry.  entry_ns in
    # the trade is entry_idx+DELAY; fire ts is before that.  Within 5 seconds
    # of fire is a match.
    def match(fires_df, trades_df, sample_label):
        sub = fires_df[fires_df["sample"] == sample_label].copy()
        trades_df = trades_df.copy()
        trades_df["entry_time"] = trades_df.entry_ns.apply(
            lambda ns: pd.Timestamp(int(ns), unit="ns", tz="UTC").strftime("%H:%M:%S"))
        merged = sub.merge(
            trades_df[["date", "entry_time", "pips", "mfe", "mae", "class"]],
            left_on=["date", "fire_time"], right_on=["date", "entry_time"],
            how="left"
        )
        # Fires that didn't produce a trade (blocked by SG single-unit busy)
        merged["admitted"] = merged["pips"].notna()
        return merged

    dev_m = match(df, sg_dev, "dev-10")
    oos_m = match(df, sg_oos, "OOS-20")
    out = pd.concat([dev_m, oos_m], ignore_index=True)
    out.to_csv(RESULTS / "sg_fires_with_context.csv", index=False)
    print(f"Admitted fires with trade outcome: dev={dev_m.admitted.sum()}, "
          f"OOS={oos_m.admitted.sum()}")

    # Feature distributions by outcome (admitted fires only)
    adm = out[out.admitted].copy()
    adm["winner"] = adm["pips"] > 0
    adm["wrong_dir"] = (adm["class"] == "wrong_direction")

    print("\n### Feature distributions for ADMITTED SG trades ###")
    for feat in ["pullback_depth_ratio", "breakout_pip", "prior_leg_pip",
                 "pullback_pip", "range_120m_pip", "break_beyond_120_pip"]:
        print(f"\n{feat}:")
        for grp_col in ["sample", "winner", "wrong_dir"]:
            g = adm.groupby(grp_col)[feat].describe(percentiles=[0.25, 0.5, 0.75])
            print(f"  by {grp_col}:")
            print(g[["count", "mean", "25%", "50%", "75%"]].round(2).to_string())

    # Candidate threshold analysis: for each feature, show how it separates
    # winners from losers via sweep.
    print("\n### Candidate filter sweep — what-if rejection ###")
    # For each threshold, compute: if we had rejected fires violating it,
    # how many wins lost vs losses avoided.
    for feat, lo, hi, step in [
        ("pullback_depth_ratio", 0.1, 1.0, 0.05),
        ("breakout_pip",         1.0, 20.0, 1.0),
        ("prior_leg_pip",        5.0, 40.0, 2.5),
        ("range_120m_pip",       5.0, 80.0, 5.0),
        ("break_beyond_120_pip", -20.0, 10.0, 2.5),
    ]:
        print(f"\n{feat}:")
        # Direction of filter: for pullback_depth_ratio, REJECT if ratio > thresh (too deep)
        # For breakout_pip, REJECT if < thresh
        # For prior_leg_pip, REJECT if < thresh (small-leg → range)
        # For range_120m_pip, REJECT if > thresh (wide range → not compressed)
        # For break_beyond_120_pip, REJECT if < thresh (not progressing beyond)
        def eval_threshold(thresh, reject_above):
            if reject_above:
                keep = adm[adm[feat] <= thresh]
            else:
                keep = adm[adm[feat] >= thresh]
            kept_n = len(keep); kept_pips = keep.pips.sum()
            rejected = adm[~adm.index.isin(keep.index)]
            rej_wins_pips = rejected[rejected.winner].pips.sum()
            rej_loss_pips = rejected[~rejected.winner].pips.sum()
            # Return: kept pips, # rejected wins lost, # rejected losses avoided, net rej gain
            rej_wins_n = (rejected.winner).sum()
            rej_loss_n = (~rejected.winner).sum()
            net_rej_gain = -rej_loss_pips  # losses we avoid add positive to retained
            retained_vs_orig = kept_pips - adm.pips.sum()
            # Original: adm.pips.sum().  Keep = subset.
            return kept_n, kept_pips, rej_wins_n, rej_wins_pips, rej_loss_n, rej_loss_pips, kept_pips
        print(f"  {'threshold':>10s}  {'kept_n':>6s}  {'kept_pips':>10s}  "
              f"{'rej_wins':>9s}  {'rej_losses':>10s}  {'rej_loss_pips':>12s}")
        reject_above = feat in ("pullback_depth_ratio", "range_120m_pip")
        for t in np.arange(lo, hi + step, step):
            kn, kp, rwn, rwp, rln, rlp, _ = eval_threshold(t, reject_above)
            print(f"  {t:>10.2f}  {kn:>6d}  {kp:>+10.1f}  "
                  f"{rwn:>9d}  {rln:>10d}  {rlp:>+12.1f}")

if __name__ == "__main__":
    main()
