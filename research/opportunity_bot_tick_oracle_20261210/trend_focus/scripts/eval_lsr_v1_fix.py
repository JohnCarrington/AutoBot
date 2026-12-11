"""LSR v1 (+742.8p baseline) vs v1_fix (surgical ambiguity-only fix) across
the 50 research days (dev-10 + OOS-20 + FRESH-20).  Other strategies
untouched.

The surgical change: on ticks where BOTH short_eligible AND long_eligible,
v1_fix resolves by chronological recency of the extreme touches (HIGH more
recent → SELL; LOW more recent → BUY).  v1 always picks SHORT on such ticks
(via `continue`).

Report structure:
  1. 50-day aggregate v1 vs v1_fix
  2. Per-sample breakdown (dev-10 / OOS-20 / FRESH-20)
  3. By direction (LONG/SHORT)
  4. Ambiguous-signal diagnostic:
       original direction (v1), trade pips
       corrected direction (v1_fix), trade pips
       delta per ambiguous signal that became a trade
"""
from __future__ import annotations
import sys
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "experiments_v2" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "strategy_research" / "scripts"))
sys.path.insert(0, str(HERE.parent.parent / "v2"))

from common_10d import TEN_DAYS
from common import load_day, uk_window, NS
from exp_F_original_ml import manage_trade
from local_swing_reversal import local_swing_reversal_signals
from local_swing_reversal_v1_fix import local_swing_reversal_v1_fix_signals

RESULTS = HERE.parent / "results"
I_MGMT = dict(init_sl=18, protect_at=20, protect_lock=10, trail_pip=35)
LSR_CFG = dict(compress_min=30, compress_rng_pip=15, retreat_pip=4,
               watch_min=15, touch_tol_pip=0.5, cooldown_s=1800,
               hours_start=7, hours_end=18)


def run_v1(ts, bid, ask, dl):
    sigs = local_swing_reversal_signals(bid, ts, **LSR_CFG)
    trades = []; busy = -1
    for (si, sd, _, _) in sigs:
        if int(ts[si]) < busy: continue
        tr = manage_trade(ts, bid, ask, si, sd, dl, **I_MGMT)
        if tr is None: continue
        trades.append((si, sd, tr)); busy = int(tr.exit_ns)
    return trades


def run_vf(ts, bid, ask, dl):
    """Returns list of (fire_idx, side, ambig_flag, Trade)."""
    sigs = local_swing_reversal_v1_fix_signals(bid, ts, **LSR_CFG)
    trades = []; busy = -1
    for (si, sd, _, _, amb) in sigs:
        if int(ts[si]) < busy: continue
        tr = manage_trade(ts, bid, ask, si, sd, dl, **I_MGMT)
        if tr is None: continue
        trades.append((si, sd, int(amb), tr)); busy = int(tr.exit_ns)
    return trades


def main():
    oos = (RESULTS / "validation_dates.txt").read_text().strip().split("\n")
    fresh = (RESULTS / "fresh_validation_dates.txt").read_text().strip().split("\n")
    sets = [("dev-10", TEN_DAYS), ("OOS-20", oos), ("FRESH-20", fresh)]

    rows = []
    ambig_rows = []  # per-ambiguous-fire diagnostic

    for sample, dates in sets:
        for d in dates:
            ts, bid, ask = load_day(d)
            s_ns, e_ns = uk_window(d, 6, 20); dl = e_ns - 5 * 60 * NS
            v1_trades = run_v1(ts, bid, ask, dl)
            vf_trades = run_vf(ts, bid, ask, dl)

            # Build idx → trade maps
            v1_by_idx = {si: (sd, tr) for (si, sd, tr) in v1_trades}
            vf_by_idx = {si: (sd, amb, tr) for (si, sd, amb, tr) in vf_trades}

            # Aggregate trades
            for (si, sd, tr) in v1_trades:
                rows.append(dict(version="v1", sample=sample, date=d,
                                 fire_idx=si, side=tr.side, pips=tr.pips,
                                 reason=tr.reason, entry_ns=tr.entry_ns,
                                 exit_ns=tr.exit_ns))
            for (si, sd, amb, tr) in vf_trades:
                rows.append(dict(version="v1_fix", sample=sample, date=d,
                                 fire_idx=si, side=tr.side, pips=tr.pips,
                                 reason=tr.reason, ambiguous=amb,
                                 entry_ns=tr.entry_ns, exit_ns=tr.exit_ns))

            # Ambiguous diagnostic: for each v1_fix trade with ambig=1,
            # match the SAME fire_idx in v1 and record both P&Ls.
            for (si, sd_vf, amb, tr_vf) in vf_trades:
                if amb != 1: continue
                if si in v1_by_idx:
                    sd_v1, tr_v1 = v1_by_idx[si]
                    ambig_rows.append(dict(
                        sample=sample, date=d, fire_idx=si,
                        entry_ns_v1=tr_v1.entry_ns,
                        entry_ns_vf=tr_vf.entry_ns,
                        v1_side=tr_v1.side,   v1_pips=tr_v1.pips, v1_reason=tr_v1.reason,
                        vf_side=tr_vf.side,   vf_pips=tr_vf.pips, vf_reason=tr_vf.reason,
                        delta_pips=tr_vf.pips - tr_v1.pips,
                    ))
                else:
                    # v1 raw signal became a trade? parity guaranteed yes.
                    # If v1 trade missing it means v1 busy-filtered it.  Still
                    # record the v1_fix side.
                    ambig_rows.append(dict(
                        sample=sample, date=d, fire_idx=si,
                        entry_ns_v1=None, entry_ns_vf=tr_vf.entry_ns,
                        v1_side=None, v1_pips=None, v1_reason="v1_busy_filtered",
                        vf_side=tr_vf.side, vf_pips=tr_vf.pips, vf_reason=tr_vf.reason,
                        delta_pips=None,
                    ))

    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "lsr_v1_fix_trades.csv", index=False)

    amb_df = pd.DataFrame(ambig_rows)
    amb_df.to_csv(RESULTS / "lsr_v1_fix_ambiguous.csv", index=False)

    # -------- 1. Aggregate v1 vs v1_fix -------------------------------------
    print("=" * 80)
    print("LSR v1 vs v1_fix — per sample")
    print("=" * 80)
    for sample in ("dev-10", "OOS-20", "FRESH-20"):
        print(f"\n### {sample}")
        for ver in ("v1", "v1_fix"):
            sub = df[(df["sample"] == sample) & (df.version == ver)]
            lg = sub[sub.side == "LONG"]; sh = sub[sub.side == "SHORT"]
            print(f"  {ver:6s}: trades={len(sub):3d}  net={sub.pips.sum():+8.2f}  "
                  f"wins={(sub.pips > 0).sum()}  losses={(sub.pips < 0).sum()}")
            print(f"          LONG:  n={len(lg):3d}  net={lg.pips.sum():+8.2f}  "
                  f"wr={(lg.pips > 0).mean() if len(lg) else 0:.1%}")
            print(f"          SHORT: n={len(sh):3d}  net={sh.pips.sum():+8.2f}  "
                  f"wr={(sh.pips > 0).mean() if len(sh) else 0:.1%}")
        v1a = df[(df["sample"] == sample) & (df.version == "v1")]
        vfa = df[(df["sample"] == sample) & (df.version == "v1_fix")]
        print(f"  Δ ALL:   Δn={len(vfa)-len(v1a):+3d}  "
              f"Δpips={vfa.pips.sum()-v1a.pips.sum():+7.2f}")

    print("\n" + "=" * 80)
    print("Grand totals across all 50 days")
    print("=" * 80)
    for ver in ("v1", "v1_fix"):
        sub = df[df.version == ver]
        lg = sub[sub.side == "LONG"]; sh = sub[sub.side == "SHORT"]
        print(f"\n{ver}:")
        print(f"  LONG:  n={len(lg):3d}  net={lg.pips.sum():+8.2f}  "
              f"avg={lg.pips.mean() if len(lg) else 0:+5.2f}  "
              f"wr={(lg.pips > 0).mean() if len(lg) else 0:.1%}")
        print(f"  SHORT: n={len(sh):3d}  net={sh.pips.sum():+8.2f}  "
              f"avg={sh.pips.mean() if len(sh) else 0:+5.2f}  "
              f"wr={(sh.pips > 0).mean() if len(sh) else 0:.1%}")
        print(f"  TOTAL: n={len(sub):3d}  net={sub.pips.sum():+8.2f}")

    v1_total = df[df.version == "v1"].pips.sum()
    vf_total = df[df.version == "v1_fix"].pips.sum()
    print(f"\n50-day v1 total     : {v1_total:+.2f}  (baseline reference: +742.80)")
    print(f"50-day v1_fix total : {vf_total:+.2f}")
    print(f"Δ                   : {vf_total - v1_total:+.2f}")

    # -------- 2. Ambiguous-signal diagnostic --------------------------------
    print("\n" + "=" * 80)
    print("Ambiguous-signal diagnostic")
    print("=" * 80)
    print(f"\nAmbiguous raw signals across 50 days (before busy filter): "
          f"see parity test output (6 ambiguous / 723 signals = 0.8%)")
    print(f"\nAmbiguous signals that became v1_fix TRADES: {len(amb_df)}")

    if len(amb_df):
        print(f"\nPer-ambiguous-signal detail:")
        print(f"  {'sample':9s}  {'date':10s}  {'idx':>7s}  "
              f"{'v1_side':>8s}  {'v1_pips':>8s}  "
              f"{'vf_side':>8s}  {'vf_pips':>8s}  {'delta':>7s}")
        print(f"  {'-'*9}  {'-'*10}  {'-'*7}  {'-'*8}  {'-'*8}  {'-'*8}  {'-'*8}  {'-'*7}")
        for _, r in amb_df.iterrows():
            v1s = r["v1_side"] if r["v1_side"] else "-"
            v1p = f"{r['v1_pips']:+8.2f}" if r['v1_pips'] is not None else "    n/a"
            vfp = f"{r['vf_pips']:+8.2f}"
            dp = f"{r['delta_pips']:+7.2f}" if r['delta_pips'] is not None else "   n/a"
            print(f"  {r['sample']:9s}  {r['date']:10s}  {int(r['fire_idx']):>7d}  "
                  f"{v1s:>8s}  {v1p:>8s}  {r['vf_side']:>8s}  {vfp:>8s}  {dp:>7s}")

        print(f"\nAmbiguous-signal P&L sums:")
        v1_sum = amb_df["v1_pips"].sum() if amb_df["v1_pips"].notna().any() else 0
        vf_sum = amb_df["vf_pips"].sum()
        print(f"  v1 (original direction) : {v1_sum:+.2f}")
        print(f"  v1_fix (corrected)      : {vf_sum:+.2f}")
        print(f"  Δ (v1_fix − v1)         : {vf_sum - v1_sum:+.2f}")

        same_dir = amb_df[amb_df["v1_side"] == amb_df["vf_side"]]
        flipped = amb_df[(amb_df["v1_side"].notna()) & (amb_df["v1_side"] != amb_df["vf_side"])]
        print(f"\nOf {len(amb_df)} ambiguous trades:")
        print(f"  direction unchanged (v1=vf): {len(same_dir)}  "
              f"— v1_fix's HIGH-more-recent pick matches v1's always-SHORT")
        print(f"  direction flipped (v1≠vf)  : {len(flipped)}  "
              f"— v1_fix's LOW-more-recent pick differs from v1's SHORT")
        if len(flipped):
            print(f"  flipped Δpips sum           : {flipped['delta_pips'].sum():+.2f}")


if __name__ == "__main__":
    main()
